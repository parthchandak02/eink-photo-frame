#!/bin/zsh
# Run the frame server at login and keep it alive (launchd user agent).
set -euo pipefail
ROOT="${0:A:h:h}"
PLIST=~/Library/LaunchAgents/local.eink-frame.plist
cat > "$PLIST" <<PL
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>local.eink-frame</string>
  <key>ProgramArguments</key><array>
    <string>$ROOT/.venv/bin/python</string><string>$ROOT/server/frame_server.py</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT/server</string>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>StandardOutPath</key><string>$HOME/Library/Logs/eink-frame.log</string>
  <key>StandardErrorPath</key><string>$HOME/Library/Logs/eink-frame.log</string>
</dict></plist>
PL
launchctl bootout gui/$(id -u)/local.eink-frame 2>/dev/null || true
launchctl bootstrap gui/$(id -u) "$PLIST"
echo "Frame server running: http://127.0.0.1:8377/"
