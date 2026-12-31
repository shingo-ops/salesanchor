#!/usr/bin/env bash
# Loki の 1 日分（UTC）を書き出し、伏せ直して圧縮し、age で暗号化して別の置き場にしまう（ADR-1097・design.md §3）
# 使い方: bash export_day.sh YYYY-MM-DD
# 出すのは日付・件数・ハッシュだけ。行の中身・ラベルの値は出さない（design.md §3-1）
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ARCHIVE_DIR="${ARCHIVE_DIR:-/home/ubuntu/salesanchor-log-archive}"
LOGCLI="${LOGCLI:-logcli}"
AGE="${AGE:-age}"
CURL="${CURL:-curl}"
LOKI_ADDR="${LOKI_ADDR:-http://127.0.0.1:3100}"
RECIPIENTS="${RECIPIENTS:-$HERE/recipients.txt}"
PROMTAIL_YML="${PROMTAIL_YML:-$HERE/../promtail/promtail.yml}"
ALLOWLIST="${ALLOWLIST:-$HERE/allowlist.tsv}"

DATE="${1:-}"
if [[ $# -ne 1 || ! "$DATE" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}$ ]]; then
  echo "usage: export_day.sh YYYY-MM-DD" >&2
  exit 2
fi

MANIFEST="$ARCHIVE_DIR/manifest.tsv"
if [ -f "$MANIFEST" ] && awk -F'\t' -v d="$DATE" '$1 == d { found = 1 } END { exit !found }' "$MANIFEST"; then
  echo "skip date=$DATE"
  exit 0
fi

umask 077
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$ARCHIVE_DIR"
chmod 700 "$ARCHIVE_DIR"

# 翌日の日付と、翌日 0 時の 1 ナノ秒前（ナノ秒の整数）
read -r NEXT_DATE QUERY_TIME < <(python3 -c '
import datetime, sys
day = datetime.date.fromisoformat(sys.argv[1]) + datetime.timedelta(days=1)
midnight = datetime.datetime(day.year, day.month, day.day, tzinfo=datetime.timezone.utc)
print(day.isoformat(), int(midnight.timestamp()) * 1000000000 - 1)
' "$DATE")

# 期待の行数
"$CURL" -fsS -G "$LOKI_ADDR/loki/api/v1/query" \
  --data-urlencode 'query=sum(count_over_time({job=~".+"}[1d]))' \
  --data-urlencode "time=$QUERY_TIME" > "$WORK/expected.json"
EXPECTED="$(python3 -c '
import json, sys
with open(sys.argv[1], encoding="utf-8") as handle:
    result = json.load(handle)["data"]["result"]
print(int(result[0]["value"][1]) if result else 0)
' "$WORK/expected.json")"

# 書き出し（1 時間ずつ、同時に 1 本だけ）
: > "$WORK/all.jsonl"
for h in $(seq 0 23); do
  hh="$(printf '%02d' "$h")"
  from="${DATE}T${hh}:00:00Z"
  if [ "$h" -eq 23 ]; then
    to="${NEXT_DATE}T00:00:00Z"
  else
    to="${DATE}T$(printf '%02d' $((h + 1))):00:00Z"
  fi
  rc=0
  "$LOGCLI" query '{job=~".+"}' --addr="$LOKI_ADDR" --from="$from" --to="$to" --limit=0 --batch=5000 --forward --timezone=UTC --include-common-labels --quiet -o jsonl > "$WORK/$hh.jsonl" 2> "$WORK/$hh.err" || rc=$?
  if [ "$rc" -ne 0 ]; then
    echo "logcli_failed hour=$hh rc=$rc" >&2
    exit 1
  fi
  cat "$WORK/$hh.jsonl" >> "$WORK/all.jsonl"
done

EXPORTED=$(($(wc -l < "$WORK/all.jsonl")))
if [ "$EXPORTED" -ne "$EXPECTED" ]; then
  echo "count_mismatch date=$DATE expected=$EXPECTED exported=$EXPORTED" >&2
  exit 1
fi

# 伏せ直し → 圧縮 → 暗号化
python3 "$HERE/redact_jsonl.py" --promtail "$PROMTAIL_YML" --allowlist "$ALLOWLIST" \
  "$WORK/all.jsonl" "$WORK/redacted.jsonl" "$WORK/counts.txt"
gzip -n -c "$WORK/redacted.jsonl" > "$WORK/redacted.jsonl.gz"

YEAR="${DATE:0:4}"
MONTH="${DATE:5:2}"
DEST_DIR="$ARCHIVE_DIR/$YEAR/$MONTH"
DEST="$DEST_DIR/$DATE.jsonl.gz.age"
DEST_TMP="$DEST_DIR/.$DATE.jsonl.gz.age.tmp"
mkdir -p "$DEST_DIR"
chmod 700 "$ARCHIVE_DIR/$YEAR" "$DEST_DIR"
"$AGE" -R "$RECIPIENTS" -o "$DEST_TMP" < "$WORK/redacted.jsonl.gz"
if [ -e "$DEST" ]; then
  rm -f "$DEST_TMP"
  echo "exists_without_manifest date=$DATE" >&2
  exit 1
fi
mv "$DEST_TMP" "$DEST"

# 一覧に 1 行足す
NOT_ALLOWLISTED="$(sed -n 's/^not_allowlisted=//p' "$WORK/counts.txt")"
HITS="$(sed -n 's/^hits //p' "$WORK/counts.txt" | tr ' ' '\n' | cut -d= -f2 | paste -s -)"
SHA256="$(sha256sum "$DEST" | cut -d' ' -f1)"
BYTES=$(($(wc -c < "$DEST")))
WRITTEN_AT="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
if [ ! -f "$MANIFEST" ]; then
  printf 'date\texpected\texported\thits_C1\thits_C2\thits_C3\thits_C4\thits_C5\thits_C6\thits_C7\thits_C8\thits_C9\tnot_allowlisted\tsha256\twritten_at\trewrites\n' > "$MANIFEST"
fi
printf '%s\t%s\t%s\t%s\t%s\t%s\t%s\t0\n' \
  "$DATE" "$EXPECTED" "$EXPORTED" "$HITS" "$NOT_ALLOWLISTED" "$SHA256" "$WRITTEN_AT" >> "$MANIFEST"

echo "ok date=$DATE expected=$EXPECTED exported=$EXPORTED not_allowlisted=$NOT_ALLOWLISTED sha256=$SHA256 bytes=$BYTES"
