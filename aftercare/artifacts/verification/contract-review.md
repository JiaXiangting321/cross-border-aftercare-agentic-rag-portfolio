# Agent 源码审查记录（不是人工审查）

检查对象：固定 v5.1.3 上的实际 diff。下列结论来自代码检查，不能替代未运行的负载或权限测试。

## Core chat loop 的 11 条约束

| 条目 | 判断 | 依据 |
|---|---|---|
| 1 消息持久化由 process_message 负责 | 保留 | 新分支只构造 LlmStepResult，不保存数据库 |
| 2 冻结且脱离 ORM 的 ChatTurnSetup | 不触及 | 未改 setup、序列化或线程参数 |
| 3 复制 contextvars | 不触及 | 未引入线程，使用原工具执行器 |
| 4 状态容器与 emitter 只累积状态 | 保留 | 以 persona、周期和可用工具判断，不读取累积输出驱动逻辑 |
| 5 一次保存尝试 | 保留 | 未增加保存路径，异常沿原错误处理链路 |
| 6 首 token 前保留 assistant 行 | 不触及 | 未改消息预留 |
| 7 每个包有 Placement | 保留 | 首轮 ToolCallKickoff 使用 Placement(0,0)，emitter 仍负责 model_index |
| 8 drain_done 使 emitter 无效 | 不触及 | 未绕过 emitter |
| 9 reminder 保持最后 | 不触及 | 未改历史组装与 reminder |
| 10 多模型必须流式且限制数量 | 不触及 | 未改入口校验；多模型专门回归未运行 |
| 11 incognito 模式决定保存内容 | 不触及 | 未新增保存字段；incognito 专门回归未运行 |

## Document index 的 10 条约束

| 条目 | 判断 | 依据 |
|---|---|---|
| 1 写入对应 generation | 保留 | 调用原生 reindex，不自行写向量 |
| 2 ACL 统一过滤 | 保留 | 调用 SearchTool/admin search，不构造绕过 ACL 的查询 |
| 3 混合权重和为 1 | 不触及 | 未改权重 |
| 4 权重与子查询顺序 | 不触及 | 未改查询实现 |
| 5 schema 变化要迁移 | 不触及 | 没有新增索引字段，仅创建新模型独立索引 |
| 6 chunk 字段与 schema 一致 | 不触及 | 复用原生文档导入 |
| 7 文档 chunks 不拆分 index 调用 | 保留 | 复用原生索引流程 |
| 8 reclaim 单向状态机 | 不触及 | 无直接修改 reclaim 状态 |
| 9 PRESENT 原子切换 | 保留 | 通过 set-new-search-settings API 和后台迁移 |
| 10 清理 FUTURE 缺失状态 | 保留 | 无更改交换事务或重放逻辑 |

## Chat frontend 的 17 条约束

| 条目 | 判断 |
|---|---|
| 1 优先 Opal | 保留：新增组件用 Opal，原头像与容器沿用 refresh 组件 |
| 2 不使用原生 button | 保留 |
| 3 不使用原生 input/textarea/select | 保留 |
| 4 文本使用 Text | 保留，图表表格与 details/summary 内也使用 Text |
| 5 图标使用 Opal | 保留 |
| 6 不使用 dark: | 保留 |
| 7 不使用内建 Tailwind 颜色 | 保留 |
| 8 条件 className 使用 cn | 不触及，新增 className 均为静态 |
| 9 绝对导入 | 保留 |
| 10 function 声明 | 保留 |
| 11 文案国际化 | 保留，更新全部九种语言 |
| 12 SWR 与加载状态 | 保留 |
| 13 包类型有 renderer | 不触及，没有新增包类型 |
| 14 TS/Python PacketType 一致 | 不触及 |
| 15 未解析引用不渲染 | 不触及，继续原引用组件 |
| 16 stop/citation_info 不作为时间线块 | 不触及 |
| 17 消息树决定分支 | 不触及 |

真实集成验收另见索引检查、浏览器记录、问答与重启产物。这里没有声称完成多租户、跨用户 ACL、全部上游 Agent 或企业功能回归。

## 第二轮检索优化审查

Internal search约束1、2：ACL与文档集检查仍在候选产生之前，未增加绕过分支。
约束3：重排发生于rich_response和llm_facing_response生成之前，未把UI结构反馈给模型。
约束4：引用编号及每调用100号范围不变。
约束5：DISABLE_VECTOR_DB可用性判断不变。
约束6：search_start_date下界不变。
约束7：只将persona_id标量映射为profile，未传ORM对象到检索线程。
约束8：未更改Slack权限与token路径。

Tools framework约束1、2：没有新增工具或修改is_available。
约束3、4：响应双通道与引用分配不变。
约束5、6、7：emit_start、SectionEnd和异常转换继续使用原工具执行器。
约束8、9：MemoryTool注入、allowed_tool_ids与启用检查不变。

纯函数测试检查候选集合不变；真实开发探针验证三种profile进入原生聊天管线。
没有执行完整跨用户ACL矩阵、Slack或多租户回归，不能据本记录声称这些功能已全面验收。
