#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
cd "$SCRIPT_DIR"

BLUE='\033[0;34m'
GREEN='\033[0;32m'
RED='\033[0;31m'
NC='\033[0m'

print_help() {
    echo -e "${BLUE}博客发布脚本 (Mac / Linux)${NC}"
    echo "用法: ./publish.sh [选项]"
    echo ""
    echo "选项:"
    echo "  -a, --api <deepseek|gemini>  选择 AI API（默认: deepseek）"
    echo "  -p, --auto-push              跳过预览与确认，直接提交并推送"
    echo "  -n, --no-preview             跳过预览，直接询问是否推送"
    echo "  -d, --draft                  预览时包含 source/_drafts 草稿"
    echo "  --preview-only               仅启动本地预览（不调用 AI、不推送）"
    echo "  --port <端口>                自定义预览端口（默认: 4000）"
    echo "  --skip-ai                    跳过 AI 补全与提交消息生成"
    echo "  -m, --message <msg>          手动指定 Commit 消息"
    echo "  -h, --help                   显示帮助"
    echo ""
    echo "示例:"
    echo "  ./publish.sh                         # AI 补全 + 启动 http://localhost:4000 预览"
    echo "  ./publish.sh --api gemini            # 使用 Gemini API"
    echo "  ./publish.sh --draft                 # 预览含草稿"
    echo "  ./publish.sh --no-preview -m 'docs: fix typo'"
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
    print_help
    exit 0
fi

if [[ -x "$SCRIPT_DIR/.venv/bin/python" ]]; then
    PYTHON_BIN="$SCRIPT_DIR/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
    PYTHON_BIN="python3"
else
    echo -e "${RED}错误: 未找到 Python 3${NC}"
    exit 1
fi

echo -e "${GREEN}▶ 使用 Python: $PYTHON_BIN${NC}"
exec "$PYTHON_BIN" "$SCRIPT_DIR/publish.py" "$@"
