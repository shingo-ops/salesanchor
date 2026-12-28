#!/usr/bin/env bash
# ADR-1097 便1a: promtail の反映（docs/handoff/log-retention-archive/design.md §1-3 の 5.）
# 呼び出し元は deploy.yml の「Apply promtail」の段。/home/ubuntu/salesanchor で動かす前提。
# 記録に出すのは数・状態・番号・sha256 の一致/不一致だけ。控え・記録の行・Loki の答えの本文は出さない。
set -euo pipefail

WAIT_SECONDS="${PROMTAIL_APPLY_WAIT_SECONDS:-60}"
RETRY_SECONDS="${PROMTAIL_APPLY_RETRY_SECONDS:-30}"
A_TRIES="${PROMTAIL_APPLY_A_TRIES:-3}"
A_GAP_SECONDS="${PROMTAIL_APPLY_A_GAP_SECONDS:-10}"
LOKI_URL="${PROMTAIL_APPLY_LOKI_URL:-http://127.0.0.1:13100}"
GOOD_FILE="${PROMTAIL_APPLY_GOOD_FILE:-/home/ubuntu/salesanchor/.deploy_promtail_good.yml}"

VOLUME=salesanchor-promtail-positions
MOUNT_DIR=/var/lib/promtail
POSITIONS="${MOUNT_DIR}/positions.yaml"
CONFIG="${PWD}/monitoring/promtail/promtail.yml"
COMPOSE_EXPORTERS="${PWD}/docker-compose.exporters.yml"
INNER_CONFIG=/etc/promtail/config.yml

STOPPED=0
SUCCESS=0
RECREATED=0
MIGRATED=0
RESTORED=0
WORK="$(mktemp -d)"

# 2. 後片付けの約束: 途中の失敗や打ち切りでも promtail を止まったままにしない
restart_promtail() {
  local ids id status
  local -a list=()
  ids="$(docker compose ps -aq promtail 2>/dev/null)" || ids=""
  for id in ${ids}; do list+=("${id}"); done
  if [ "${#list[@]}" -eq 0 ]; then
    echo "promtail が止まったまま（入れ物が無い）"
    return 0
  fi
  for id in "${list[@]}"; do
    status="$(docker inspect -f '{{.State.Status}}' "${id}" 2>/dev/null)" || status="unknown"
    [ "${status}" = "running" ] && continue
    echo "promtail を起こします（状態: ${status}）"
    if [ "${#list[@]}" -eq 1 ]; then
      docker start "${id}" >/dev/null || echo "promtail が止まったまま（docker start が失敗）"
    else
      docker compose start promtail || echo "promtail が止まったまま（docker compose start が失敗）"
    fi
  done
  return 0
}

on_exit() {
  local result=failed
  set +e
  if [ "${STOPPED}" = "1" ]; then
    restart_promtail || true
  fi
  rm -rf "${WORK}"
  [ "${SUCCESS}" = "1" ] && result=ok
  echo "PROMTAIL_APPLY_RESULT=${result} recreated=${RECREATED} migrated=${MIGRATED} restored=${RESTORED}"
}
trap on_exit EXIT

fail() {
  echo "失敗: $*"
  exit 1
}

sha_of() {
  sha256sum "$1" | awk '{print $1}'
}

IMAGE="$(awk '/^  [A-Za-z0-9_-]+:[ \t]*$/ {svc=$1} svc=="promtail:" && $1=="image:" {print $2; exit}' "${COMPOSE_EXPORTERS}")"
[ -n "${IMAGE}" ] || fail "promtail の像の名前を読めない"

# 3. 新しい設定の確かめ（置き場は付けない。送り先は送らない偽の値）
VERIFY_ARGS=(-e PROMTAIL_LOKI_URL=http://127.0.0.1:1/x -v "${CONFIG}:${INNER_CONFIG}:ro" "${IMAGE}"
  "-config.file=${INNER_CONFIG}" -config.expand-env=true)
FAKE_VALUE=FAKEVALUE1234567890

