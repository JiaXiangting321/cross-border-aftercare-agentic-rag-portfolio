# 验收记录

记录人：实施 Agent。日期：2026-11-24。未声称真实人工审核。

| 项目 | 实际证据 |
|---|---|
| 原版基础服务与登录 | original-surfaces.json、original-home.png、first-start.log；初始模型与工具失败也保留，未掩盖 |
| 40篇导入及索引 | import-receipts.json、index-switch-eg2.json、index-switch-granite.json；逐篇按业务ID检索，不用空查询随机10条充当全量检查 |
| 新嵌入编码契约 | embedding-probe-v3.log：768维、范数1、有限值；独立索引并完成20题真实问答 |
| 模型加载回归 | model-unit-tests.log：18 passed |
| Python检查 | ruff-final.log；相关代码compileall；所有项目shell脚本bash -n |
| 前端 | web-example-build.log：生产构建及TypeScript通过；frontend-checks.log：格式通过、oxlint 0错误5条已有告警 |
| 真实评测接口 | product-api.json：管理员返回数据，与两组汇总逐项相同；health记录：匿名403 |
| 必经检索正负路径 | product-api.json：最终60/60调用内部检索；缺少允许的检索工具时返回错误且answer为空 |
| 独立评测 | acceptance-baseline-test与acceptance-final-test各60题；全部预测、评分和耗时保存 |
| 浏览器完整流程 | browser-e2e.json：示例触发流式聊天HTTP200、来源侧栏、会话刷新恢复、真实评测页；page_errors为空 |
| 页面与演示 | screenshots/home.png、answer.png、sources.png、evaluation.png；demo/aftercare-demo.webm |
| 正常重启 | normal-restart.json：同一索引、同一40个文档ID、旧会话和新问答均可用；未重新导入资料 |

浏览器发现并修复首页示例缺少原生 `submit-on-load` 参数。更新容器后代理仍使用旧地址的问题，通过启动/更新脚本重启本项目nginx解决。

浏览器脚本关闭时曾记录Playwright pending Response的Target closed警告，不是页面JS错误；实际流程记录及截图另存。页面展示和传输通过不代表答案全部正确：演示回答也出现退货截止日偏差与无依据扩写，已经公开保留。

来源侧栏展示真实ID、地区/版本元数据和检索片段。Ingestion API来源没有文件URL，本次未增加网页全文文件预览；完整原始资料在data/knowledge。不要把这一能力写成已验证的全文预览。

未验证：完整上游测试套件、多租户与企业功能、跨用户完整ACL矩阵、生产并发、高可用、异常崩溃恢复、异机备份恢复、完全断网的新模型启动、全新机器安装，以及模拟工单。Mintlify CLI不可用，已运行文档格式与本地资源检查，未进行Mintlify开发预览。未公开部署、未用付费API、未停止其他项目服务。

全部路径相对本目录：证据位于artifacts/environment、artifacts/verification、artifacts/screenshots和artifacts/demo。

主机未安装pre-commit，本次逐项运行相关Ruff、oxfmt、oxlint、TypeScript/生产构建、文档格式和feature-map完整性检查。没有声称运行整个pre-commit流水线。持续追加的用户服务日志保留在本机且不纳入Git；交付时快照为delivery-systemd-*.log。

## 第二轮检索优化验收

- recall-unit.log：6项业务边界测试通过。
- recall-ruff.log：相关Python检查通过；相关代码compileall、项目Shell语法检查通过。
- recall-probe.json：三种策略实际进入聊天管线，保修开发样例1/3→3/3前五名证据。
- recall-data-freeze.json / recall-selection.json：数据与算法在新留出预测前冻结，源码与数据哈希核对通过。
- 三组40题开发对照、原60题已见回归、两组60题新留出均实际完成；请求与裁判格式失败0。
- recall-product.json：真实后端指标匹配产物，增强Agent检索前五名证据通过。
- recall-final.json：40个业务ID仍可检索，真实评测接口与匿名403检查通过。
- browser-e2e-recall.json：流式HTTP200、来源、刷新恢复及新评测页面通过，页面JS错误为空。
- recall-release-decision.json：追问处理退步，未替换原默认Agent，增强Agent5独立保留。

第二轮未修改前端源码，沿用原生产构建。仅重建后端镜像并更新本项目API、后台和MCP服务；未更换模型、重建索引或重新导入资料。没有追加全量上游、跨用户ACL或崩溃恢复验收。
