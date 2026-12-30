#!/bin/bash
# Five servers start at once on an empty database, ROUNDS times. All of them have to answer.
good=0; all=$((5*${1:-5}))
for r in $(seq ${1:-5}); do
  psql -q -d postgres -c "set client_min_messages=error" -c "drop database if exists bd_check_start with (force)" -c "create database bd_check_start"; pids=""
  for n in 20 21 22 23 24; do BD_PORT=81$n PGDATABASE=bd_check_start /tmp/bd_check/shop > /tmp/bd_check/$n.log 2>&1 & pids="$pids $!"; done; sleep 2
  for n in 20 21 22 23 24; do [ "$(curl -s --noproxy 127.0.0.1 -o /dev/null -w "%{http_code}" http://127.0.0.1:81$n/v1/e/x)" = 404 ] && good=$((good+1)); done
  kill $pids 2>/dev/null; wait $pids 2>/dev/null
done
echo "servers that answered: $good of $all"; [ $good = $all ]
