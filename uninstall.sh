#!/usr/bin/env bash
# Removes Rei. Asks separately before deleting your personal data (memory, voice print, key).
set -uo pipefail
V="${XDG_DATA_HOME:-$HOME/.local/share}"; A="$HOME/.local/share/rei"; B="$HOME/.local/share/rei-backup/dconf.ini"
ask() { local c; read -rp "$1 [y/N] " c || c=; [[ "$c" =~ ^[eEyY] ]]; }
ask "Remove Rei?" || exit 0
systemctl --user disable --now rei.service 2>/dev/null
rm -f "$HOME/.config/systemd/user/rei.service" "$HOME/.local/bin/rei" "$HOME/.mozilla/native-messaging-hosts/rei_tabs.json"
systemctl --user daemon-reload 2>/dev/null
for u in voice launcher vinyl; do gnome-extensions disable "$u@rei" 2>/dev/null; rm -rf "$V/gnome-shell/extensions/$u@rei"; done
rm -rf "$HOME/.local/share/rei-claude-window" "$HOME/.cache/rei"
rm -f "$HOME/.local/share/applications/local.rei.claude.desktop" "$HOME/.claude/themes/rei.json"
find "$HOME/.config/zen" "$HOME/.zen" -maxdepth 3 -name 'rei@rei.xpi' -delete 2>/dev/null
if [ -f "$B" ] && ask "Restore the look you had before?"; then
  while read -r p; do dconf reset -f "$p"; done <<< $'/org/gnome/desktop/background/\n/org/gnome/shell/extensions/dash-to-panel/'
  dconf load / < "$B"
  rm -rf "$(dirname "$B")" "$HOME/.local/share/backgrounds/rei.png"
fi
if [ -d "$A" ]; then
  if ask "Also DELETE Rei's memory, your voice print, the models and your Gemini key?"; then rm -rf "$A" "$HOME/.config/rei"
  else echo "Kept: $A and ~/.config/rei"; fi
fi
[ ! -f /etc/udev/rules.d/60-rei-uinput.rules ] || echo "To remove the input rule too: sudo rm /etc/udev/rules.d/60-rei-uinput.rules"
echo "If you installed the Zen extension, delete the xpinstall.signatures.required line from Zen's user.js to turn the signature check back on."
echo "Done. Log out and back in."
