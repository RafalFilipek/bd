#!/bin/bash
# Runs the real server on a real Postgres and checks it from the outside. Needs psql, python3 and a Postgres that
# lets this user create databases (PGHOST, PGPORT, PGUSER, PGPASSWORD). It only touches databases called bd_check*.
#   run.sh        about four minutes: what CI runs
#   run.sh long   more random stories
cd "$(dirname "$0")" || exit 1
export PGHOST=${PGHOST:-127.0.0.1} PGPORT=${PGPORT:-5432} PGUSER=${PGUSER:-postgres}
many=1; [ "$1" = long ] && many=6
W=/tmp/bd_check; mkdir -p $W; rm -f $W/*.out
(cd ../.. && blood build bd_shop.main --release -o $W/shop && blood build plan_model.main --release -o $W/plan && blood build order_check.main --release -o $W/order) || exit 1
$W/plan > $W/model.jsonl || exit 1

step() { name=$1; shift; if "$@" > $W/$name.out 2>&1; then echo "ok    $name: $(tail -1 $W/$name.out)"; else echo "WRONG $name"; tail -c 3000 $W/$name.out; echo $name >> $W/wrong.out; fi; }
order() { python3 together.py "$@" && $W/order < $W/hist$N.jsonl; }
two() { BD_PORT=8106 PGDATABASE=bd_check$N $W/shop & other=$!; sleep 1; SERVERS=$N,6 order 40; r=$?; kill $other; return $r; }
lane() { export N=$1; ./restart.sh $N && shift && "$@"; ./stop.sh $N; }
one() { step issue13 python3 old_bugs.py; ./restart.sh $N; step features python3 features.py; ./restart.sh $N; step variants python3 variants.py; ./restart.sh $N; step meanwhile python3 meanwhile.py; ./restart.sh $N; step together two; step killed order 25 kill; ./restart.sh $N; step remade_lists python3 remake.py; step starts ./starts.sh 3; step under_way python3 under_way.py 600 8; }
stories() { step scripts$N python3 batch_stories.py $((N*1000)) $((N*1000+20*many)); ./restart.sh $N; step stories$N python3 stories.py $((N*1000)) $((N*1000+15*many)) 60; }
newer() { for s in $(seq $((N*1000)) $((N*1000+5*many-1))); do python3 remodel.py $s 30 $1 || return 1; done; }
model() { step model$N python3 conform.py $((N-1)) 4; ./restart.sh $N; stories; step new_model$N newer; [ $N = 1 ] && step counted_field newer gross; }
for k in 1 2 3 4; do lane $k model & done; lane 5 one & wait
[ -f $W/wrong.out ] && exit 1; echo "all checks passed"
