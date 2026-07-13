#!/usr/bin/env bash
set -Eeuo pipefail
ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python3 -m py_compile "$ROOT"/patch_upstream.py "$ROOT"/web/*.py
python3 "$ROOT/tests/test_patcher.py"
"$ROOT/tests/test_overlay_syntax.sh"
bash -n "$ROOT/install.sh" "$ROOT/update.sh" "$ROOT/uninstall.sh"
echo "all local tests: OK"
# Release invariants.
! grep -qE '\bufw\b' "$ROOT/install.sh" "$ROOT/update.sh"
grep -q 'TNFS_PANEL_BIND=0.0.0.0:8088' "$ROOT/install.sh"
grep -q '\${TNFS_PANEL_BIND}' "$ROOT/systemd/tnfs-panel.service"
grep -q 'class="checkline"' "$ROOT/web/templates/dashboard.html"
grep -q 'class="folder-create-form"' "$ROOT/web/templates/dashboard.html"
grep -q "url_for('set_language'" "$ROOT/web/templates/base.html"
grep -q "url_for('index')" "$ROOT/web/templates/base.html"
echo "release invariants: OK"
