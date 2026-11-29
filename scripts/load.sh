#!/usr/bin/env bash
# 모니터링 시연용 트래픽 생성. 사용법: bash scripts/load.sh [URL] [초]
URL=${1:-http://localhost:30080}
END=$((SECONDS + ${2:-60}))
echo "$URL 로 요청을 보냅니다 (Ctrl+C로 중단)"
while [ $SECONDS -lt $END ]; do
  curl -s -o /dev/null "$URL/api/posts"
  curl -s -o /dev/null "$URL/api/info"
  curl -s -o /dev/null "$URL/api/posts/999999" # 일부러 404 발생
  sleep 0.2
done
echo "끝"
