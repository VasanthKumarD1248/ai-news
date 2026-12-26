#!/bin/bash
# Turns on automatic updates on this Mac. Run it again after changing collect.py or site/index.html.
#   ./install.sh          copy the app to its own folder and update every hour
#   ./install.sh --off    stop the updates (the copy and its headlines stay)
# macOS doesn't let scheduled jobs read ~/Documents, so the running copy lives in ~/Library/Application Support/ai-news.
set -e
HERE="$(cd "$(dirname "$0")" && pwd)"; APP="$HOME/Library/Application Support/ai-news"
LABEL="local.ai-news"; PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
launchctl bootout "gui/$(id -u)/$LABEL" 2>/dev/null || true
[ "$1" = "--off" ] && { rm -f "$PLIST"; echo "Automatic updates are off."; exit 0; }
mkdir -p "$APP/site" "$APP/data"
cp "$HERE/collect.py" "$APP/"; cp "$HERE/site/index.html" "$APP/site/"
[ -f "$APP/data/items.json" ] || cp "$HERE/data/items.json" "$APP/data/" 2>/dev/null || true
cat > "$PLIST" <<P
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$LABEL</string>
<key>ProgramArguments</key><array><string>/usr/bin/python3</string><string>$APP/collect.py</string></array>
<key>StartInterval</key><integer>3600</integer><key>RunAtLoad</key><true/>
<key>StandardOutPath</key><string>$APP/last-run.log</string><key>StandardErrorPath</key><string>$APP/last-run.log</string>
</dict></plist>
P
plutil -lint -s "$PLIST"; : > "$APP/last-run.log"; sleep 1
launchctl bootstrap "gui/$(id -u)" "$PLIST"
echo "Updating every hour while this Mac is awake. The page: $APP/site/index.html"
