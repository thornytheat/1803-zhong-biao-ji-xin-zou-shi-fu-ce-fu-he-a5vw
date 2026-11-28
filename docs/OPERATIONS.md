# 钟表装配质检员使用手册

1. 查看机芯走时检验单，核对交付笔数与隔离单据。
2. 检查留出误差、训练支持、分区漂移和单据修订记录。
3. 调整恒温台可用分钟或停用辖区，重算后核对“已用 + 剩余”。
4. 确定处置顺序后导出 CSV 或签发，签发会生成带前版摘要的版本号。

走时基准按姿态复测，先挂起可能撞摆和欠上弦的机芯。

用本地导出的 CSV 替换示例时，按字段契约填充且保留时点。通过 `BATCH_SOURCE` 和 `BATCH_CLOCK` 指定容器可读文件。

## 换版闸门

1. 在“换版闸门”面板点击“封存回测并裁决”，或调用 `POST /api/editions/seal`，系统按当前封存时点冻结对照面板。
2. 核对逐工位裁决：覆盖不足或候选 MAE 高于旧版的工位保留旧版；总体误差下降不会替个别变差工位放行。
3. 对可换版工位依次调用 `POST /api/editions/rollout`：`begin` 进入切换中，`complete` 后候选版才生效；中断用 `interrupt`，恢复用 `resume`，回退用 `rollback`，未完成期间预测始终走旧版。
4. 用 `GET /api/editions/seal/{seal_key}/verify` 重放指纹，确认迟到实测未改写封存。

命令行等价操作：

```sh
python -m beatfolio.cli edition gate --seal-key seal-latest --min-coverage 6
python -m beatfolio.cli edition verify --seal-key seal-latest
```
