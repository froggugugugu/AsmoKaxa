#!/bin/bash
# AsmoKaxa（家族カレンダー）インストーラ (Raspberry Pi OS / デスクトップ版)
# 使い方: このフォルダをラズパイにコピーして  bash install.sh
set -e
DIR="$(cd "$(dirname "$0")" && pwd)"
USER_NAME="$(id -un)"

echo "== パッケージをインストール =="
sudo apt-get update
sudo apt-get install -y python3-venv fonts-noto-cjk
CHROME="$(command -v chromium-browser || command -v chromium || true)"
if [ -z "$CHROME" ]; then
  sudo apt-get install -y chromium-browser || sudo apt-get install -y chromium
  CHROME="$(command -v chromium-browser || command -v chromium)"
fi

echo "== Python環境を作成 =="
python3 -m venv "$DIR/venv"
"$DIR/venv/bin/pip" install -r "$DIR/requirements.txt"

echo "== サーバーを自動起動に登録 =="
sudo tee /etc/systemd/system/asmokaxa.service >/dev/null <<EOF
[Unit]
Description=AsmoKaxa server
After=network-online.target
Wants=network-online.target

[Service]
User=$USER_NAME
WorkingDirectory=$DIR
ExecStart=$DIR/venv/bin/python $DIR/server.py
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
sudo systemctl daemon-reload
sudo systemctl enable --now asmokaxa.service

echo "== 画面のバックライトをアプリから消せるようにする =="
sudo tee /etc/udev/rules.d/99-asmokaxa-backlight.rules >/dev/null <<EOF
ACTION=="add", SUBSYSTEM=="backlight", RUN+="/bin/chown $USER_NAME /sys/class/backlight/%k/bl_power /sys/class/backlight/%k/brightness"
EOF
sudo udevadm control --reload
sudo udevadm trigger --action=add --subsystem-match=backlight

echo "== 画面から電源を切れるようにする =="
SUDOERS="$(mktemp)"
echo "$USER_NAME ALL=(root) NOPASSWD: /usr/bin/systemctl poweroff, /usr/bin/systemctl reboot" > "$SUDOERS"
sudo visudo -cf "$SUDOERS"
sudo install -m 440 -o root -g root "$SUDOERS" /etc/sudoers.d/asmokaxa
rm -f "$SUDOERS"

echo "== 画面(キオスク)を自動起動に登録 =="
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/asmokaxa.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=AsmoKaxa
Exec="$DIR/kiosk.sh"
X-GNOME-Autostart-enabled=true
EOF

echo
echo "完了しました。 sudo reboot で再起動するとカレンダーが全画面で表示されます。"
echo "タイムゾーンが日本でない場合:  sudo timedatectl set-timezone Asia/Tokyo"
