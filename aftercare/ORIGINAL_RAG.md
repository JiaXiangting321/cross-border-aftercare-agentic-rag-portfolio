# 原RAG的历史部署与说明

本页保留原版部署记录；当前最终Agentic以[README](README.md)和[运行说明](AGENTIC.md)为准。

# 跨境电商售后知识助手

2026-11-30新增独立 [Agentic RAG候选](AGENTIC.md)：模型自主选择追问、搜索、补搜与日期计算，复用原生界面和会话工具轨迹。默认Agent和历史成绩保留。候选入口为本机`/app?agentId=6`，使用独立Compose覆盖与模型服务；运行与评测边界见该文档。

最新检索优化见 [RECALL_OPTIMIZATION.md](RECALL_OPTIMIZATION.md)：同政策新增60题留出对照，Recall@5为81%→100%。增强版为 <http://127.0.0.1:13820/app?agentId=5>；因追问处理8/10→7/10，保留原默认Agent。

面向客服与客服主管的本地演示应用。客服输入问题后，系统检索模拟业务资料，返回处理建议及可查看的来源。资料覆盖日本、美国、德国、英国、澳大利亚站，包括政策版本、退换货、退款、物流、保修和客服 SOP。全部政策均为模拟示例。

本目录是项目交付包。上一级保留完整 Onyx 前后端、索引、知识库和 Agent 源码。上游来源与许可证见 [UPSTREAM.md](UPSTREAM.md)。原始上游 README 未覆盖。

## 访问与演示

本机地址：<http://127.0.0.1:13820/app>。评测页：<http://127.0.0.1:13820/admin/aftercare-evaluation>。

本机演示账号为 `admin_user@example.com`，口令为 `TestPassword123!`，来自上游测试账号约定。服务仅绑定回环地址。真实应用密钥保存在未提交的 `.env`。

从仓库根目录启动：

```bash
bash aftercare/scripts/start.sh
python3 aftercare/scripts/health.py --chat
```

停止本项目并保留卷数据：

```bash
bash aftercare/scripts/stop.sh
```

从首页选择四个示例问题，或打开“跨境电商售后知识助手” Agent。先演示日本站质量问题，再演示保修与退货的区别，最后演示缺少地区和日期时的追问。点击回答来源，检查业务文档 ID、版本和正文。管理员打开“售后评测”，查看真实运行记录和失败案例。

## 架构与边界

```mermaid
flowchart LR
  U[客服浏览器] --> W[原生 Next.js 界面]
  W --> A[原生鉴权与 FastAPI 聊天]
  A --> T[原生 internal_search]
  T --> O[OpenSearch 独立向量索引]
  T --> E[CPU 嵌入服务]
  A --> L[单卡 Ollama Qwen2.5 7B]
  A --> P[PostgreSQL 与 Redis]
  A --> S[S3 兼容文件存储]
  R[离线评测脚本] --> A
  R --> J[同一张卡 Qwen2.5 14B 裁判]
  R --> F[逐题 JSONL 与汇总产物]
  F --> V[原鉴权下的评测接口与页面]
```

使用 Standard 部署，保留原生文档索引与 Agent。对指定售后 Agent 强制先走现有检索工具；其他 Agent 保持原行为。默认配置只启用内部检索。未开发模拟工单、音视频、训练或商业平台功能。代码执行器因 rootless Docker 套接字权限未配置，保留源码并放入可选 profile，不计入验收功能。

主机实际有 8 张 RTX 4090，项目仅使用 GPU 1 的一张 24GB 卡。UUID 配置见 `scripts/model-server.sh`，可用 `AFTERCARE_GPU_UUID` 覆盖。其余卡未用于本项目。嵌入服务在 CPU 上运行。Qwen2.5 14B 仅用于离线评分。

## 在相同 Linux 环境重新部署

前置条件：Python 3.12+、Docker 24、rootlesskit、slirp4netns、fuse-overlayfs、uidmap、可用的用户 systemd，以及 NVIDIA 驱动。实际驱动为 535.113.01。项目不修改系统 Docker 或占用其他业务端口。

当前机器已完成依赖准备。全新目录执行以下步骤，已有 `.env` 时跳过生成，脚本拒绝覆盖它。

```bash
python3 aftercare/scripts/prepare_tools.py
python3 aftercare/scripts/init_env.py
python3 aftercare/scripts/fetch_models.py --judge
bash aftercare/scripts/install_services.sh
bash aftercare/scripts/build.sh
bash aftercare/scripts/warm_embeddings.sh
bash aftercare/scripts/compose.sh up -d --wait --wait-timeout 900
PYTHONPATH=aftercare/scripts python3 -c 'from client import OnyxClient; OnyxClient(register=True)'
python3 aftercare/scripts/bootstrap.py configure
python3 aftercare/scripts/bootstrap.py ingest
python3 aftercare/scripts/configure_scenario.py constrained
python3 aftercare/scripts/configure_default.py
python3 aftercare/scripts/health.py --chat
```

首次使用需在原生注册页创建演示管理员；第一个用户自动成为管理员。也可执行 `PYTHONPATH=aftercare/scripts python3 -c 'from client import OnyxClient; OnyxClient(register=True)'`。`client.py` 本身是可导入模块，无命令行动作。首次模型加载可能需数分钟。

