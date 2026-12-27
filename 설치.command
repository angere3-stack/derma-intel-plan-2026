#!/bin/zsh
# 멜로우 비교 설치. 맥미니에서 한 번 실행한다. 다시 실행하면 재시작만 하고 자료(data 폴더)는 그대로 둔다.
set -eu
cd "${0:A:h}"
NAME=local.mellow.monitor
PORT=8877
HTTPS=9500
PLIST="$HOME/Library/LaunchAgents/$NAME.plist"
TS=/Applications/Tailscale.app/Contents/MacOS/Tailscale
export TAILSCALE_BE_CLI=1
stop() { print -r -- "멈춤: $1"; exit 1 }

print "1/5 포트 확인"
if ! launchctl print "gui/$UID/$NAME" >/dev/null 2>&1; then
  if /usr/sbin/lsof -nP -iTCP:$PORT -sTCP:LISTEN >/dev/null 2>&1; then stop "다른 프로그램이 $PORT 포트를 쓰고 있습니다."; fi
fi
[[ -x "$TS" ]] || stop "테일스케일 앱이 없습니다."
used=$("$TS" serve status 2>/dev/null | /usr/bin/grep -A4 ":$HTTPS" || true)
if [[ -n "$used" && "$used" != *"127.0.0.1:$PORT"* ]]; then stop "테일스케일 $HTTPS 주소를 다른 서비스가 쓰고 있습니다."; fi

print "2/5 파이썬과 부품 설치"
UV=$(command -v uv || true)
[[ -z "$UV" && -x /opt/homebrew/bin/uv ]] && UV=/opt/homebrew/bin/uv
if [[ -n "$UV" ]]; then
  [[ -x .venv/bin/python ]] || "$UV" venv --quiet --python 3.13 .venv
  "$UV" pip install --quiet --python .venv/bin/python -r requirements.txt
else
  [[ -x .venv/bin/python ]] || python3 -m venv .venv
  .venv/bin/python -m pip install --quiet -r requirements.txt
fi

print "3/5 맥이 켜지면 저절로 실행되게 등록"
mkdir -p "$HOME/Library/LaunchAgents" data
cat > "$PLIST" <<END
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>$NAME</string>
  <key>ProgramArguments</key><array><string>$PWD/.venv/bin/python</string><string>-m</string><string>app.server</string></array>
  <key>WorkingDirectory</key><string>$PWD</string>
  <key>EnvironmentVariables</key><dict><key>MELLOW_PORT</key><string>$PORT</string><key>MELLOW_HTTPS</key><string>$HTTPS</string><key>PYTHONUTF8</key><string>1</string></dict>
  <key>RunAtLoad</key><true/>
  <key>KeepAlive</key><true/>
  <key>ThrottleInterval</key><integer>10</integer>
  <key>StandardOutPath</key><string>$PWD/data/server.log</string>
  <key>StandardErrorPath</key><string>$PWD/data/server.log</string>
</dict></plist>
END
/usr/bin/plutil -lint -s "$PLIST"
launchctl bootout "gui/$UID/$NAME" 2>/dev/null || true
for i in {1..20}; do launchctl print "gui/$UID/$NAME" >/dev/null 2>&1 || break; sleep 0.5; done
launchctl bootstrap "gui/$UID" "$PLIST"

print "4/5 서버 확인"
ok=0
for i in {1..60}; do if curl -fsS "http://127.0.0.1:$PORT/health" >/dev/null 2>&1; then ok=1; break; fi; sleep 1; done
[[ $ok == 1 ]] || stop "서버가 켜지지 않았습니다. data/server.log 를 확인해 주세요."

print "5/5 테일스케일 주소 열기 (등록한 기기만 접속, 인터넷 공개 아님)"
"$TS" serve --bg --https=$HTTPS "http://127.0.0.1:$PORT" >/dev/null
print "완료. 아이폰 사파리에서 열 주소:"
.venv/bin/python -c "from app import db; print(db.get('주소') or '테일스케일 연결을 확인하는 중입니다. 1분 뒤 다시 실행해 주세요.')"
