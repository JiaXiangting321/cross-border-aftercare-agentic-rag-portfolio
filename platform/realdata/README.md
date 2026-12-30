# 跨境售后智能助手 V5 真实数据试点

本目录是 V5 的真实数据候选。从仓库根目录执行命令。历史 V4、原始 300 题、政策和原审核规则沿用各自版本。实验和数据按运行目录落盘。

## 数据来源和许可

| 来源 | 版本和许可 | 本次用途 |
| --- | --- | --- |
| [Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce) | Kaggle API 当前 v2，2021-10-01 更新，CC BY-NC-SA 4.0。此次匿名 HTTPS 可下载 | 历史巴西订单，2016–2018 年。仅用于非商用复验。Kaggle 数据说明里的旧版本编号与 API 最新版本编号分开记录 |
| [τ²-Bench](https://github.com/sierra-research/tau2-bench/tree/v0.2.0) | 官方 `v0.2.0`，提交 `f8de30c298689cbe0117d76a378e7315a17e5bd8`，仓库 MIT | Retail 公开仿真，使用官方工具、用户模拟器和评判器。退换货动作只修改仿真状态 |
| [ABCD](https://github.com/asappresearch/abcd) | v1.1，提交 `6b8700ce67c6b37b062dd7a60abc76d7ef832a97`，仓库附 MIT LICENSE | 众包角色扮演的流程和意图研究 |
| [Customer Support on Twitter](https://www.kaggle.com/datasets/thoughtvector/customer-support-on-twitter) | Kaggle 数据卡 v10，CC BY-NC-SA 4.0。发布者请完整数据或商业用途联系原作者 | 使用官方小样做粗粒度表达统计。原文、用户 ID 和对话链接留在本机 |

冻结评测复验需使用交接包中的 `aftercare300_v1.jsonl`，通过 `--history` 提供该文件的实际路径。实时查询和导入无需这个文件。

## Olist 入库和 Skill 复验

订单关联客户；商品明细关联订单、商品和卖家；支付和评价按订单独立一对多；物流时间来自订单的承运交接、签收和预计送达字段。同一订单多笔支付和多条明细分别汇总，避免连接后金额被重复累计。空字段保留为空，支付、评价和签收缺失可单独度量。订单状态、金额和日期均指历史快照。

归档做 ZIP CRC 校验并记录 SHA-256。导入在 PostgreSQL 事务和 advisory lock 内完成，使用 `COPY`、主键、外键及索引。同一指纹重导时保留首次导入时间和行数。不同指纹要求独立数据库。查询通过已有 `TaskSpec`、`Skill`、`Registry` 与 Checkpoint，以可信调用方给定的授权订单范围运行。历史客户标识只作本机分组，不给模型或输出接口。可公开内容仅包含聚合统计与代码。

```bash
local_data=platform/realdata/.local
python3 -B platform/realdata/olist.py download "$local_data"
python3 -B platform/realdata/olist.py import "$local_data" --psql 'psql -d olist' --report "$local_data/import.json"
python3 -B platform/realdata/olist_harness.py freeze "$local_data/order-cases" \
  --psql 'psql -d olist' --history aftercare/data/evaluation/aftercare300_v1.jsonl
python3 -B platform/realdata/olist_harness.py evaluate "$local_data/order-run" \
  --psql 'psql -d olist' --freeze "$local_data/order-cases"
```

导入连接使用测试环境数据库。读取端接受 `--trusted-order` 作为受信业务侧已授权订单，尚未绑定线上账户和会话的访问范围。评测先从源快照产生事实金标，以客户组隔离开发与测试，模型无法从输入获得查询答案。37 道用例评估四类工具及运行时，工具路由预先指定。既往同套 300 道政策题哈希同时核对。Twitter 与 ABCD 只用于语言和流程研究，和巴西订单或五个模拟站点没有身份映射。

```bash
git clone --depth 1 https://github.com/asappresearch/abcd.git "$local_data/abcd"
python3 -B platform/realdata/corpora.py "$local_data/abcd" "$local_data/twitter-sample.csv" \
  "$local_data/corpora.json" --download-sample
```

## τ² Retail 对照

`LLMAgent` 为官方基线。项目组在官方构造器所要求的类接口下，通过现有 Runtime 执行提议、门禁、有限修正和输出，工具实际执行及用户反馈由官方环境处理。工具参数按官方 Schema 验证。身份查询、用户归属、重复成功调用和显式确认有可观测门禁。确认检测采用文本与订单号规则，覆盖有限，诊断标记与官方任务奖赏分别报告。两臂使用同一个模型文件、用户模拟器、种子、工具和相同任务上限。Runtime 修正消耗额外模型调用，照实计入。官方总奖赏为 1 计任务成功；工具错误分母为已发往仿真器的工具调用。门禁拦截数单列，避免误算为真实工具返回错误。费用列来自 LiteLLM 暂无适用定价映射，实际负载看 Token、调用次数、GPU 与日志延迟。

```bash
git clone --depth 1 --branch v0.2.0 https://github.com/sierra-research/tau2-bench.git "$local_data/tau2"
uv venv "$local_data/tau-env"
uv pip install --python "$local_data/tau-env/bin/python" -e "$local_data/tau2" \
  'litellm==1.116.0' 'openai==3.76.1'
"$local_data/tau-env/bin/python" -B platform/realdata/tau_retail.py freeze "$local_data/tau2" "$local_data/retail-run" --cases 6
"$local_data/tau-env/bin/python" -B platform/realdata/tau_retail.py run "$local_data/tau2" "$local_data/retail-run" --cases 6
```

运行前启动专用回环 Ollama 服务 `127.0.0.1:11449`，`OLLAMA_CONTEXT_LENGTH=12288`、`OLLAMA_NUM_PARALLEL=1`。此协议绑定本地 `qwen2.5:14b` Q4_K_M 模型摘要。检查服务日志是否出现上下文截断。冻结文件记录任务、官方数据和适配器摘要。运行目录保留逐条奖赏、工具、错误、Token 和 Checkpoint。

## 试点验收

版本标签为 `v5.0.0-realdata-pilot.1`。原始记录和运行数据库按本机 Dataset Manifest 管理。仓库提供可公开的代码、复验说明与聚合指标。

[实测报告与简历口径](PILOT-RESULTS.md) · [聚合指标](metrics.json)
