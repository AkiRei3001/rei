#!/usr/bin/env bash
# Rei installer (Arch Linux and derivatives, GNOME 50+)
#   bash install.sh                  asks before every optional step
#   bash install.sh --no-assistant   desktop parts only (downloads no models)
#   bash install.sh --no-packages    skips the pacman step
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
ASSISTANT=1; PACKAGES=1
for a in "$@"; do case "$a" in
  --no-assistant) ASSISTANT=0;; --no-packages) PACKAGES=0;;
  *) sed -n '2,5p' "$0"; exit 1;; esac; done

V="${XDG_DATA_HOME:-$HOME/.local/share}"; A="$HOME/.local/share/rei"; E="$V/gnome-shell/extensions"
say()  { printf '\n\e[1;38;5;209m▸ %s\e[0m\n' "$*"; }
ask() { local c; read -rp "  $1 [y/N] " c || c=; [[ "$c" =~ ^[eEyY] ]]; }

[ "$(id -u)" -ne 0 ] || { echo "Do not run as root; sudo is asked for when needed."; exit 1; }
command -v gnome-shell >/dev/null || { echo "GNOME Shell was not found."; exit 1; }
ver=$(gnome-shell --version | grep -oE '[0-9]+' | head -1)
[ "$ver" -ge 50 ] || { echo "GNOME 50 or newer is required (you have $ver)."; exit 1; }

if [ "$PACKAGES" = 1 ]; then
  command -v pacman >/dev/null || { echo "No pacman: install the packages in packages.txt yourself, then run with --no-packages."; exit 1; }
  say "Packages"
  grep -vE '^(#|$)' packages.txt | xargs sudo pacman -S --needed
fi

