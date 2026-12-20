#!/bin/sh
set -eu
cd "$(dirname "$0")"
action=${1:-install}
if [ "$#" -gt 0 ]; then shift; fi
case "$action" in
  install)
    py=${WB_PYTHON:-python3.13}
    if ! command -v "$py" >/dev/null; then py=python3; fi
    if [ "$#" -eq 0 ]; then set -- --interactive; fi
    exec "$py" -X utf8 runtime.py install "$@" ;;
  start|stop) exec .venv/bin/python -X utf8 runtime.py "$action" "$@" ;;
  setup|backup|restore) exec .venv/bin/python -X utf8 tools/setup_workspace.py "$action" "$@" ;;
  *) exec .venv/bin/python -X utf8 tools/workbench.py "$action" "$@" ;;
esac
