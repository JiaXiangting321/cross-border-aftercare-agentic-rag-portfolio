# 上游与本次贡献

官方仓库：<https://github.com/onyx-dot-app/onyx>。

固定发布版 `v5.1.3`，commit `3835aa4294198de48d318536081ea09fbde7aea6`。工作分支 `project/aftercare-v5.1.3`。用户要求固定稳定版，因此未按照上游日常开发建议 rebase 到 main。

沿用并保留：Next.js/React 完整界面、FastAPI、用户登录、管理员权限、Agent 配置、内部检索工具、文档导入、索引迁移、OpenSearch 检索、回答引用、会话保存、PostgreSQL、Redis 和 S3 兼容存储。没有独立研发整套 RAG 平台。

本次实际修改：

- 场景首页、知识库说明和原生示例问题入口，使用 Opal 组件与现有多语言机制。
- 管理员评测页及导航，读取真实后端接口和评测产物。
- `GET /api/admin/aftercare/evaluation`，复用 `FULL_ADMIN_PANEL_ACCESS` 权限。
- 对环境变量指定的 Agent，首轮调用现有 `internal_search`；复用工具执行、权限、引用和会话持久化链路。
- EmbeddingGemma 2 注册和文本编码加载适配，固定 revision、维度和前缀。
- rootless 部署、镜像摘要、单卡推理配置、40 篇模拟资料、评测与验证脚本、报告及截图。

核心聊天改动默认关闭。项目部署中通过 `AFTERCARE_REQUIRE_SEARCH_PERSONA_IDS=0,2` 启用，基线 Agent 1 不启用。首次配置 Agent ID 如不同，应同步该变量，并重新启动 API 服务。

上游根目录 `LICENSE` 的 MIT 版权和许可保留。`ee/` 等目录的附加许可与上游声明保持原样，不能把这些文件视为 MIT。本次没有修改企业版代码，也没有声称已经获得商业功能授权。模型各自的许可证见 [TECH_CHOICES.md](TECH_CHOICES.md)。

评测参考 <https://github.com/onyx-dot-app/EnterpriseRAG-Bench>，commit `d36685e273713975ee20299bbf1ab64165575b3c`，MIT。只参考其格式和评估方法，没有将完整语料导入知识库，也没有使用其榜单分数。本项目脚本独立适配当前 Onyx API，保留固定标准答案，避免官方可选答案纠正过程改变评分依据。

查阅的官方部署入口：<https://docs.onyx.app/deployment/getting_started/quickstart>，访问日期 2026-11-22、2026-11-24。采用仓库内完整 Compose 配置及局部覆盖，未采用缺少索引能力的 Lite。

第二轮新增贡献：原生RRF候选之后的可选业务元数据重排、三种私有Agent对照、40题开发数据和新60题同政策留出验证。实现不读取标准答案、不改变K、不改变ACL与引用链路。最新生效范围为Agent5启用完整重排、Agent4仅地区排序、原默认Agent0/2保持原排序。

2026-11-30最终Agentic新增贡献：结构化动作与动态可用动作集合、日期工具与来源规范化、共享预算、片段指针与段落条件保留、原生引用编号映射、实际来源期限和日期结果的程序比较、订单日期不再误过滤文档时间、默认Agentic发布及原60题回归。原生鉴权、ACL、索引、流式、工具执行与保存继续沿用底座。可选同模型复核实验保留但默认关闭；没有新增MCP、多Agent或真实退款接口。最终运行与失败见AGENTIC_OPTIMIZATION.md。
