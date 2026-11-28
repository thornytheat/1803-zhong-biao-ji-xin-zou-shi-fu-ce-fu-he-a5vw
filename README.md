# 钟表机芯走时复测覆核

走时基准按姿态复测，先挂起可能撞摆和欠上弦的机芯。 工作台面向钟表装配质检员，处理机芯走时检验单和安排恒温复测。

```sh
docker compose up --build -d
docker compose exec -T app pytest -q
```

工作台 `http://localhost:18202`。按分区筛选，点选记录可展开四项实测、修订链和模型的局部响应。重算容量后导出对账 CSV，签发回执留存在本地数据卷。接口说明位于 `/docs`。

```sh
docker compose exec -T app python -m beatfolio.cli evidence
docker compose exec -T app python -m beatfolio.cli compare --capacity 0
docker compose exec -T app python -m beatfolio.cli edition gate --seal-key seal-latest
docker compose down
```

换版闸门封存对照回测：任一版本训练过的机芯不参加对照，迟到实测不改封存；按工位结合实测覆盖与 MAE 裁决能否换版，切换中断时保留旧版，预测只用完整生效的版本。

[使用手册](docs/OPERATIONS.md) · [字段和算法](docs/SPEC.md) · [模块和陷阱](docs/DEPTH.md)
