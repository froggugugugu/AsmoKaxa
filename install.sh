#!/bin/bash
# 家族カレンダー インストーラ (Raspberry Pi OS / デスクトップ版)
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
sudo tee /etc/systemd/system/family-calendar.service >/dev/null <<EOF
[Unit]
Description=Family Calendar server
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
sudo systemctl enable --now family-calendar.service

echo "== 画面(キオスク)を自動起動に登録 =="
mkdir -p "$HOME/.config/autostart"
cat > "$HOME/.config/autostart/family-calendar.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=Family Calendar
Exec=$CHROME --kiosk --noerrdialogs --disable-infobars --disable-session-crashed-bubble --disable-pinch --overscroll-history-navigation=0 --check-for-update-interval=31536000 --password-store=basic http://localhost:8080/
X-GNOME-Autostart-enabled=true
EOF

echo
echo "完了しました。 sudo reboot で再起動するとカレンダーが全画面で表示されます。"
echo "タイムゾーンが日本でない場合:  sudo timedatectl set-timezone Asia/Tokyo"
