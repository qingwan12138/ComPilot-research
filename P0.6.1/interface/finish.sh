set -eu
source observed/p0env.sh
p=P0.6.1/interface
for i in $(seq 1 180); do
    if grep -q '^48 ' "$p/collect.log"; then break; fi
    sleep 2
done
grep -q '^48 ' "$p/collect.log"
taskset -c 5,7,9 "$P0_PY" -B "$p/judge_prime.py"
"$P0_PY" -B "$p/statistics61.py"
