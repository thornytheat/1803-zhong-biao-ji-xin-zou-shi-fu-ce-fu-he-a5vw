# 深度登记 · AI/ML

## 功能模块

| 模块 ID | 职责 | 算法与约束 | 核心实现 | 独立测试 |
| --- | --- | --- | --- | --- |
| M1 | movement_slip · 单据规范校验、同版冲突隔离和来源对账 | 机芯走时检验单 | `src/beatfolio/movement_slip/service.py` | `tests/test_movement_slip.py` |
| M2 | position_book · 按收件与标签成熟时点分别回放三套时间窗 | 机芯走时检验单 | `src/beatfolio/position_book/service.py` | `tests/test_position_book.py` |
| M3 | balance_signals · 按工艺派生指标、锁定训练窗口尺度和异常边界 | 机芯走时检验单 | `src/beatfolio/balance_signals/service.py` | `tests/test_balance_signals.py` |
| M4 | rate_huber · 训练主模型、逐单推断并留存可追溯参数 | 机芯走时检验单 | `src/beatfolio/rate_huber/service.py` | `tests/test_rate_huber.py` |
| M5 | bench_replay · 使用独立校准与留出窗，报告区间覆盖和历史基线 | 机芯走时检验单 | `src/beatfolio/bench_replay/service.py` | `tests/test_bench_replay.py` |
| M6 | jewel_variation · 按历史分桶和工位构成报告分布变化 | 机芯走时检验单 | `src/beatfolio/jewel_variation/service.py` | `tests/test_jewel_variation.py` |
| M7 | chronometer_queue · 按多条状态约束和可用容量形成处置单 | 机芯走时检验单 | `src/beatfolio/chronometer_queue/service.py` | `tests/test_chronometer_queue.py` |
| M8 | atelier_signoff · 原子签发、并发拦截和 CSV 守恒导出 | 机芯走时检验单 | `src/beatfolio/atelier_signoff/service.py` | `tests/test_atelier_signoff.py` |
| M9 | edition_gate · 候选版对照回测封存、逐工位换版裁决和换版状态机 | 机芯走时检验单 | `src/beatfolio/edition_gate/service.py` | `tests/test_edition_gate.py`、`tests/test_edition_store.py` |

## 陷阱登记

| TRAP | 输入情况 | 设计 | 实现 | 测试锚点 |
| --- | --- | --- | --- | --- |
| TRAP-14 | 同修订版本冲突 | 显式边界验证与可定位回执 | `src/beatfolio/movement_slip/service.py` | `tests/test_movement_slip.py::test_revision_collision_quarantines_both` |
| TRAP-19 | 异常证据优先于容量条件 | 显式边界验证与可定位回执 | `src/beatfolio/chronometer_queue/service.py` | `tests/test_chronometer_queue.py::test_rule_order_is_explicit_when_failures_overlap` |
| TRAP-23 | 迟到记录只有收件后才可见 | 显式边界验证与可定位回执 | `src/beatfolio/position_book/service.py` | `tests/test_position_book.py::test_event_and_receipt_must_both_be_visible` |
| TRAP-24 | 分配总量与剩余容量守恒 | 显式边界验证与可定位回执 | `src/beatfolio/chronometer_queue/service.py` | `tests/test_chronometer_queue.py::test_default_reservation_reconciles` |
| TRAP-32 | 恒定观测列稳健缩放 | 显式边界验证与可定位回执 | `src/beatfolio/balance_signals/service.py` | `tests/test_balance_signals.py::test_zero_spread_is_well_defined` |
| TRAP-42 | 未来修订隔离 | 显式边界验证与可定位回执 | `src/beatfolio/position_book/service.py` | `tests/test_position_book.py::test_future_correction_cannot_reach_training` |
| TRAP-43 | 空正例平均精确率 | 显式边界验证与可定位回执 | `src/beatfolio/bench_replay/service.py` | `tests/test_bench_replay.py::test_class_prior_never_explodes` |
| TRAP-44 | 分布外警戒转人工 | 显式边界验证与可定位回执 | `src/beatfolio/balance_signals/service.py` | `tests/test_balance_signals.py::test_ood_can_veto_a_high_point_forecast` |
| TRAP-53 | 逐笔与批量推断一致 | 显式边界验证与可定位回执 | `src/beatfolio/rate_huber/service.py` | `tests/test_rate_huber.py::test_batch_and_singleton_agree` |
| TRAP-54 | 上游变化更新预览指纹 | 显式边界验证与可定位回执 | `src/beatfolio/atelier_signoff/service.py` | `tests/test_atelier_signoff.py::test_changed_input_rejects_old_preview` |
| TRAP-61 | 训练机芯混入对照回测 | 显式边界验证与可定位回执 | `src/beatfolio/edition_gate/service.py` | `tests/test_edition_gate.py::test_sealed_panel_excludes_every_movement_either_edition_trained` |
| TRAP-62 | 迟到实测改写已封存回测 | 显式边界验证与可定位回执 | `src/beatfolio/edition_gate/service.py` | `tests/test_edition_gate.py::test_late_measurement_does_not_change_sealed_backtest` |
| TRAP-63 | 总体误差下降掩盖个别工位变差 | 显式边界验证与可定位回执 | `src/beatfolio/edition_gate/service.py` | `tests/test_edition_gate.py::test_overall_improvement_never_overrides_worse_station` |
| TRAP-64 | 切换中断后预测误用未生效版本 | 显式边界验证与可定位回执 | `src/beatfolio/edition_gate/store.py` | `tests/test_edition_gate.py::test_interrupted_switch_keeps_incumbent_until_complete` |

## 对账与不变量规则

- 恒温台可用分钟 = 已预留量 + 剩余量。
- 预览绑定输入数据、建模结果和容量参数。签发凭当前版本比较并返回可回放快照。
- 原始交付数量等于接收笔数和隔离笔数之和。
- 对照回测面板与两个版本的训练机芯集合互不相交；封存指纹重放一致，迟到数据不进入封存。
- 工位换版须同时满足最低实测覆盖与候选不劣于旧版；只有 `active` 状态的工位走候选版预测。
