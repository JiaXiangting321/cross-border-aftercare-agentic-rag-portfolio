# 跨境售后Agentic RAG最终版

最终产品为Agentic RAG。打开 <http://127.0.0.1:13820/app>，默认聊天Agent0已启用Agentic；产品Agent6入口为 <http://127.0.0.1:13820/app?agentId=6>，名称“跨境电商售后知识助手”。两者使用本地Qwen2.5 14B。原Agent2作为“售后原版RAG对照”保留并显式绑定7B。

当前镜像为`aftercare-backend:v5.1.3-agentic24`，精确ID、源码哈希和模型配置见`config/agentic-runtime-final.json`。完整60题回归为`agentic-final-direct60-20261130`。最终发布与升级前配置位置见`config/agentic-product.json`。

## 请求怎样执行

模型按用户信息与真实工具观察输出结构化动作：检索、日期计算、追问、回答或无法确认。Schema校验后映射为原生工具调用；检索仍经过原有权限过滤、用户显式筛选和OpenSearch查询。证据不足时模型可以换查询补搜。

订单付款、签收和申请日期不再自动变成文档创建/更新时间过滤。政策依地区、付款日与真实来源的适用时间判断；日期工具计算签收到申请或故障的自然日差。

最终回答前，模型选择真实来源与片段编号，程序取回原文，保留同段条件与版本元数据，建立连续引用编号到原生SearchDoc的映射。程序仅在来源期限可解析且日期工具结果与用户事件匹配时，给出是否满足时间窗口的比较；其他退货与保修条件仍须核对。

最终通过原生流式生成、引用解析和会话持久化输出。片段来源真实不等于最终语义正确；保留全部预测与失败，不承诺自动完成业务决策。

## 执行约束

- 每轮最多4次工具尝试，搜索最多3次。日期成功计算后不再提供重复date动作。
- 重复参数拦截，搜索与日期共享每轮预算。保留原生6次循环上限。
- 日期必须来自用户、用户明确年份语境的规范化结果或当前检索资料。无年份或跨年歧义需要追问。
- 部分日期按明确且不倒退的同年语境展开，工具结果记录`date_assumptions`。这不是对任意省略年份的自动猜测。
- 无证据不能给政策结论。计算后仍无政策时须先取证。
- 模型规划上下文和证据选择上下文分别设限；不读取题目ID、标准答案或gold文件。
- 没有真实订单、支付、工单或退款执行工具；没有接入新的MCP或多Agent。

## 代码入口

| 文件 | 用途 |
| --- | --- |
| `backend/onyx/chat/aftercare_decision.py` | 动作Schema、状态约束、证据片段选择、来源版本过滤与最终上下文 |
| `backend/onyx/chat/aftercare_answer.py` | 来源期限与日期结果的程序比较；可选结构化复核实验 |
| `backend/onyx/chat/llm_loop.py` | 原生执行循环、引用映射、流式生成与终态输出 |
| `backend/onyx/tools/tool_implementations/search/aftercare_agentic.py` | 原生搜索包装与日期计算 |
| `backend/onyx/tools/tool_implementations/search/aftercare_agentic_state.py` | 共享预算、日期规范化和来源校验 |
| `backend/onyx/tools/tool_constructor.py` | Agentic开关、原有Action权限及显式筛选 |
| `aftercare/scripts/evaluate_agentic.py` | 原生接口预测与版本化运行快照 |
| `aftercare/scripts/report_agentic60.py` | 同题哈希、分类错误、真实工具与引用身份对照 |
| `aftercare/scripts/promote_agentic.py` | 原生API发布和旧配置快照 |

路径相对仓库根目录。

## 启动与复跑

工作区根目录运行`python3 portfolio/manage.py demo aftercare`。`demo aftercare-agentic`是同一入口的别名。既有本机服务已配置GPU4；首次创建模型服务需要显式设置一张可用卡的`AFTERCARE_GPU_UUID`。不能自动占用其他任务的GPU。

首次建立独立提供商时，在模型服务可用后运行`python3 aftercare/scripts/configure_agentic.py --provider-name 'Aftercare Agentic Local' --api-base http://10.0.2.2:11446`。当前机器已经完成配置。

在售后仓库根目录构建或恢复API：

```bash
DOCKER_HOST="unix://$PWD/aftercare/runtime/run/docker.sock" docker build -f aftercare/Dockerfile.agentic -t aftercare-backend:v5.1.3-agentic24 .
bash aftercare/scripts/compose_agentic.sh up -d --no-deps --wait --wait-timeout 900 api_server
bash aftercare/scripts/compose_agentic.sh restart nginx
```

单卡模型服务为`aftercare-agentic-ollama.service`，端口11446，上下文16384。它是本机临时用户服务，不是已验收的开机部署。代码包不含模型、Docker卷或密钥，需按基础部署步骤重建依赖。

复跑60题使用新运行名：

```bash
python3 aftercare/scripts/evaluate_agentic.py predict --agent-id 6 --dataset test.jsonl --split test --run agentic-new-regression
AFTERCARE_JUDGE_URL=http://127.0.0.1:11446/api/chat python3 aftercare/scripts/evaluate.py judge --run agentic-new-regression
python3 aftercare/scripts/evaluate.py summarize --run agentic-new-regression
```

`evaluate_agentic.py`默认读取最终运行快照；历史运行使用`--runtime-config`指定原版本。原版对照入口为`/app?agentId=2`，`demo aftercare-original`选择历史后端部署；最终默认聊天的数据库配置与升级前快照单独管理。

## 测评与演示

完整结果、退步与最终选择见[优化报告](AGENTIC_OPTIMIZATION.md)。原20题初次候选成绩保存在[历史验收](AGENTIC_EVALUATION.md)，不作为当前最终成绩。

浏览器演示：日本站自营台灯2026-10-12付款，2026-11-01签收，2026-12-01申请无理由退货，未使用且配件齐全。展开日期工具核对30天，查看JP-RET-V2来源，再刷新核对保存记录。先等待页面加载完成再手动提交。

可选同模型复核的开关为`AFTERCARE_AGENTIC_ANSWER_REVIEW=true`，最终配置为false。它增加耗时且没有稳定收益，因此保留为对照实验，不计入最终方案的质量提升来源。