本机代理监听 `127.0.0.1:10808`。rootless 网络内使用 `10.0.2.2:10808`；部署到其他机器时，按实际网络修改 `.env`、`build.sh` 和用户服务代理配置。Ollama 由 `10.0.2.2:11445` 供容器访问。上游镜像摘要见 `config/upstream-image-lock.json`，本地构建记录见 `config/runtime-lock.json`。Compose 5.8.0 与 Ollama 0.6.8 均有归档 SHA256 校验。

不要使用 Lite，也不要用浮动 `latest` 替换本项目镜像。不要运行 `down -v`。卷位于本项目 rootless Docker 数据目录内。正式数据备份与异机恢复没有验收；模拟知识库可从原始文件重新导入。

## 数据与评测

`data/knowledge` 包含 40 篇文档，`data/manifest.json` 保存元数据与哈希。`scripts/generate_data.py` 固定种子 `20261122`。开发集 20 题、测试集 60 题在 `data/evaluation`，不导入知识库。生成器拒绝覆盖发生变化的冻结数据。

```bash
python3 aftercare/scripts/generate_data.py
bash aftercare/scripts/run_evaluation.sh my-repeat
python3 aftercare/scripts/publish_reports.py
```

重跑使用新的运行名前缀，脚本拒绝覆盖旧预测。评测期间不要同时操作问答或运行其他 GPU 工作。完整配置、评分定义、实测结果和限制见 [EVALUATION.md](EVALUATION.md)。开发集选型见 `config/final-selection.json`。

近期技术为 2026-10-06 发布的 EmbeddingGemma 2。它已进入真实索引与问答对照，但开发集效果低于 Granite，因此不作为最终默认配置。切换实验必须重建独立索引：

```bash
bash aftercare/scripts/warm_embeddings.sh google/embeddinggemma-2
python3 aftercare/scripts/switch_embedding.py eg2
# 完成对照后恢复最终默认模型，同样重建索引
python3 aftercare/scripts/switch_embedding.py granite
```

## 交付索引

- [UPSTREAM.md](UPSTREAM.md)：上游版本、许可证、贡献范围。
- [TECH_CHOICES.md](TECH_CHOICES.md)：官方证据、模型版本和接口契约。
- [EVALUATION.md](EVALUATION.md)：全部结果、方法、失败和限制。
- [VALIDATION.md](VALIDATION.md)：逐项验收证据与未验证范围。
- [RESUME.md](RESUME.md)：两版简历条目。
- [INTERVIEW.md](INTERVIEW.md)：调用链与项目讲解。
- `artifacts/evaluation`：逐题预测、裁判原文、汇总 JSON/CSV。
- `artifacts/verification`：导入、逐篇索引、接口及重启检查。
- `artifacts/screenshots`：真实页面截图、页面文本和浏览器错误。
- `artifacts/environment`：构建、运行、失败及恢复日志。

异常中断后曾出现 PostgreSQL 文档记录存在、OpenSearch 索引为空的情况。已修复导入脚本的时间戳策略，可重新构建模拟资料。正常停止后的持久化检查以交付验收记录为准，不代表崩溃恢复或高可用承诺。

API 和后台共享已准备好的模型缓存，并通过 `HF_HUB_OFFLINE=1` 避免 tokenizer 冷启动外网阻塞。首次嵌入缓存准备需要访问 Hugging Face。EmbeddingGemma 2 的 Sentence Transformers 本地模块加载曾回退到在线读取配置，未验证完全隔离网络下的新模型重启。全新机器从零安装未另行验收；本机的实际启动、重建索引与重启记录单独保留。

来源侧栏已验证真实ID、元数据和片段；Ingestion API文档没有文件URL，未实现来源文件的网页全文预览。原始全文保存在 `data/knowledge`。评测页面采用应用默认UTC显示时间，原始JSON保留北京时间的 `+08:00` 偏移。

异机选择GPU时，在安装用户服务之前设置 `AFTERCARE_GPU_UUID`，例如 `AFTERCARE_GPU_UUID=GPU-实际UUID bash aftercare/scripts/install_services.sh`。用户服务依赖当前用户的systemd会话；未配置无需登录的系统开机服务。

## 第二轮检索优化复跑

固定数据与开发集选型：

```bash
python3 aftercare/scripts/generate_recall_holdout.py
python3 aftercare/scripts/configure_recall.py
```

全新运行应先完成三组40题开发对照，再冻结选择。当前 `config/recall-selection.json` 已冻结，不能覆盖。三个私有Agent编号以 `config/recall-agents.json` 为准，部署开关要与实际编号对应。

复跑已选方案使用新前缀：

```bash
python3 aftercare/scripts/run_recall_evaluation.py --prefix recall-repeat
```

该脚本先跑原60题回归，再跑新留出集off/final两组。重复运行只能称复跑，不能再称未见数据。第一轮数据与成绩以提交 `c1c9640` 为准，第二轮的排序代码和数据冻结单独保留。发布条件及生效范围见 `artifacts/verification/recall-release-decision.json`。
