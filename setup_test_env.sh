#!/usr/bin/env bash
# Shared web, pipeline and model environment. Set CAPSIS_GNN=1 for CPU GNN tools.
set -euo pipefail
CAPSIS_ROOT="$(cd "$(dirname "$0")" && pwd)"
CAPSIS_ENV="${CAPSIS_ENV:-$HOME/capsis-env}"
CAPSIS_PYTHON="${PYTHON:-python3}"
if [[ ! -x "$CAPSIS_ENV/bin/python" ]]; then
  "$CAPSIS_PYTHON" -c 'import sys; assert (3, 10) <= sys.version_info[:2] <= (3, 12), "Use Python 3.11 or 3.12"'
  "$CAPSIS_PYTHON" -m venv "$CAPSIS_ENV"
fi
CAPSIS_VPY="$CAPSIS_ENV/bin/python"
if [[ "${CAPSIS_GNN:-0}" == 1 ]]; then
  "$CAPSIS_VPY" -m pip install "torch==2.6.0+${CAPSIS_TORCH_BUILD:-cpu}" --index-url "https://download.pytorch.org/whl/${CAPSIS_TORCH_BUILD:-cpu}"
  "$CAPSIS_VPY" -m pip install -r "$CAPSIS_ROOT/requirements-dev.txt" -r "$CAPSIS_ROOT/model/requirements-gnn.txt"
else
  "$CAPSIS_VPY" -m pip install -r "$CAPSIS_ROOT/requirements-dev.txt"
fi
"$CAPSIS_VPY" -m pip check
"$CAPSIS_VPY" -c 'import pathlib,sys,sysconfig; root=pathlib.Path(sys.argv[1]); (pathlib.Path(sysconfig.get_path("purelib"))/"capsis-local.pth").write_text(str(root/"pipeline")+"\n"+str(root/"model")+"\n", encoding="utf-8")' "$CAPSIS_ROOT"
for CAPSIS_PART in pipeline model web; do
  (cd "$CAPSIS_ROOT/$CAPSIS_PART" && "$CAPSIS_VPY" -m pytest -q tests)
done
if [[ "${CAPSIS_GNN:-0}" == 1 ]]; then
  "$CAPSIS_VPY" "$CAPSIS_ROOT/model/scripts/check_env.py"
fi
echo "Ready. Activate with: source \"$CAPSIS_ENV/bin/activate\""
