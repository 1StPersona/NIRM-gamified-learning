#!/usr/bin/env bash
# Smoke-тест тестовой среды: сервис отвечает, событие с сервисным токеном обрабатывается и
# попадает в PostgreSQL, событие без токена отклоняется, API без входа закрыт.
set -euo pipefail
URL=${1:-http://localhost:8080}
TOKEN=${EVENTS_TOKEN:-staging-smoke}
EV='{"user_id":"smoke","task_id":"q25","solved":true,"attempts":1}'

for i in $(seq 1 30); do
  if curl -fs "$URL/health" > /dev/null; then echo "health OK (попытка $i)"; break; fi
  [ "$i" = 30 ] && { echo "сервис не поднялся за 30 с"; exit 1; }
  sleep 1
done

code=$(curl -s -o /dev/null -w '%{http_code}' -X POST "$URL/events/submission" -H 'Content-Type: application/json' -d "$EV")
[ "$code" = 401 ] || { echo "событие без токена должно получать 401, получено $code"; exit 1; }
echo "без токена: 401 OK"
code=$(curl -s -o /dev/null -w '%{http_code}' "$URL/api/me?user=smoke")
[ "$code" = 401 ] || { echo "API без входа должен быть закрыт (401), получено $code"; exit 1; }
echo "API без входа: 401 OK"

resp=$(curl -fs -X POST "$URL/events/submission" -H 'Content-Type: application/json' -H "X-Service-Token: $TOKEN" -d "$EV")
echo "событие: $resp"
echo "$resp" | python3 -c 'import json,sys; r=json.load(sys.stdin); assert r["xp_gained"]>0, r'

board=$(curl -fs "$URL/leaderboard?n=1")
echo "лидерборд: $board"
echo "$board" | python3 -c 'import json,sys; b=json.load(sys.stdin); assert b and b[0]["user_id"]=="smoke", b'
echo "smoke-тест пройден"
