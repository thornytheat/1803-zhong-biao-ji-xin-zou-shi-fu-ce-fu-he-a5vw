# 机芯走时检验单字段与算法

| 真实字段 | 列名 | 训练诸元范围 |
| --- | --- | --- |
| 摆幅偏差 | `amplitude` | 2–24 |
| 偏摆刻度 | `beat_error` | 1–10 |
| 剩余发条小时 | `reserve_hours` | 8–52 |
| 姿态夹角 | `tilt` | 0–40 |

时点由 `decision-window.json` 固定。`happened` 为事件发生，`received` 为版本入账，`resolved` 为结果成熟。三者含时区。右截尾通过 `censored` 声明。

预测产量是走时复测差（秒/日）。huber 对训练窗八列派生量拟合，在校准窗估计修正与区间，并在留出窗复核。

处置量用独立容量单位，允许辖区不可用。单据按已排入、人工复核、辖区不可用、持续观测和等待容量分类。

## 换版闸门（edition_gate）

近期实测训练候选版（校准窗机芯），旧版仍由完整训练窗拟合。对照回测按封存时点 `cutoff` 取双方都未训练、标签已成熟且未截尾的机芯；事件或收件晚于 `cutoff` 的实测不可见，记 `LATE_DELIVERY`。任一版本训练过的机芯整体剔除，记 `TRAINED_BY_EDITION`，不进入误差比较。

逐工位用同一面板计算两版 MAE，`delta = 候选 MAE − 旧版 MAE`。裁决同时要求：实测覆盖不少于最低条数（默认 6），且 `delta ≤ tolerance`（默认 0）。覆盖不足记 `INSUFFICIENT_COVERAGE`，候选更差记 `CANDIDATE_WORSE`，无共享面板记 `NO_SHARED_PANEL`。总体 MAE 下降不豁免任何变差工位，换版决定始终按工位独立给出。

封存回测带规范 JSON 指纹并落库；重放按原 `cutoff` 重新封存核对，迟到或后补的实测不改变已封存面板与指纹。换版状态机为 `retained → switching → active`，支持 `interrupt / resume / rollback`；只有 `active` 状态预测走候选版，切换中、中断或回退后一律保留旧版。
