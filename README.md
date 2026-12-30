# 跨境售后智能助手

**Agentic RAG 政策问答系统 · Python / FastAPI / OpenSearch / Qwen2.5**

面向跨境电商多站点、多版本售后政策咨询，系统将知识检索、Agent动作决策、日期计算和引用回答串联起来。用户可以查看政策原文、工具结果及历史会话；管理员可以查询真实回归报告和失败案例。

知识库包含 **5个站点、40篇版本化模拟政策**。最终方案使用本地Qwen2.5 14B和受约束的单Agent工具循环，适用于需要人工核对的政策辅助问答。

[系统流程](#系统流程) · [运行与演示](#运行与演示) · [评测结果](#评测结果) · [代码阅读](#代码阅读) · [三分钟介绍](docs/INTERVIEW_3MIN.md)

## 系统流程

![跨境售后助手流程图：版本化政策入库进入OpenSearch，FastAPI将问题交给受约束Agent，真实检索与日期结果反馈至决策，最终绑定原文证据、校验时间窗口并流式输出和保存。](docs/figures/workflow.png)

**图1｜售后政策问答的完整链路。** a，政策语料、元数据和混合索引；b，基于真实Observation的动作循环；c，来源绑定、时间窗口比较、答案生成与后端交付。虚线表示索引供给，实线表示执行与数据传递。时间窗口满足不等于满足全部售后条件。

下载：[高清PNG](docs/figures/workflow.png) · [矢量PDF](docs/figures/workflow.pdf) · [可编辑SVG](docs/figures/workflow.svg) · [绘图源码与说明](docs/figures/README.md)

### 一次问题如何得到回答

1. **接收问题。** FastAPI校验访问权限，加载用户问题及会话上下文。
2. **选择动作。** Agent根据当前信息选择检索、日期计算、追问、回答或无法确认，Pydantic Schema约束动作与参数。
3. **执行工具。** 检索沿用文档权限和显式过滤，结合站点、主题和政策版本排序；日期工具校验日期来源并计算自然日差。
4. **根据反馈再决策。** 工具返回真实Observation，Agent判断是否需要换查询、补搜或追问。
5. **核对证据与时间。** 模型选择来源和片段编号，程序还原原文、保留段落条件，并在可匹配时比较政策期限与日期差。
6. **生成并保存。** 本地14B模型生成回答，SSE返回答案与引用，后端保存会话并支持刷新恢复。

## 核心实现

| 模块 | 实现要点 |
| --- | --- |
| 版本化知识库 | 保留文档ID、站点、版本、生效信息及资料哈希 |
| 检索策略 | OpenSearch混合检索，结合地区、主题及付款日期进行业务元数据排序 |
| Agent决策 | 动作选择与答案生成分离，根据工具Observation动态调整下一步 |
| Harness约束 | 每轮最多4次工具尝试，包含重复调用拦截、日期来源校验和上下文预算 |
| 证据与时效 | 使用原文片段索引和引用映射，结合实际来源期限执行时间窗口比较 |
| 后端交付 | FastAPI、鉴权、PostgreSQL会话、SSE、管理员测评接口及历史工具恢复 |

两个关键修复是：将订单业务日期与文档更新时间分开，避免错误的自动过滤排除政策；将来源期限与日期工具结果交给程序比较，减少“工具算对、模型比较错”的问题。完整失败记录及方案取舍见[优化报告](aftercare/AGENTIC_OPTIMIZATION.md)。

## 后端接口与数据职责

以下路径经过前端代理，需具备对应用户或管理员权限。

| 接口 | 职责 |
| --- | --- |
| `POST /api/chat/create-chat-session` | 创建会话 |
| `POST /api/chat/send-chat-message` | 执行问答；默认支持SSE流式响应 |
| `GET /api/chat/get-chat-session/{session_id}` | 加载历史消息与工具记录 |
| `GET /api/admin/aftercare/evaluation` | 查询已生成的测评报告及失败案例 |

PostgreSQL沿用通用会话等状态的持久化链路；测评接口读取版本化报告文件，并使用Pydantic校验响应结构。该接口负责查询，不在HTTP请求中执行整套评测。

## 运行与演示

### 已配置的本机环境

在仓库根目录执行：

```bash
bash aftercare/scripts/start.sh
```

打开 `http://127.0.0.1:13820/app`。默认聊天和产品Agent均使用最终Agentic方案。

### 首次部署

需要准备Docker及Compose环境、本地模型服务、模型权重、数据库、索引和知识库导入。启动脚本依赖已配置的用户服务与镜像，不能在全新机器上只运行上述一条命令。

- [最终Agentic配置、构建与复跑](aftercare/AGENTIC.md)
- [基础环境及部署记录](aftercare/ORIGINAL_RAG.md)
- [最终运行快照](aftercare/config/agentic-runtime-final.json)

仓库不含密钥、模型权重、Docker数据卷或已配置数据库。GPU、地址和服务参数需按实际环境设置；当前未验收新机器一键迁移。

### 建议演示问题

> 日本站自营台灯于2026年10月12日付款、11月1日签收，12月1日申请无理由退货，未使用且配件齐全。应适用哪个版本的政策，是否满足退货时限？

依次核对日期工具的30天结果、`JP-RET-V2`原文和适用条件，再刷新页面确认工具与引用恢复。来源及测评截图见[浏览器验收](aftercare/artifacts/screenshots/agentic-product60-20261130-v2/)。

## 评测结果

以下为相同60题模拟政策回归，50题可回答、10题信息不足或无法确认。逐题预测、评分、配置及工具轨迹保留在仓库。

| 指标 | 原版RAG | 优化前Agentic | 最终Agentic |
| --- | ---: | ---: | ---: |
| 自动正确性均分，0—2 | 1.40 | 1.383 | **1.55** |
| 自动满分比例 | 56.67% | 56.67% | 56.67% |
| Recall@5，分母50题 | 76.33% | 80.00% | **100.00%** |
| 自动引用支持率 | 88.71% | 85.71% | 76.47% |
| 信息不足行为正确率 | 60.00% | 90.00% | 80.00% |
| 串行端到端P95 | 6.903秒 | 10.699秒 | 10.755秒 |
| 请求失败 | 0/60 | 0/60 | 0/60 |

相比优化前Agentic，工具错误由29次降为0次。逻辑与交付验证还包括25项逻辑测试、35项镜像适配检查，以及产品和默认聊天入口的浏览器验证。

**结果口径：** 这是已见题回归，规划、生成与评分使用同一14B权重，未全量人工复核。原版使用7B，不能将整体差异只归因于Agent架构。Recall100%不等于回答准确率100%；最终满分比例未提高，引用支持率下降。最终配置也不是自动均分最高的候选，选择依据与全部实验保留在[优化报告](aftercare/AGENTIC_OPTIMIZATION.md)。

### 复跑60题

在模型和应用配置完成后，使用全新运行名：

```bash
python3 aftercare/scripts/evaluate_agentic.py predict \
  --agent-id 6 --dataset test.jsonl --split test --run agentic-my-regression

AFTERCARE_JUDGE_URL=http://127.0.0.1:11446/api/chat \
  python3 aftercare/scripts/evaluate.py judge --run agentic-my-regression

python3 aftercare/scripts/evaluate.py summarize --run agentic-my-regression
```

Agent ID和裁判服务地址应与当前部署一致；上述数字对应已保存的本机配置。最终记录见[60题产物](aftercare/artifacts/evaluation/agentic-final-direct60-20261130/)。

## 代码阅读

| 位置 | 内容 |
| --- | --- |
| `aftercare/data/knowledge/` | 版本化模拟政策 |
| `backend/onyx/chat/aftercare_decision.py` | 动作、Observation上下文和证据决策 |
| `backend/onyx/chat/llm_loop.py` | 原生工具执行循环与流式生成 |
| `backend/onyx/chat/aftercare_answer.py` | 政策期限与日期差的程序比较 |
| `backend/onyx/tools/tool_implementations/search/aftercare_agentic*.py` | 搜索包装、日期工具和共享预算 |
| `backend/onyx/server/features/aftercare/` | 测评API和数据模型 |
| `aftercare/scripts/`、`aftercare/tests/` | 部署、测评及逻辑检查 |
| `docs/` | 完整说明、三分钟介绍及流程图 |

## 实现范围与来源

当前没有真实订单查询、退款执行、MCP或多Agent协作；答案仍需要核对。通用鉴权、数据库会话、原生检索及流式基础设施属于复用能力，业务Agent、检索修复、日期与证据约束、测评接口和恢复适配是本项目工作。

基础设施来源与贡献见[UPSTREAM](aftercare/UPSTREAM.md)，原始介绍见[README.upstream.md](README.upstream.md)。保留原有[LICENSE](LICENSE)及各目录许可，附加许可目录不能一概视为MIT。源码快照和文件哈希见[EXPORT_MANIFEST.json](EXPORT_MANIFEST.json)。


## V5 真实数据试点

[运行手册与评测范围](platform/realdata/README.md) · [公开版实测报告](platform/realdata/PILOT-RESULTS.md)
