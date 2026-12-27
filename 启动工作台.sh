#!/bin/sh
set -eu
cd "$(dirname "$0")"
if [ -x .venv/bin/python ]; then
    exec .venv/bin/python -m stencil_review.ui "$@"
fi
if command -v stencil-review-ui >/dev/null 2>&1; then
    exec stencil-review-ui "$@"
fi
echo '请先按 README.md 创建 Python 环境并安装项目。' >&2
exit 1
