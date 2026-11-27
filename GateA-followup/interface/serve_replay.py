"""Start/stop only a new P0 model server, record provenance, run bounded HTTP requests."""
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from replay import HERE, ROOT, model_requests, write

def port_open():
    try:
        with socket.create_connection(("127.0.0.1", 17604),timeout=1):
            return True
    except OSError:
        return False

def main():
    import urllib.request
    if port_open():
        raise RuntimeError("Port 17604 is in use. Leave the existing service alone.")
    if not os.sched_getaffinity(0).issubset(set(range(8,16))):
        raise RuntimeError("Run with taskset -c 8-15 or a subset.")
    record=dict(start_unix=time.time(), model_revision=(ROOT/"analyses/P0/model-revision.txt").read_text().strip(),
                command=["bash","observed/serve_p0.sh"], client_affinity=sorted(os.sched_getaffinity(0)))
    with (HERE/"replay_service.log").open("wb") as log:
        proc=subprocess.Popen(record["command"],cwd=ROOT,start_new_session=True,stdin=subprocess.DEVNULL,
                              stdout=log,stderr=subprocess.STDOUT)
        record["service_pid"]=proc.pid
        try:
            for _ in range(150):
                if proc.poll() is not None:
                    raise RuntimeError(f"Model server exited with {proc.returncode}.")
                try:
                    with urllib.request.urlopen("http://127.0.0.1:17604/v1/models",timeout=1) as resp:
                        record["models"]=resp.read().decode()
                    break
                except OSError:
                    time.sleep(2)
            else:
                raise TimeoutError("Model startup deadline.")
            record["ready_unix"]=time.time()
            model_requests(HERE)
            record["all_responses_received"]=True
        finally:
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGTERM)
                try:
                    proc.wait(timeout=35)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGKILL)
                    proc.wait(timeout=10)
            record.update(stopped_unix=time.time(),exit_code=proc.returncode,port_open_after=port_open())
            write(HERE/"replay_service.json",record)
            if record["port_open_after"]:
                raise RuntimeError("Port is still open after private process stopped.")
if __name__=="__main__":
    main()
