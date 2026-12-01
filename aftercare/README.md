# 跨境售后智能助手：Agentic RAG

最终交付使用Agentic RAG。模型按真实工具观察选择检索、补搜、日期计算、追问与回答；程序约束动作、预算、来源和时间窗口。资料覆盖五站点、40篇版本化模拟政策。

## 本机运行

从工作区根目录：

```bash
python3 portfolio/manage.py demo aftercare
```

打开 <http://127.0.0.1:13820/app>。默认聊天Agent0和产品Agent6均启用Agentic，使用本地Qwen2.5 14B。产品入口为 <http://127.0.0.1:13820/app?agentId=6>。演示账号沿用本机测试管理员，先等待页面加载再手动输入问题。

`demo aftercare-agentic`是别名；`demo aftercare-original`选择历史后端，原7B对照为Agent2。升级前配置快照位置记录在`config/agentic-product.json`。

## 交付入口

| 内容 | 文件 |
| --- | --- |
| 最终流程、代码、构建与复跑 | [Agentic运行说明](AGENTIC.md) |
| 原60题优化前后、失败与取舍 | [最终优化报告](AGENTIC_OPTIMIZATION.md) |
| 运行镜像、模型与源码哈希 | `config/agentic-runtime-final.json` |
| 当前发布与旧配置快照 | `config/agentic-product.json` |
| 全部最终预测与评分 | `artifacts/evaluation/agentic-final-direct60-20261130/` |
| 当前浏览器截图 | `artifacts/screenshots/agentic-product60-20261130-v2/` |
| 源码底座及贡献归属 | [上游与贡献](UPSTREAM.md) |

同60题回归的最终自动正确性均分1.55/2，Recall@5为100%，自动引用支持76.47%，请求失败0/60。它是已见模拟政策回归，不是人工准确率或未知企业分布测试；部分指标退步和候选选择均公开。

当前调用链为前端代理、原生鉴权与会话、受约束动作循环、OpenSearch检索或日期工具、证据片段核验及来源期限比较、14B流式回答、引用与保存。订单日期不再自动过滤文档更新时间，显式用户筛选和ACL保留。

本机模型服务为`aftercare-agentic-ollama.service`，端口11446，单卡GPU4、上下文16384。首次建立服务需显式选择空闲GPU；代码包不含模型、虚拟环境、密钥和Docker卷。基础环境与历史部署步骤见[历史记录](ORIGINAL_RAG.md)，最终API构建覆盖见[运行说明](AGENTIC.md)。没有验收新机器一键迁移或系统开机运行。

没有真实订单、工单、支付或退款执行接口，没有新增MCP或多Agent。旧实验完整保留：[第一轮RAG](EVALUATION.md)、[检索排序](RECALL_OPTIMIZATION.md)、[初次Agentic候选](AGENTIC_EVALUATION.md)。
