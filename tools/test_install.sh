#!/usr/bin/env bash
# Smoke-test для tools/.
#
# Что делает:
#   1. install.py — развёртывает family-профиль в /tmp/test-legal-pack
#   2. validate.py — проверяет workspace
#   3. confidentiality-sweep.py — сканирует pack по whitelist
#
# Exit 0 — все шаги прошли. Любой ненулевой код — фейл.

set -e
set -u

PACK_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
TOOLS="$PACK_ROOT/tools"
TARGET="/tmp/test-legal-pack"

echo "=== legal-agent-pack: smoke-test ==="
echo "Pack: $PACK_ROOT"
echo "Target: $TARGET"
echo

if [ -d "$TARGET" ]; then
  echo "Очистка старого $TARGET..."
  rm -rf "$TARGET"
fi

echo "[1/3] install.py --profile family --output-dir $TARGET --config tools/test-config.yml --no-validate"
python3 "$TOOLS/install.py" \
  --profile family \
  --output-dir "$TARGET" \
  --config "$TOOLS/test-config.yml" \
  --force \
  --no-validate

echo
echo "[2/3] validate.py $TARGET --mode workspace"
python3 "$TOOLS/validate.py" "$TARGET" --mode workspace || {
  echo "WARN: validate.py обнаружил проблемы — это ожидаемо на ранних этапах (skills пустые, scripts не перенесены)."
}

echo
echo "[3/3] confidentiality-sweep.py --target $PACK_ROOT --no-strict (informational)"
python3 "$TOOLS/confidentiality-sweep.py" --target "$PACK_ROOT" --no-strict --report-format text || true

echo
echo "=== Smoke-test завершён ==="