a_ok=0
a_try=1
while [ "${a_try}" -le "${A_TRIES}" ]; do
  rc=0
  printf 'promtail-apply-check password=%s\n' "${FAKE_VALUE}" |
    docker run --rm -i "${VERIFY_ARGS[@]}" -stdin -dry-run >"${WORK}/a.out" 2>"${WORK}/a.err" || rc=$?
  tab_lines="$(grep -c $'}\t' "${WORK}/a.out" || true)"
  out_lines="$(wc -l <"${WORK}/a.out" | tr -d ' ')"
  err_lines="$(wc -l <"${WORK}/a.err" | tr -d ' ')"
  client_lines="$(grep -c '^Clients configured:' "${WORK}/a.out" || true)"
  echo "確かめ(a) ${a_try}回目: 番号=${rc} 結果の行=${tab_lines} 出力の行=${out_lines} 誤りの行=${err_lines} 送り先の表示=${client_lines}"
  if [ "${rc}" -eq 0 ] && [ "${tab_lines}" -eq 1 ]; then
    a_ok=1
    break
  fi
  if [ "${a_try}" -lt "${A_TRIES}" ]; then
    sleep "${A_GAP_SECONDS}"
  fi
  a_try=$((a_try + 1))
done
if [ "${a_ok}" != "1" ]; then
  fail "確かめ(a)が${A_TRIES}回とも不合格。作り直しません"
fi
replace_stages="$(grep -cE '^[[:blank:]]*-[[:blank:]]*replace:' "${CONFIG}" || true)"
if [ "${replace_stages}" -ge 1 ]; then
  result_line="$(grep $'}\t' "${WORK}/a.out")"
  if [[ "${result_line}" != *'***'* || "${result_line}" == *"${FAKE_VALUE}"* ]]; then
    fail "確かめ(a)の伏せ字が効いていない。作り直しません"
  fi
  echo "確かめ(a): 伏せ字=効いている"
fi

rc=0
timeout 20 docker run --rm "${VERIFY_ARGS[@]}" -dry-run >"${WORK}/b.out" 2>&1 || rc=$?
echo "確かめ(b): 番号=${rc}"
{ [ "${rc}" -eq 124 ] || [ "${rc}" -eq 0 ]; } || fail "確かめ(b)が不合格。作り直しません"

# 4. 今の promtail を探す（止まっている入れ物も）
ids_raw="$(docker compose ps -aq promtail)"
IDS=()
for id in ${ids_raw}; do IDS+=("${id}"); done
echo "今の promtail の入れ物: ${#IDS[@]} 件"

need_recreate=0
CID=""
if [ "${#IDS[@]}" -eq 0 ]; then
  echo "入れ物が無い。控えは写せないため、1 回分全部の読み直しになります"
  docker volume inspect "${VOLUME}" >/dev/null 2>&1 || docker volume create "${VOLUME}" >/dev/null
  need_recreate=1
elif [ "${#IDS[@]}" -ge 2 ]; then
  echo "入れ物が 2 件以上。引っ越しを飛ばして作り直します"
  need_recreate=1
