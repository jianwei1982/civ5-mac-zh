#!/bin/zsh -f
set -eu
cd -- "${0:A:h}"
for py in /Library/Frameworks/Python.framework/Versions/3.{14,13,12,11}/bin/python3 \
          /opt/homebrew/bin/python3 /usr/local/bin/python3 \
          /opt/homebrew/bin/python3.{14,13,12,11} /usr/local/bin/python3.{14,13,12,11}; do
    if [[ -x "$py" ]] && "$py" -I -B -c 'import sys; sys.exit(not ((3,11) <= sys.version_info[:2] <= (3,14)))'; then
        exec "$py" -I -B "$PWD/civ5.py" "$@"
    fi
done
echo '请先从 https://www.python.org/downloads/macos/ 安装 Python 3.11 至 3.14，建议 3.14。'
exit 1
