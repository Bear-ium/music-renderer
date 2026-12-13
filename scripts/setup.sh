#!/usr/bin/env bash
set -u
cd "$(dirname "$0")/.."
pip install -q --break-system-packages -r requirements.txt 2>&1 | grep -v "WARNING" || true
pip install -q --break-system-packages --no-deps tinysoundfont 2>&1 | grep -v "WARNING" || true

sf2="soundfonts/GeneralUser-GS.sf2"
if [ ! -s "$sf2" ]; then
  echo "Downloading GeneralUser GS SoundFont (about 32 MB)"
  tmp_dir="$(mktemp -d)"
  if git clone -q --depth 1 https://github.com/mrbumpy409/GeneralUser-GS.git "$tmp_dir/gus" \
     && [ -s "$tmp_dir/gus/GeneralUser-GS.sf2" ]; then
    mkdir -p soundfonts
    cp "$tmp_dir/gus/GeneralUser-GS.sf2" "$sf2"
  else
    echo "Download failed. Place GeneralUser-GS.sf2 in soundfonts/ or pass --soundfont path.sf2" >&2
  fi
  rm -rf "$tmp_dir"
fi

python3 -m musicrender doctor
