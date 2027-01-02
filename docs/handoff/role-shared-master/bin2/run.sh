#!/bin/bash
# 便2の写しと切り替えの手順（ADR-1104・design.md「便2の入れ替えの順」）。流すのは Opus 本体か PO だけ。
# 合流の直前: copy-dryrun → copy-commit → compare
# 反映の直後: compare → invites-dryrun → invites-commit
# 戻し（反映の前だけ）: rollback
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
SSH=(ssh -F /dev/null -i "$HOME/.ssh/manual-only/id_ed25519" -o IdentitiesOnly=yes ubuntu@49.212.137.46)
PSQL="docker exec -i astro-webapp-postgres-1 psql -U jarvis -d jarvis_db -v ON_ERROR_STOP=1 -X"
case "${1:-}" in
  compare)        { echo "BEGIN ISOLATION LEVEL REPEATABLE READ;"; cat "$HERE/compare.sql"; echo "ROLLBACK;"; } | "${SSH[@]}" "$PSQL" ;;
  copy-dryrun)    { cat "$HERE/copy.sql" "$HERE/compare.sql"; echo "ROLLBACK;"; } | "${SSH[@]}" "$PSQL" ;;
  copy-commit)    { cat "$HERE/copy.sql" "$HERE/compare.sql"; echo "COMMIT;"; } | "${SSH[@]}" "$PSQL" ;;
  invites-dryrun) { cat "$HERE/invites.sql"; echo "ROLLBACK;"; } | "${SSH[@]}" "$PSQL" ;;
  invites-commit) { cat "$HERE/invites.sql"; echo "COMMIT;"; } | "${SSH[@]}" "$PSQL" ;;
  rollback)       cat "$HERE/rollback.sql" | "${SSH[@]}" "$PSQL" ;;
  *) echo "使い方: bash run.sh copy-dryrun|copy-commit|compare|invites-dryrun|invites-commit|rollback" >&2; exit 2 ;;
esac
