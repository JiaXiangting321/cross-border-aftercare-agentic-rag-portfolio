# 技术选型记录

官方资料首次核查于 2026-11-22，交付核查于 2026-11-24。模型与镜像锁文件记录实际运行版本。

| 组件 | 固定版本 | 接入位置与理由 | 官方来源 |
|---|---|---|---|
| Onyx | v5.1.3 / 3835aa4294198de48d318536081ea09fbde7aea6 | Standard 全栈，复用索引和 Agent | [正式发布](https://github.com/onyx-dot-app/onyx/releases/tag/v5.1.3)、[部署文档](https://docs.onyx.app/deployment/getting_started/quickstart) |
| Qwen2.5 | 7B Q4_K_M / manifest 845dbda0ea48… | 单卡回答模型，中文、成熟工具接口，实际无条件强制工具调用并不可靠 | [官方分发模型卡](https://ollama.com/library/qwen2.5:7b)、[开发者模型卡](https://huggingface.co/Qwen/Qwen2.5-7B-Instruct) |
| Qwen2.5 | 14B Q4_K_M / manifest 7cdf5a0187d5… | 独立权重的离线裁判，固定 Prompt、seed 与结构化输出 | [模型卡](https://ollama.com/library/qwen2.5:14b) |
| Ollama | 0.6.8 | 驱动 535 的 CUDA 12 兼容服务，实际 GPU 推理通过 | [官方发布](https://github.com/ollama/ollama/releases/tag/v0.6.8) |
| IBM Granite | granite-embedding-97m-multilingual-r2 / 835ad14087e140460703cf0fae09f97d469d65c2 | 上游原生支持的多语言嵌入基线与最终默认 | [开发者模型卡](https://huggingface.co/ibm-granite/granite-embedding-97m-multilingual-r2) |
| EmbeddingGemma 2 | f9972ac22e696a105c482202646979e33e4b5a1e | 近期组件，文本编码与真实业务索引、问答开发集对照 | [Google 发布记录](https://gemma.ai/models/releases/)、[官方模型卡](https://huggingface.co/google/embeddinggemma-2) |
| Sentence Transformers / Transformers | 6.3.0 / 5.24.0 | 仅模型服务镜像升级，支持新模型；业务 API 镜像不全量升级 | [ST 发布](https://github.com/huggingface/sentence-transformers/releases/tag/v6.3.0)、[Transformers 发布](https://github.com/huggingface/transformers/releases/tag/v5.24.0) |
| Compose | 5.8.0 | 上游 `env_file` 对象与覆盖语法需要较新 Compose | [官方发布](https://github.com/docker/compose/releases/tag/v5.8.0) |

Qwen、Granite 和 EmbeddingGemma 2 模型卡标注 Apache 2.0。模型权重不提交仓库。完整 Ollama manifest、哈希与镜像摘要分别位于 `config/model-lock.json`、`config/model-manifests` 和 `config/upstream-image-lock.json`。

## 近期组件的证据与接入

Google 的正式发布记录将 EmbeddingGemma 2 列于 **2026-10-06**，处于用户指定的 2026-09-22 至 2026-11-22 窗口内。此次采用官方固定 revision，不凭模型名称推断发布时间。

仅加载文本编码器，设置 `vision_config=None`、`audio_config=None`。有效文本参数量约 270M。安装 Pillow 和 CPU torchvision 是上游 Processor 导入依赖，不代表开发音视频功能。编码使用 CPU float32，未训练模型。

| 契约 | Granite | EmbeddingGemma 2 |
|---|---|---|
| 维度 | 384 | 768 |
| L2 归一化 | true | true |
| 查询前缀 | 空 | `task: search result \| query: ` |
| 文档前缀 | 空 | `title: none \| text: ` |
| 模型 revision | 835ad140… | f9972ac2… |
| 文档标题 | 原生 Onyx chunk 正文与元数据 | 原生 chunk 正文含标题；固定前缀不额外动态抽取标题 |

新旧模型使用不同的 OpenSearch 索引。`switch_embedding.py` 使用原生 reindex 流程，等待切换后逐篇检索 40 个业务 ID。恢复 Granite 时同样创建新索引，不能把 768 维与 384 维向量混用。

加载探针实测输出 `[1,768]`，查询与文档范数均为 1，所有值有限。冷加载探针约 21.7 秒，不是端到端问答耗时。加载回归测试 18 项通过。原始失败日志也保留，包含旧依赖缺少模型类、Processor 依赖及修复过程。

## 开发集对照与决定

同一 7B 回答模型、同一约束 Prompt v2、同一检索路由，20 题开发集：

| 指标 | Granite | EmbeddingGemma 2 |
|---|---:|---:|
| Recall@5（17 道可回答题） | 100.00% | 97.06% |
| 自动正确性均分（0–2） | 1.50 | 1.00 |
| 完整性 | 85.00% | 76.67% |
| 引用支持率 | 94.74% | 72.73% |
| P95（秒） | 6.220 | 7.323 |

选择 Granite 作为最终默认。近期组件确实完成索引与问答对照，但没有提升。这个结果不等于该模型普遍较差：本语料只有 40 篇，检索接近饱和，回答与引用也受上下文顺序影响。未使用测试集为近期模型调参。

初始 Qwen3 4B 出现工具参数、超时和评分语义问题，因此在独立测试前弃用。4B 裁判校准产物单独归档。14B 裁判与回答模型同属 Qwen 家族，存在相关偏差；自动评分不代表人工核验。完整独立测试结果见 [EVALUATION.md](EVALUATION.md)。

重建最终镜像时发现 API tokenizer 冷启动受外网读取阻塞，已通过共享固定缓存和 API 侧 `HF_HUB_OFFLINE=1` 解决。模型服务仍可联网下载缺失资源。EmbeddingGemma 2 的本地 Pooling 模块加载曾触发在线重试，故不宣称该实验组件在断网重启时可用。最终 Granite 默认链路另做正常重启验收。

## 第二轮候选重排

在固定Granite、Qwen2.5 7B及K=5下，增加应用层业务元数据软重排。参考[OpenSearch官方重排说明](https://docs.opensearch.org/latest/search-plugins/search-pipelines/rerank-processor/)（访问2026-11-24），实际接入在Onyx的RRF之后、LLM选文档之前，没有启用OpenSearch ML重排处理器或新增模型。完整方案与实测见RECALL_OPTIMIZATION.md。新留出Recall@5为81%→100%，但追问处理退步，故以独立增强Agent提供。
