# 跨境售后智能助手

面向五站点、多版本模拟售后政策的Agentic RAG应用。覆盖知识入库、动态检索与日期工具、证据问答、会话保存和效果评测。

## 流程与后端

用户问题 → FastAPI鉴权与会话 → Agent动作决策 → 检索或日期工具 → Observation → 补搜、追问或证据回答 → SSE流式输出与保存。

技术栈：Python、FastAPI、Pydantic、PostgreSQL、OpenSearch、Ollama、Qwen2.5、Docker。

执行约束包括工具预算、重复调用拦截、日期来源校验、原文片段索引与引用映射。程序结合实际来源期限和工具结果检查时间窗口，时间条件满足不等于所有售后条件满足。

## 阅读与演示

- [完整项目说明与后端流程](docs/PROJECT_OVERVIEW.md)
- [三分钟介绍](docs/INTERVIEW_3MIN.md)
- [部署、源码与复跑入口](aftercare/AGENTIC.md)
- [完整优化报告与失败记录](aftercare/AGENTIC_OPTIMIZATION.md)
- [最终60题预测及评分](aftercare/artifacts/evaluation/agentic-final-direct60-20261130/)
- [最终浏览器截图](aftercare/artifacts/screenshots/agentic-product60-20261130-v2/)

既有本机环境的启动入口为`bash aftercare/scripts/start.sh`，页面为`http://127.0.0.1:13820/app`。首次部署需按部署文档安装依赖、配置环境、导入政策和准备模型；本仓库不含密钥、模型、Docker卷或已配置的数据库，不宣称新机器一键运行。部分历史说明引用原工作区的portfolio工具，本仓库使用aftercare/scripts中的原始脚本。

## 评测结果

同一60题模拟政策回归中，相比优化前Agentic，自动正确性均分1.383 → 1.55/2；50题可回答样本的Recall@5为80% → 100%；工具错误29 → 0。引用支持率85.71% → 76.47%，自动满分比例仍为56.67%，最终串行P95为10.755秒。

这些是已见题回归，规划、生成与评分使用同一14B权重，未全量人工复核。Recall不是回答准确率；原版RAG使用7B，不把整体差异归因于单一架构因素。没有真实订单、退款执行、MCP或多Agent能力。

## 来源与许可证

完整应用基础设施的来源、固定版本与本项目业务贡献见[UPSTREAM](aftercare/UPSTREAM.md)，原始介绍保存在[README.upstream.md](README.upstream.md)。保留原有LICENSE及各目录许可，不能将带附加许可的目录一概视为MIT。项目业务贡献包括Agentic循环、日期与证据约束、检索修复、测评接口及产品适配。

这是当前工作区源码快照，不包含原工作区Git历史。上游自动工作流没有启用，避免上传后触发无关CI。文件来源、哈希及导出边界见[EXPORT_MANIFEST.json](EXPORT_MANIFEST.json)。
