---
id: B_20270102_2311_ask-user-interrupt-idle-wait
title: ask_user 澄清卡挂起时未提交用户等待类型导致流不收敛
type: B
author: xiaozouwyx
author_email: 552408653@qq.com
modules: [agent-runtime, session-management]
files:
  - jiuwenswarm/runtime/events.py
  - tests/unit_tests/runtime/test_ask_user_interrupt_wait.py
designs: []
design_note: 沿用 plan_approval 的既有用户等待语义，把 ask_user 中断纳入同一等待类型，无独立 D。
---

# ask_user 澄清卡挂起时未提交用户等待类型导致流不收敛

## 现象与影响

GitHub #17500 / GitCode #9169：单 Agent 轮次下发 `chat.ask_user_question` 澄清卡（`source=ask_user_interrupt`）后，执行挂起在 `waiting_for_control`，但 `chat.processing_status{is_processing}` 始终为 `true`，不再下发 `is_processing:false` 终态帧，客户端以 `ps{false}` 为流边界等待直至超时（action_002 / action_010 两条接口用例因此挂死）。

对照同批 `confirm_interrupt` 计划审批卡：挂起点会发布 `is_processing:false` 终态帧，客户端正常收束。

## 关联设计与当前契约

- `B_20261216_1459_plan-approval-wait`：`waiting_for_control` 只有在仅剩用户输入类控制（`wait_kind=user_input`）时才不计忙；此前只把结构化计划审批识别为用户输入等待。
- `S_01 会话状态契约`：出卡挂起时仍在执行则保持忙碌，用户等待类挂起不应计入忙碌。

本次把 ask_user 澄清卡并入同一用户等待类型，不改状态机与回答/恢复路径。

## 根因与修复决策

`RuntimeEvent.waits_for_user_input` 只接受 `plan_approval_kind == "plan_approval"`。ask_user 中断的 `chat.ask_user_question` 事件带 `source=ask_user_interrupt` 与 `interrupt_id`、没有 `plan_approval_kind`，于是 coordinator `_record_stream_controls` 不把它记入 `user_input_ids` → `SessionExecutionHandle.control_wait_kind` 为 `None` → `execution_state._is_busy_execution` 维持忙碌 → dispatcher 挂起提交仍为 `is_processing=true`，且没有后续界面动作推进 revision。

修复：`waits_for_user_input` 在保留原计划审批分支的同时，接纳 `source == "ask_user_interrupt"` 且 `interrupt_id` 非空的 `chat.ask_user_question` 事件。`permission_interrupt` / `confirm_interrupt`（非计划审批）事件保持不计入用户等待，仍按原方式计忙。挂起语义、待答卡展示、回答恢复路径与 `execution_state=waiting_for_control` 元数据不变。

## 回归证据与适用范围

候选：本地分支，基线 `d1dcefd99`（develop）。

- 新增 `tests/unit_tests/runtime/test_ask_user_interrupt_wait.py`：
  - `waits_for_user_input` 判定：计划审批与带 `interrupt_id` 的 ask_user 为真；缺 `interrupt_id`、`permission_interrupt`、非计划审批 `confirm_interrupt` 为假；
  - coordinator 挂起：ask_user 澄清卡结束流后 `state=waiting_for_control` 且 `wait_kind=user_input`；`permission_interrupt` 仍为 `wait_kind=None`。
- 基线反向验证：回退 `events.py` 后新增测试 2 failed，恢复后 9 passed。
- 关联既有用例（`test_runtime_session_coordinator.py`、`test_execution_state_store.py`、`test_worker_question_recovery.py`）132 passed；`test_stream_interaction_answer.py`、`test_answer_source_validation.py`、`test_interaction_answer_delivery.py` 162 passed。
- 本地环境限制：`test_team_plan_approval_lifecycle.py` 因 venv 缺少 `openjiuwen.core.sys_operation.shell_discovery` 导入失败，基线同样失败，与本次改动无关。

未验证：真实 Web 客户端与网关侧的完整 `ps{false}` 收束链路（接口用例依赖部署环境）；以 coordinator 快照断言替代。

重验条件：`waits_for_user_input`、coordinator 控制等待识别或 execution_state 忙碌判定变化时。

## 防错模式与资料同步

问答类中断（ask_user）与计划审批同属“等待用户回答即可继续”的挂起，识别用户等待时应按中断来源而非单一字段判断，避免不同中断家族线上契约不对称。本次写入本故障记录；`B_20261216_1459_plan-approval-wait` 仍为计划审批部分的事实源，不重写。

## 遗留与后续

- `permission_interrupt`、非计划审批 `confirm_interrupt` 的等待展示是否也应空闲，需按维护者口径另行确认，本次不改。
- 未做实机 Web/网关端到端验证。
