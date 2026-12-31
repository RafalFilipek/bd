#!/bin/bash
# stop.sh N...: stops the servers restart.sh started.
for n in "$@"; do [ -f /tmp/bd_check/$n.pid ] && kill $(cat /tmp/bd_check/$n.pid) 2>/dev/null; rm -f /tmp/bd_check/$n.pid; done; true
