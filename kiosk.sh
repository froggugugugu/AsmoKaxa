#!/bin/bash
# 画面(キオスク)を起動する。ログイン時に自動で呼ばれる（install.sh が登録）
# サーバーが応答するまで待ってから開く。先に開くと「接続できません」の白い画面のまま止まるため
PORT="${ASMOKAXA_PORT:-8080}"
CHROME="$(command -v chromium-browser || command -v chromium)"

for _ in $(seq 180); do
  if (exec 3<>"/dev/tcp/127.0.0.1/$PORT") 2>/dev/null; then break; fi
  sleep 1
done

exec "$CHROME" --kiosk --noerrdialogs --disable-infobars --disable-session-crashed-bubble --disable-pinch \
  --overscroll-history-navigation=0 --check-for-update-interval=31536000 --password-store=basic \
  "http://localhost:$PORT/"
