set -eu
cd /root/ComPilot-research/feasibility-v1.1
while ! test -f analyses/P0/model-revision.txt; do
  pgrep -f '^python -u observed/fetch_model.py$' >/dev/null || { echo 'model fetch exited before hash verification'; exit 1; }
  sleep 4
done
python observed/start_service.py
for attempt in $(seq 1 100); do
 if curl -fsS --max-time 2 http://127.0.0.1:17604/health >/dev/null 2>&1; then
   source observed/p0env.sh
   python -c 'import time;open("analyses/P0/pilot-start-unix","w").write(str(time.time()))'
   python -u observed/dispatch_p0.py >analyses/P0/dispatch.log 2>&1
   python -c 'import time;open("analyses/P0/pilot-end-unix","w").write(str(time.time()))'
   exit
 fi
 pid=$(cat analyses/P0/model-service.pid)
 if ! kill -0 "$pid" || [ "$(ps -o stat= -p "$pid" | cut -c1)" = Z ]; then echo 'model service failed'; tail -18 analyses/P0/model-service.log; exit 1; fi
 sleep 3
done
echo 'model service readiness timeout';exit 1
