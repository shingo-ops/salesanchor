#!/bin/bash
# 標準の値の投入（ADR-1104・design.md の便1）。便1の反映の後に1回だけ流す。
# 流すのは Opus 本体か PO だけ。順番: precheck → dryrun → commit → verify（戻すとき: rollback。便2の写しの前だけ）
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SEED="$HERE/../../../../scripts/db/seed_shared_roles.sql"
SSH=(ssh -F /dev/null -i "$HOME/.ssh/manual-only/id_ed25519" -o IdentitiesOnly=yes ubuntu@49.212.137.46)
PSQL="docker exec -i astro-webapp-postgres-1 psql -U jarvis -d jarvis_db -v ON_ERROR_STOP=1 -X"
step="${1:-}"
case "$step" in
  precheck|verify|rollback)
    "${SSH[@]}" "$PSQL" < "$HERE/$step.sql" ;;
  dryrun)
    { cat "$HERE/head.sql" "$SEED" "$HERE/verify.sql"; echo "ROLLBACK;"; } | "${SSH[@]}" "$PSQL" ;;
  commit)
    { cat "$HERE/head.sql" "$SEED" "$HERE/verify.sql"; echo "COMMIT;"; } | "${SSH[@]}" "$PSQL" ;;
  *) echo "使い方: bash run.sh precheck|dryrun|commit|verify|rollback" >&2; exit 2 ;;
esac
