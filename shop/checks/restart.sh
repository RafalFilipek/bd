#!/bin/bash
# restart.sh N...: stops the servers this script started before, makes their databases empty and starts them again.
# Server N listens on 8100+N and uses the database bd_check{N}. SHOP: another program to start.
mkdir -p /tmp/bd_check
for n in "$@"; do
  [ -f /tmp/bd_check/$n.pid ] && kill $(cat /tmp/bd_check/$n.pid) 2>/dev/null
  psql -q -d postgres -c "set client_min_messages=error" -c "drop database if exists bd_check$n with (force)" -c "create database bd_check$n" || exit 1
  BD_PORT=$((8100+n)) PGDATABASE=bd_check$n nohup ${SHOP:-/tmp/bd_check/shop} > /tmp/bd_check/$n.log 2>&1 &
  echo $! > /tmp/bd_check/$n.pid
done
for n in "$@"; do
  for i in $(seq 100); do curl -s --noproxy 127.0.0.1 -o /dev/null http://127.0.0.1:$((8100+n))/v1/e/x && continue 2; sleep .1; done
  echo "server $n does not answer"; cat /tmp/bd_check/$n.log; exit 1
done
