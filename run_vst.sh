#!/data/data/com.termux/files/usr/bin/bash
cd ~/XAU-BOT/bingx_zscore_bot
while true; do
  echo "$(date '+%F %T') | SUPERVISOR | starting bot.py" >> bot_vst.log
  python bot.py >> bot_vst.log 2>&1
  rc=$?
  echo "$(date '+%F %T') | SUPERVISOR | bot.py exited rc=${rc}, restarting in 5s" >> bot_vst.log
  sleep 5
done
