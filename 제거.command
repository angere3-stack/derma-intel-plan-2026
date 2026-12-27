#!/bin/zsh
# 자동 실행과 접속 주소만 없앤다. 자료(data 폴더)는 남는다.
cd "${0:A:h}"
export TAILSCALE_BE_CLI=1
/Applications/Tailscale.app/Contents/MacOS/Tailscale serve --https=9500 off
launchctl bootout "gui/$UID/local.mellow.monitor" 2>/dev/null
rm -f "$HOME/Library/LaunchAgents/local.mellow.monitor.plist"
print "멜로우 비교를 껐습니다. 완전히 지우려면 이 폴더를 휴지통에 넣으세요."
