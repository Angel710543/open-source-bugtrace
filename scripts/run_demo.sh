#!/usr/bin/env bash
set -euo pipefail

python -m bugtrace demo --output-dir data/demo
python -m bugtrace serve --data-dir data/demo --port 5000