say "GNOME extensions: voice control, app launcher, vinyl player"
mkdir -p "$E"
for e in extensions/*@rei; do
  u=$(basename "$e"); rm -rf "${E:?}/$u"; cp -r "$e" "$E/$u"
  [ ! -d "$E/$u/schemas" ] || glib-compile-schemas "$E/$u/schemas"
done
python3 - <<'P'
from gi.repository import Gio
s = Gio.Settings.new("org.gnome.shell"); l = s.get_strv("enabled-extensions"); rei = ("voice@rei", "launcher@rei", "vinyl@rei")
s.set_strv("enabled-extensions", l + [x for x in rei if x not in l])
s.set_strv("disabled-extensions", [x for x in s.get_strv("disabled-extensions") if x not in rei]); Gio.Settings.sync()     # left there by an earlier uninstall
P

if ask "Install the Claude window? (Super+C, needs Claude Code)"; then
  C="$HOME/.local/share/rei-claude-window"; mkdir -p "$C" "$HOME/.local/share/applications" "$HOME/.claude/themes"
  install -m755 claude-window/window.py "$C/"; install -m644 claude-window/icon.svg "$C/"
  install -m644 claude-window/rei.json "$HOME/.claude/themes/"
  sed "s|@HOME@|$HOME|g" claude-window/local.rei.claude.desktop > "$HOME/.local/share/applications/local.rei.claude.desktop"
fi

if ask "Apply the look? (left panel, dark theme, wallpaper; your old settings are backed up)"; then
  python3 look/apply.py
fi

if [ "$ASSISTANT" = 1 ]; then
  say "Rei voice assistant"
  mkdir -p "$A/voices" "$A/models/whisper-small" "$A/models/whisper-turbo" "$A/models/speaker" "$HOME/.local/bin" "$HOME/.config/systemd/user"
  cp assistant/*.py assistant/demo.html "$A/"; chmod +x "$A/demo.py" "$A/zen_bridge.py"
  install -m755 assistant/rei "$HOME/.local/bin/rei"; install -m644 assistant/rei.service "$HOME/.config/systemd/user/"
  [ -x "$A/venv/bin/python" ] || python3 -m venv "$A/venv"
  "$A/venv/bin/pip" install -q --upgrade pip
  "$A/venv/bin/pip" install -q -r assistant/requirements.txt

  fetch() { # url target sha256
    if [ -f "$2" ] && echo "$3  $2" | sha256sum -c --status; then echo "  already there: $(basename "$2")"; return; fi
    echo "  downloading: $1"; curl -fL --retry 3 -C - -o "$2.part" "$1"
    echo "$3  $2.part" | sha256sum -c --status || { rm -f "$2.part"; echo "  The downloaded file is broken, please try again."; exit 1; }
    mv "$2.part" "$2"; }
  hf() { # repo folder sha256 files...
    local d=$1 k=$2 s=$3; shift 3
    for f in "$@"; do [ -s "$k/$f" ] || curl -fsSL --retry 3 -o "$k/$f" "https://huggingface.co/$d/resolve/main/$f"; done
    fetch "https://huggingface.co/$d/resolve/main/model.bin" "$k/model.bin" "$s"; }
  say "Models (small: 0.5 GB)"
  hf Systran/faster-whisper-small "$A/models/whisper-small" 3e305921506d8872816023e4c273e75d2419fb89b24da97b4fe7bce14170d671 config.json tokenizer.json vocabulary.txt
  fetch https://github.com/k2-fsa/sherpa-onnx/releases/download/speaker-recongition-models/3dspeaker_speech_eres2net_base_200k_sv_zh-cn_16k-common.onnx \
    "$A/models/speaker/eres2net.onnx" 78d4730ad5a6dc1ed86914e2d76c796c6bfc6852f558dd1cbb9b16abd3c3f672
  if [ -e /dev/nvidia0 ] && ask "NVIDIA card found. Also download the larger, more accurate model? (about 3 GB, needs 4 GB of video memory)"; then
    "$A/venv/bin/pip" install -q -r assistant/requirements-nvidia.txt
    hf deepdml/faster-whisper-large-v3-turbo-ct2 "$A/models/whisper-turbo" e76620f83d5f5b69efd3d87e3dc180c1bd21df9fbebacfd4335e5e1efcc018da \
      config.json tokenizer.json vocabulary.json preprocessor_config.json
  fi
  systemctl --user daemon-reload
  systemctl --user enable rei.service
  systemctl --user enable --now ydotool.service 2>/dev/null || true
  if [ ! -w /dev/uinput ] && ask "Allow access to /dev/uinput so Rei can paste text? (sudo, adds a udev rule)"; then
    echo 'KERNEL=="uinput", SUBSYSTEM=="misc", TAG+="uaccess", OPTIONS+="static_node=uinput"' | sudo tee /etc/udev/rules.d/60-rei-uinput.rules >/dev/null
    sudo udevadm control --reload && sudo udevadm trigger /dev/uinput || true
  fi

  P=$(find "$HOME/.config/zen" "$HOME/.zen" -maxdepth 2 -name prefs.js -printf '%T@ %h\n' 2>/dev/null | sort -rn | head -1 | cut -d' ' -f2- || true)
  if [ -n "$P" ]; then
    echo "  Zen browser found. Rei's tab extension is unsigned, so Zen's extension signature check would be TURNED OFF."
    echo "  This lowers security. Without it sites still open and tab commands use keyboard shortcuts instead."
    if ask "Install it anyway?"; then
      mkdir -p "$P/extensions" "$HOME/.mozilla/native-messaging-hosts"
      python3 - "$P/extensions/rei@rei.xpi" <<'X'
import sys, zipfile
with zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED) as z:
    for f in ("manifest.json", "background.js"): z.write(f"assistant/zen-extension/{f}", f)
X
      printf '{"name": "rei_tabs", "description": "Rei tab bridge", "path": "%s/zen_bridge.py", "type": "stdio", "allowed_extensions": ["rei@rei"]}\n' "$A" \
        > "$HOME/.mozilla/native-messaging-hosts/rei_tabs.json"
      grep -qs 'xpinstall.signatures.required' "$P/user.js" || echo 'user_pref("xpinstall.signatures.required", false);' >> "$P/user.js"
      echo "  Restart Zen and enable Rei on the add-ons page."
    fi
  fi
fi

say "Done"
echo "  1) Log out and back in (GNOME only loads new extensions then)."
[ "$ASSISTANT" = 0 ] || echo "  2) Add your free Gemini key:  rei key   (https://aistudio.google.com/apikey)"
echo "  To remove: bash uninstall.sh"
