# P0-3 计数器校验

本容器 perf_event_paranoid=4。用原生 perf stat 逐项独立申请计数器，每项 3 次。

|事件|证据|
|---|---|
|cycles|3/3 权限拒绝，退出码 255|
|instructions|3/3 权限拒绝，退出码 255|
|L1-dcache-load-misses|3/3 权限拒绝，退出码 255|
|LLC-load-misses|3/3 权限拒绝，退出码 255|
|branch-misses|3/3 权限拒绝，退出码 255|

事件打开前即失败。硬件支持性、multiplex 比例、读数重复性、采集开销与 <3% 阈值均不可测。冻结 perf_counters_available=false，后续 M4 限 Tier-1 静态模式。原始输出见 analyses/P0/perf-raw.txt。