else
  CID="${IDS[0]}"
  # 5. 引っ越しの要否は、今の入れ物が置き場を取り付けているかで決める
  mounts="$(docker inspect -f '{{range .Mounts}}{{println .Name}}{{end}}' "${CID}")"
  if grep -qx "${VOLUME}" <<<"${mounts}"; then
    echo "控えは引っ越し済み"
  else
    # 6. 控えの引っ越し
    status="$(docker inspect -f '{{.State.Status}}' "${CID}")"
    echo "控えを引っ越します（今の状態: ${status}）"
    if [ "${status}" = "running" ]; then
      # 止める途中の打ち切りでも起こし直せるよう、印は止める直前に立てる
      STOPPED=1
      docker stop "${CID}" >/dev/null
    fi
    docker cp "${CID}:/tmp/positions.yaml" "${WORK}/positions.yaml"
    paths="$(grep -cE '^[[:space:]]*(\?[[:space:]]+)?/var/' "${WORK}/positions.yaml" || true)"
    before="$(wc -l <"${WORK}/positions.yaml" | tr -d '[:space:]')"
    echo "控え: 場所の行=${paths} 全部の行=${before}"
    [ "${paths}" -ge 1 ] || fail "控えに読んでいるファイルの場所が無い。作り直しません"
    docker volume inspect "${VOLUME}" >/dev/null 2>&1 || docker volume create "${VOLUME}" >/dev/null
    docker run --rm -i -v "${VOLUME}:${MOUNT_DIR}" --entrypoint sh "${IMAGE}" \
      -c "cat > ${POSITIONS}" <"${WORK}/positions.yaml"
    after="$(docker run --rm -i -v "${VOLUME}:${MOUNT_DIR}" --entrypoint sh "${IMAGE}" \
      -c "wc -l < ${POSITIONS}" </dev/null | tr -d '[:space:]')"
    echo "置き場の控え: 全部の行=${after}"
    [ "${after}" = "${before}" ] || fail "置き場の控えの行の数が合わない。作り直しません"
    MIGRATED=1
    need_recreate=1
  fi

  # 7. 作り直すかを決める
  status="$(docker inspect -f '{{.State.Status}}' "${CID}")"
  if [ "${status}" != "running" ]; then
    echo "理由: 入れ物が動いていない（状態: ${status}）"
    need_recreate=1
  fi
  # 動いていない入れ物は読まない（すぐ上で作り直しに決まっている）
  if [ "${status}" = "running" ]; then
    if ! docker exec "${CID}" cat "${INNER_CONFIG}" >"${WORK}/inner.yml"; then
      echo "理由: 入れ物の中の設定を読めない"
      need_recreate=1
    elif [ "$(sha_of "${WORK}/inner.yml")" != "$(sha_of "${CONFIG}")" ]; then
      echo "理由: 設定の sha256 が不一致"
      need_recreate=1
    fi
  fi
  image_now="$(docker inspect -f '{{.Config.Image}}' "${CID}")"
  if [ "${image_now}" != "${IMAGE}" ]; then
    echo "理由: 像が違う"
    need_recreate=1
  fi
  want_hash="$(docker compose config --hash promtail 2>/dev/null | awk '{print $2}')" || want_hash=""
  if [ -z "${want_hash}" ]; then
    echo "指紋を読めない（作り直しの理由に数えません）"
  else
    have_hash="$(docker inspect -f '{{index .Config.Labels "com.docker.compose.config-hash"}}' "${CID}")"
    if [ "${have_hash}" != "${want_hash}" ]; then
      echo "理由: compose の定義の指紋が不一致"
      need_recreate=1
    fi
  fi
fi

# 行の数を聞く。成功なら数を出す。問い合わせの失敗は 0 以外で返る
count_lines() {
  local secs="$1"
  curl -s --max-time 30 -G "${LOKI_URL}/loki/api/v1/query" \
    --data-urlencode "query=sum(count_over_time({job=~\".+\"}[${secs}s]))" >"${WORK}/loki.json" || return 1
  python3 -c '
import json, sys
try:
    body = json.load(open(sys.argv[1]))
    assert body["status"] == "success"
    result = body["data"]["result"]
    print(int(float(result[0]["value"][1])) if result else 0)
except Exception:
    sys.exit(1)
' "${WORK}/loki.json"
}

