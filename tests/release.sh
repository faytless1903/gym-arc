#!/usr/bin/env bash
# Veröffentlichen: erst prüfen lassen, nur bei Grün nach main. Aufruf: tests/release.sh "v244: Text"  (ohne Text: letzten Commit nehmen)
set -euo pipefail
cd "$(dirname "$0")/.."; R=faytless1903/gym-arc
git fetch -q origin main
if [ -n "${1:-}" ]; then git add -A; git -c user.name=faytless1903 -c user.email=faytless1903@users.noreply.github.com commit -qm "$1"; fi
[ -z "$(git status --porcelain)" ] || { echo "Es gibt nicht gespeicherte Änderungen."; exit 1; }
git merge-base --is-ancestor origin/main HEAD || { echo "main ist weiter – erst git pull."; exit 1; }
python3 tests/check_static.py
SHA=$(git rev-parse HEAD); git -c push.negotiate=true push -qf origin HEAD:pruefung
echo "Prüfung läuft für ${SHA:0:7} …"
for i in $(seq 1 90); do
  sleep 10
  S=$(gh api "repos/$R/actions/runs?head_sha=$SHA&branch=pruefung&per_page=1" --jq '.workflow_runs[0] | "\(.status) \(.conclusion) \(.id)"' 2>/dev/null || true)
  case "$S" in
    "completed success "*) git -c push.negotiate=true push -q origin "$SHA:main"; echo "Grün – veröffentlicht."; exit 0;;
    completed*) echo "ROT – nicht veröffentlicht ($S)"; gh api "repos/$R/actions/runs/${S##* }/jobs" --jq '.jobs[] | "\(.name): \(.conclusion)"' || true; exit 1;;
  esac
done
echo "Keine Antwort nach 15 Minuten – nicht veröffentlicht."; exit 1
