#!/bin/bash
cd "$(dirname "$0")" || exit 1
export PATH="$HOME/.local/bin:/usr/local/bin:/opt/homebrew/bin:$PATH"
if [ ! -x .runtime/bin/python ] || [ ! -f .runtime/.zhiliu-version ] || ! shasum -a 256 requirements.txt | grep -q "^$(cat .runtime/.zhiliu-version) "; then
  python3 setup_translation.py || echo '翻译组件未就绪，先启动中文来源和本地缓存。'
fi
python3 app.py
if [ $? -ne 0 ]; then read -r -p '启动失败，按回车关闭。'; fi
