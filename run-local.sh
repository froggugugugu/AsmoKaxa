#!/bin/bash
# Macなど手元のPCで動かして確認する用
# 使い方: bash run-local.sh  → ブラウザで http://localhost:8080/ を開く（止めるときは Ctrl+C）
set -e
cd "$(dirname "$0")"
if [ ! -d .venv ]; then
  python3 -m venv .venv
  .venv/bin/pip install -q -r requirements.txt
fi
echo "カレンダー: http://localhost:${ASMOKAXA_PORT:-8080}/"
echo "設定ページ: http://localhost:${ASMOKAXA_PORT:-8080}/settings"
exec .venv/bin/python server.py
