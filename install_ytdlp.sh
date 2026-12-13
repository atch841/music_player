#!/bin/bash
# Install yt-dlp on Raspberry Pi OS Buster (armv7l).
# Current yt-dlp needs Python 3.11+ and a JavaScript runtime for YouTube, but Buster only has
# Python 3.7 and glibc 2.28, so this builds Python 3.13 and QuickJS from source into /opt:
#   /opt/python3.13  Python
#   /opt/quickjs     QuickJS (JS runtime for yt-dlp's YouTube support)
#   /opt/yt-dlp      venv with yt-dlp
# Takes about an hour on a Pi 4.
set -euo pipefail

PY_VER=3.13.18
QJS_VER=2026-06-04
BUILD_DIR=${BUILD_DIR:-$HOME/build}

mkdir -p "$BUILD_DIR"
cd "$BUILD_DIR"

echo "== download"
[ -f "Python-${PY_VER}.tar.xz" ] || curl -fsSLO "https://www.python.org/ftp/python/${PY_VER}/Python-${PY_VER}.tar.xz"
[ -f "quickjs-${QJS_VER}.tar.xz" ] || curl -fsSLO "https://bellard.org/quickjs/quickjs-${QJS_VER}.tar.xz"

echo "== quickjs"
mkdir -p quickjs && tar xf "quickjs-${QJS_VER}.tar.xz" -C quickjs --strip-components=1
# 32-bit ARM needs libatomic for 64-bit atomics
make -C quickjs -j4 qjs EXTRA_LIBS=-latomic HOST_LIBS="-lm -ldl -lpthread -latomic"
sudo install -D -m 755 quickjs/qjs /opt/quickjs/bin/qjs

echo "== python"
mkdir -p python && tar xf "Python-${PY_VER}.tar.xz" -C python --strip-components=1
cd python
./configure --prefix=/opt/python3.13
make -j4
sudo make altinstall
cd ..

echo "== yt-dlp"
sudo /opt/python3.13/bin/python3.13 -m venv /opt/yt-dlp
# skip /etc/pip.conf (piwheels wheels are built for newer glibc), install from PyPI only
sudo env PIP_CONFIG_FILE=/dev/null /opt/yt-dlp/bin/pip install --upgrade pip
sudo env PIP_CONFIG_FILE=/dev/null /opt/yt-dlp/bin/pip install "yt-dlp[default]"
/opt/yt-dlp/bin/yt-dlp --version
