from pathlib import Path
import csv,time,shutil,subprocess
root=Path('/root/ComPilot-research/feasibility-v1.1')
with (root/'analyses/P0/resource-samples.csv').open('w',newline='') as f:
 w=csv.writer(f);w.writerow(['unix','cg_memory_bytes','data_free_bytes','gpu_mib','gpu_busy_pct','run_files_bytes'])
 while not (root/'analyses/P0/stop-monitor').exists():
  gpu=subprocess.check_output(['nvidia-smi','--query-gpu=memory.used,utilization.gpu','--format=csv,noheader,nounits'],text=True).strip().split(', ')
  w.writerow([time.time(),Path('/sys/fs/cgroup/memory.current').read_text().strip(),shutil.disk_usage('/root/autodl-tmp').free,*gpu,sum(p.stat().st_size for p in (root/'runs').rglob('*') if p.is_file() and not p.is_symlink())]);f.flush();time.sleep(10)
