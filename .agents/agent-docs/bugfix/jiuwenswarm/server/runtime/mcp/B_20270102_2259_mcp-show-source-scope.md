---
id: B_20270102_2259_mcp-show-source-scope
title: 企业版 mcp.show 指定 source_id 时落到其它来源的已安装包
type: B
author: xiaozouwyx
author_email: 552408653@qq.com
modules: [mcp-management]
files:
  - jiuwenswarm/server/runtime/mcp/marketplace.py
  - tests/unit_tests/agentserver/mcp/test_mcp_show_source_scope.py
designs: []
design_note: 沿用 mcp.show 按来源展示连接器详情的既有语义，仅收敛显式 source_id 的本地记录查找，无独立 D。
---

# 企业版 mcp.show 指定 source_id 时落到其它来源的已安装包

## 现象与影响

GitHub #16909 / GitCode #8932：企业版 alpha、beta 两个来源都有名为 `corp-mcp` 的连接器，本地只安装了 alpha 的 2.0.0。调用 `mcp.show {"id": "corp-mcp", "source_id": "beta"}` 返回的却是 alpha-asset、2.0.0、已安装；用 beta-asset 查询同一来源结果正确。指定未注册来源（如 `source_id="missing"`）同样误报成功，返回本地已安装卡片，而不是 `MCP_BAD_REQUEST`。

影响：按包名查看指定来源的详情会展示另一个来源的安装信息与版本，错误引导安装/升级；未注册来源也不报错。

## 关联设计与当前契约

无独立设计文档。`mcp.show` 在个人版按包名返回本地或 Hub 资产；企业版携带 `source_id` 时必须查询该来源的目录/详情，未注册来源返回 `MCP_BAD_REQUEST`，已有实现见 `show_mcp_from_enterprise` 的 `connector source is not registered` 分支。本次让本地记录查找服从同一来源约束。

## 根因与修复决策

`show_mcp_with_hub` 在计算本地卡片前不区分是否显式指定企业版来源：

- `local = registry.get_mcp(target)` 只按名称命中任意来源的已安装包；
- 记录查找 `_state().get(target, source_id=source_id) or _state().get_by_package_id(target)` 在按来源未命中时回退到跨来源的包名查找。

修复：企业版且显式携带 `source_id` 时，本地记录仅接受来源归一化后与该 `source_id` 一致的安装记录（新增 `_show_install_record`）；本地卡片无匹配记录时不再返回已安装卡，而是继续走该来源的目录详情（`show_mcp_from_enterprise`），未注册来源由其 `connector source is not registered` 抛 `ValueError`，经 `marketplace_ops.execute_show` 映射为 `MCP_BAD_REQUEST`。个人版及企业版未带 `source_id` 的行为不变。

未改 `_state().get()` 的默认来源回退语义，其他调用方不受影响。

## 回归证据与适用范围

候选：本地分支，基线 `d1dcefd99`（develop）。

- 新增 `tests/unit_tests/agentserver/mcp/test_mcp_show_source_scope.py`：
  - 未注册来源返回 `MCP_BAD_REQUEST`，不再返回默认来源的已安装卡；
  - 企业版未带 `source_id` 仍返回已安装卡；
  - 同名包跨来源查询：`source_id=beta` 返回 beta 详情（未安装），`source_id=alpha` 返回 alpha 已安装卡。
- 基线反向验证：回退 `marketplace.py` 后新增测试 2 failed，恢复后 3 passed。
- 关联既有用例（`test_enterprise_preset_name_conflict.py`、`test_mcp_hub_marketplace.py`、`test_command_mcp_handler.py`、`test_register_custom_mcp.py`）112 passed。

未验证：真实多来源企业部署实机；以单元测试中的 Provider/状态桩覆盖。

重验条件：`show_mcp_with_hub` 的企业来源分支、`_state()` 记录查找或 `execute_show` 的错误映射变化时。

## 防错模式与资料同步

企业版显式 `source_id` 的详情查询，本地安装记录查找必须限制在同一来源，按包名回退不得跨来源。本次只写入本故障记录；无独立 MCP spec 需要同步。

## 遗留与后续

- 企业版显式 `source_id` 且来源已注册时，若该来源恰好与本地已安装包同名但无安装记录，`registry.get_mcp` 仍按名称返回本地配置（已在返回前被来源校验拦截，不会展示为已安装）。
- 未做真实企业多来源部署的端到端验证。
