#!/usr/bin/env bash
# 一键启动（开发/试用）：创建虚拟环境、安装依赖、运行服务
#   ./run.sh                 默认监听 0.0.0.0:8000
#   PORT=9000 ./run.sh       换端口
#   HOST=127.0.0.1 ./run.sh  仅本机访问（配合 Nginx 反代时使用）
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"
if ! command -v "$PY" >/dev/null 2>&1; then
  echo "✗ 未找到 python3，请先执行：sudo apt install -y python3 python3-venv python3-pip"; exit 1
fi
if ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "✗ 需要 Python 3.10+，当前为 $("$PY" --version)。Ubuntu 22.04/24.04 自带版本即可。"; exit 1
fi

if [ ! -x .venv/bin/python ]; then
  echo "→ 创建虚拟环境 .venv"
  if ! "$PY" -m venv .venv; then
    echo "✗ 创建虚拟环境失败，请执行：sudo apt install -y python3-venv  后重试"; rm -rf .venv; exit 1
  fi
fi

if [ ! -f .venv/.deps-ok ] || [ requirements.txt -nt .venv/.deps-ok ]; then
  echo "→ 安装依赖（首次约 1-2 分钟）"
  .venv/bin/python -m pip install -q --upgrade pip
  .venv/bin/python -m pip install -q -r requirements.txt
  touch .venv/.deps-ok
fi

if [ ! -f .env ]; then
  cp .env.example .env
  echo "→ 已生成 .env：请编辑它，选择 LLM_PROVIDER 并填入对应密钥（GEMINI_API_KEY / OPENAI_API_KEY / ANTHROPIC_API_KEY / OPENROUTER_API_KEY），或改用已登录的订阅命令行（claude_cli / codex_cli / agy_cli），或 Google 官方的 gemini-api 命令行（gemini_api_cli，同样用 GEMINI_API_KEY），然后重新运行（未填写时只能浏览示例）"
fi

echo "→ 启动：http://${HOST:-0.0.0.0}:${PORT:-8000}"
echo "→ 剖析记录保存在：$(.venv/bin/python -c 'from app.config import settings; print(settings.data_dir)' 2>/dev/null || echo '~/.local/share/reflexive-reader')（与程序目录分离，换新版本不会丢失）"
# 注意：任务状态保存在进程内存中，只能单进程运行，不要加 --workers
exec .venv/bin/python -m uvicorn app.main:app --host "${HOST:-0.0.0.0}" --port "${PORT:-8000}"
