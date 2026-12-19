#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Install a portable Blender build *inside the GitHub Actions runner*.
# Nothing is ever downloaded to the phone / local device.
# ---------------------------------------------------------------------------
set -uo pipefail

VERSIONS=("${BLENDER_VER:-}" "4.2.9" "4.2.8" "4.2.7" "4.2.6" "4.2.5" "4.2.3" "4.2.2" "4.2.1" "4.2.0")
DEST="${RUNNER_TEMP:-/tmp}/blender"
mkdir -p "$DEST"

found=0
for ver in "${VERSIONS[@]}"; do
  [ -z "$ver" ] && continue
  for host in \
    "https://download.blender.org/release/Blender4.2" \
    "https://mirrors.aliyun.com/blender/release/Blender4.2" \
    "https://mirrors.tuna.tsinghua.edu.cn/blender/release/Blender4.2" \
    "https://mirror.clarkson.edu/blender/release/Blender4.2" \
    "https://ftp.nluug.nl/pub/graphics/blender/release/Blender4.2" ; do
    url="${host}/blender-${ver}-linux-x64.tar.xz"
    echo "trying ${url}"
    if curl -fL --retry 1 --connect-timeout 20 --max-time 900 -o /tmp/blender.tar.xz "$url" 2>/dev/null && [ -s /tmp/blender.tar.xz ]; then
      echo "downloaded ${url}"
      found=1
      break 2
    fi
    rm -f /tmp/blender.tar.xz
  done
done

BIN=""
if [ "$found" = "1" ]; then
  tar -xJf /tmp/blender.tar.xz -C "$DEST" --strip-components=1
  BIN=$(find "$DEST" -maxdepth 2 -type f -name blender | head -1)
fi

if [ -z "$BIN" ] || [ ! -x "$BIN" ]; then
  echo "binary download failed -> falling back to apt blender"
  sudo apt-get update -qq
  sudo apt-get install -y -qq blender > /tmp/apt_blender.log 2>&1 || tail -30 /tmp/apt_blender.log
  BIN=$(command -v blender || true)
fi

if [ -z "$BIN" ]; then
  echo "FATAL: could not obtain Blender"
  exit 1
fi

echo "BLENDER_BIN=$BIN" >> "$GITHUB_ENV"
"$BIN" --version | head -4

# ---- CJK font for the neon signs ------------------------------------------
mkdir -p scenes/fonts
got_font=0
for u in \
  "https://github.com/googlefonts/noto-cjk/raw/main/Sans/OTF/SimplifiedChinese/NotoSansSC-Bold.otf" \
  "https://raw.githubusercontent.com/googlefonts/noto-cjk/main/Sans/OTF/SimplifiedChinese/NotoSansSC-Bold.otf" \
  "https://cdn.jsdelivr.net/gh/googlefonts/noto-cjk@main/Sans/OTF/SimplifiedChinese/NotoSansSC-Bold.otf" ; do
  if curl -fL --max-time 180 -o scenes/fonts/cjk.otf "$u" 2>/dev/null && [ -s scenes/fonts/cjk.otf ]; then
    echo "font ok: $u"
    got_font=1
    break
  fi
done
if [ "$got_font" = "0" ]; then
  echo "font download failed -> trying fonts-wqy-zenhei"
  sudo apt-get install -y -qq fonts-wqy-zenhei >/dev/null 2>&1 || true
fi
ls -la scenes/fonts || true