# 9. 起きているかの確かめ。引数: 作り直した回か(0/1)・RC0・T0
# 返り値: 0=合格 / 2=起きない・再起動を繰り返す / 1=それ以外の不合格
check_running() {
  local recreated="$1" rc0="$2" t0="$3"
  local ids id status count started secs lines try
  sleep "${WAIT_SECONDS}"
  ids="$(docker compose ps -aq promtail)" || ids=""
  id="${ids%%$'\n'*}"
  if [ -z "${id}" ]; then
    echo "確かめ: 入れ物が無い"
    [ "${recreated}" = "1" ] && return 2
    return 1
  fi
  status="$(docker inspect -f '{{.State.Status}}' "${id}")" || status="unknown"
  count="$(docker inspect -f '{{.RestartCount}}' "${id}")" || count="unknown"
  echo "確かめ: 状態=${status} 再起動の回数=${count}"
  if [ "${recreated}" = "1" ]; then
    if [ "${status}" != "running" ] || [ "${count}" != "0" ]; then
      return 2
    fi
  elif [ "${status}" != "running" ] || [ "${count}" != "${rc0}" ]; then
    return 1
  fi
  started="$(docker inspect -f '{{.State.StartedAt}}' "${id}")" || return 1
  if [ "${recreated}" = "1" ]; then
    if ! awk -v a="$(date -d "${started}" +%s.%N)" -v b="${t0}" 'BEGIN { exit !(a > b) }'; then
      echo "確かめ: 起きた時刻が作り直しより前"
      return 1
    fi
  fi
  if ! docker exec "${id}" cat "${INNER_CONFIG}" >"${WORK}/check.yml" ||
    [ "$(sha_of "${WORK}/check.yml")" != "$(sha_of "${CONFIG}")" ]; then
    echo "確かめ: 設定の sha256 が不一致"
    return 1
  fi
  echo "確かめ: 設定の sha256 が一致"
  for try in 0 1 2 3 4; do
    if [ "${recreated}" = "1" ]; then
      secs=$(($(date +%s) - $(date -d "${started}" +%s)))
      [ "${secs}" -ge 1 ] || secs=1
    else
      secs=3600
    fi
    if ! lines="$(count_lines "${secs}")"; then
      echo "確かめ: Loki への問い合わせが失敗"
      return 1
    fi
    echo "確かめ: 直近 ${secs} 秒の行の数=${lines}"
    [ "${lines}" -gt 0 ] && return 0
    [ "${recreated}" = "1" ] && [ "${try}" -lt 4 ] || break
    sleep "${RETRY_SECONDS}"
  done
  echo "確かめ: Loki に行が届かない"
  return 1
}

# 8. 作り直す。up が失敗したら 0 以外で返る（STOPPED=1 のまま。trap が起こしにいく）
T0=0
recreate() {
  T0="$(date +%s.%N)"
  STOPPED=1
  if ! docker compose up -d --no-build --no-deps --force-recreate promtail; then
    echo "docker compose up が失敗"
    return 1
  fi
  STOPPED=0
}

# 10. (ア) の戻してよい条件
can_restore() {
  local filename
  [ -s "${GOOD_FILE}" ] || {
    echo "戻さない: 控えの設定が無い"
    return 1
  }
  filename="$(awk '/^[^ \t#]/ {block=$1} block=="positions:" && $1=="filename:" {print $2; exit}' "${GOOD_FILE}")"
  [ "${filename}" = "${POSITIONS}" ] || {
    echo "戻さない: 控えの設定の位置の控えの場所が違う"
    return 1
  }
  # 伏せ字の段が、今の設定の係ごとに、控えの方が少なくないこと
  awk '
    FNR == 1 { file++; job = "" }
    /^[ \t]*-[ \t]*job_name:/ {
      job = $0
      sub(/^[ \t]*-[ \t]*job_name:[ \t]*/, "", job)
      sub(/[ \t]*(#.*)?$/, "", job)
      if (file == 2) now[job] += 0
      next
    }
    /^[ \t]*-[ \t]*replace:/ {
      if (file == 1) good[job]++; else now[job]++
    }
    END { for (j in now) if (good[j] + 0 < now[j]) exit 1 }
  ' "${GOOD_FILE}" "${CONFIG}" || {
    echo "戻さない: 控えの設定の伏せ字の段が今の設定より少ない"
    return 1
  }
}

restore_good() {
  can_restore || return 0
  echo "確かめに通った最後の設定へ戻して作り直します"
  cp "${GOOD_FILE}" "${CONFIG}"
  if ! recreate; then
    return 0
  fi
  RESTORED=1
  if check_running 1 0 "${T0}"; then
    echo "戻した後の確かめ: 合格"
  else
    echo "戻した後の確かめ: 不合格"
  fi
}

check_rc=0
if [ "${need_recreate}" = "1" ]; then
  RECREATED=1
  if recreate; then
    check_running 1 0 "${T0}" || check_rc=$?
  else
    check_rc=2
  fi
else
  echo "作り直しは不要"
  rc0="$(docker inspect -f '{{.RestartCount}}' "${CID}")"
  check_running 0 "${rc0}" 0 || check_rc=$?
fi

if [ "${check_rc}" -eq 0 ]; then
  cp "${CONFIG}" "${GOOD_FILE}"
  SUCCESS=1
  exit 0
fi
if [ "${check_rc}" -eq 2 ] && [ "${RECREATED}" = "1" ]; then
  restore_good
fi
fail "promtail の反映が確かめに通らない"
