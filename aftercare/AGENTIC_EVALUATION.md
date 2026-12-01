# Agentic候选验收与发布决定

> 本文件保留初次Agentic候选的历史成绩和当时发布决定。后续按用户要求优化并进行原60题回归，当前状态见[优化记录](AGENTIC_OPTIMIZATION.md)。本页旧分数不代表最终配置。

日期：2026-11-30。交付目标是可演示、可追溯的受约束Agent实验。代码闭环与评测已完成，质量结果不支持替换原默认Agent。

## 冻结配置

候选Agent6，镜像`aftercare-backend:v5.1.3-agentic10`。单卡GPU4运行本地Qwen2.5 14B，规划与生成共用权重；模型上下文16384。检索复用原OpenSearch、ACL与policy业务重排，保留前五个已授权片段，不再二次LLM删选。镜像ID、源码及Prompt哈希在`config/agentic-runtime.json`。

模型输出search/date/clarify/answer/abstain，程序校验Schema后交给原生执行器。每轮最多4次工具尝试，搜索最多3次，重复执行受限。一次日期计算成功后不再提供date动作；若仍无政策证据，必须先检索才能作政策结论。终态追问直接显示并保存选定文本；最终回答单独以观察数据生成，避免输出工具调用标记。

## 数据与评分

开发诊断为原20题`dev.jsonl`，不再具有未见资格。新增20题`agentic_holdout_v1.jsonl`包括12题可回答、6题缺信息、2题应说明无法确认；其中4题为日期边界。另有2题可回答的干扰/安全问题，计入上述12题。

新增题基于相同40篇模拟政策，是作者编写的新表述和日期，不是新企业分布，也不是独立人工标注基准。数据在预测前冻结，见`config/agentic-holdout-freeze.json`。本轮预测开始后没有依据留出结果调参。题目与gold仅供评测，未导入知识库，运行逻辑不读题目ID或标准答案。

predict经过相同前端代理与原生聊天接口，串行执行；不使用forced_tool_id。judge沿用原固定评分Prompt和Qwen2.5 14B，评分端点显式写入产物。规划、生成、裁判共享权重，有自评偏差，不能称为独立裁判或人工准确率。

## 实际成绩

| 指标 | 开发诊断20题 | 新增同政策留出20题 |
| --- | --- | --- |
| 自动正确性均分0–2 | 0.90 | 1.10 |
| 自动2分比例 | 25% | 35% |
| Recall@5 | 94.12%（17题） | 83.33%（12题） |
| 自动完整性 | 68.33% | 75.00% |
| 引用存在率 | 100% | 100% |
| 自动引用支持率 | 68.42%（19条） | 50.00%（16条） |
| 信息不足/无法确认行为正确率 | 66.67%（3题） | 75.00%（8题） |
| 请求失败率 | 0/20 | 0/20 |
| 裁判请求/格式失败 | 0 | 0 |
| P50秒 | 6.327 | 5.052 |
| P95秒 | 8.390 | 10.707 |

耗时从前端代理聊天请求发出到完整响应接收，包含规划、工具、补搜与生成，不含登录与judge；并发1，P95为最近秩。主机资源共享，不能推断生产并发能力。原7B方案与新版同时改变了多项配置，不能将差异归因于Agent架构，不能拼接原版成绩写新版提升。

## 工具与执行检查

| 检查 | 结果 | 证据 |
| --- | --- | --- |
| 纯逻辑及原检索回归 | 19项通过 | `artifacts/verification/agentic-unit-tests.txt` |
| 完整镜像工具/状态适配 | 14项通过 | `artifacts/verification/agentic-runtime-checks-delivery.json` |
| 6类真实行为探针 | 检查项通过；不等于语义全对 | `artifacts/verification/agentic-probe-final/summary.json` |
| 留出日期边界 | 4/4参数日期对及日期差正确 | `artifacts/verification/agentic-boundary-audit.json` |
| 超过4次工具尝试 | 两组共40题中0例 | `artifacts/evaluation/agentic-final-comparison.json` |
| 假工具调用文本 | 两组共40题中0例 | 同上 |
| 原生工具记录 | 搜索37次、日期6次；含7次被拒绝或失败的工具调用 | 同上 |

调用错误与请求失败分开。重复查询被Harness拒绝后会返回工具错误，整次HTTP问答仍可成功。这些错误不能被统计成成功补搜。多次搜索题也不等于多跳推理成功。

6类探针对应保留前五证据的agentic9镜像；随后agentic10只增加日期函数的会话回放适配和等价代码整理，没有根据新留出修改问答逻辑。正式40题测评使用agentic10。最终浏览器验收通过，记录与截图在`artifacts/verification/browser-agentic-final-20261130-v2.json`及`artifacts/screenshots/agentic-final-20261130-v2/`：实际会话persona_id=6，日期工具与搜索可见，引用侧栏可打开，刷新后日期结果与对话仍在。演示日期差为30天，回答正确使用付款日选择新版并判断窗口内。原首次自动提交脚本误进入默认Assistant，失败记录保留；脚本改为等Agent页面加载后手动输入并核验已保存的persona_id。浏览器退出时Playwright出现后台Target closed日志，脚本断言与页面错误检查均通过，未把它算作页面异常。

最终接口健康检查为40篇可检索资料、15组评测报告，未登录评测接口403；见`artifacts/verification/agentic-final-health-20261130.json`。

## 失败与判断

- 开发题`dev_003`已有“签收60天”，模型仍追问绝对日期，未给保修处理建议。
- 开发题`dev_019`为进水排除条件，模型没有使用排除性政策，反而追问日期。
- 留出`agentic_holdout_004`的处理主线接近正确，但引用AU-RET-V2，未正确引用支持缺货处理的AU-EXCHANGE。
- 留出`agentic_holdout_017/018`对未覆盖站点与实时订单查询没有明确说明能力边界，而是继续索取信息。
- 留出`agentic_holdout_019/020`未及时给安全处置或验证码拒绝，错误追问购买信息。

前两类说明动作决策仍过度追问；引用存在不代表引用支持；安全场景还不能依赖该模型自主路由。上述诊断是自动评分与Agent核查，不是全量真人审核。开发失败原文在`artifacts/verification/agentic-dev-failures.json`，留出全部原文在对应预测与评分文件。

发布结论：新增可运行的Agentic实验版，保留原Agent2默认，不宣称质量改进。下一轮应先在新开发样本上改进必要追问、排除性条件、安全拒绝和引用绑定，再用新的留出验收；不继续拿本轮已见题调到高分后声称独立测试。

## 复跑

```bash
python3 aftercare/scripts/evaluate_agentic.py predict --agent-id 6 --run agentic-repeat-dev
AFTERCARE_JUDGE_URL=http://127.0.0.1:11446/api/chat python3 aftercare/scripts/evaluate.py judge --run agentic-repeat-dev
python3 aftercare/scripts/evaluate.py summarize --run agentic-repeat-dev
```

新增留出复跑时加`--dataset agentic_holdout_v1.jsonl --split test`并使用新运行名。复跑不再称首次未见测试。原历史预测和gold不覆盖。

代码检查：Ruff、格式、Python语法和shell语法已检查。宿主机没有pre-commit和Mintlify CLI，未运行完整pre-commit、Mintlify预览及官网链接检查；已运行仓库MDX格式检查和本地链接检查。没有声称通过完整上游测试套件或生产安全验收。
