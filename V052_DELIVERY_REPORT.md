# ScholarRAG-Agent 0.5.2 交付
实际实现：本地中译英与缓存/个人修订、独立E5索引、双路可配RRF、译后英文重排、原始/关闭/失败回退、问答/追问/比较/矩阵/综述/图表入口共用；没有增加Agent或工作区数量。
独立分支feature/cross-language-v052，回退标签rollback-before-v052-20261105。不删除文献/会话，不覆盖旧索引，不改API Key，不推送远程。仅项目.venv新增sentencepiece/sacremoses/psutil，模型是公开官方入站下载，私人论文未发送第三方。

## 最终问题逐项回答
1. 中文差的主要原因：详见逐查询候选日志，不只看聚合分数。原中文向量常已把证据放进64候选，但前排排序弱；中文FTS与英文词项缺乏交集；直接把中文交给英文重排器也会丢前排。不能把所有失败归结为初始未召回。
2. 新留出集：纯E5 Recall@3=.3661，纯MT英文检索=.3092；MT−E5配对95%区间[-.2458,.1267]，尚不能确定单路线孰优。译后重排完整管线=.4508，参考英文组不是实际MT。
3. 双路原始=.3247，相对MT原始差+.0156，95%区间[-.0578,.1000]；双路重排=.4342，低于MT重排=.4508，没有证明稳定额外收益。完整负向结果保留。
4. 原中文直接英文重排=.0900，低于中文混合=.1522；译后重排相对MT原始点增+.1417，但问题级95%区间[-.0250,.3139]跨0。默认完整管线相对原中文混合增+.2986，95%区间[.1167,.4722]。多语言Reranker未下载，未伪造分数。
5. 英文控制：{"en_vector": {"recall_delta": 0.0, "mrr_delta": 0.0}, "en_hybrid": {"recall_delta": 0.0, "mrr_delta": 0.013888888888888895}, "en_hybrid_enrerank": {"recall_delta": 0.0, "mrr_delta": 0.0}}，预设非劣门槛通过，纯英文路径未切换。评测背景语料由40篇扩至50篇，全局BM25的IDF可能改变排序；混合MRR差值不归因为算法提升。
6. CPU延迟/内存：见MODEL_COMPARISON.md，分别报告阶段时间和独立完整调用探针、冷加载、缓存命中、峰值工作集和CPU秒；不虚构账单。
7. 默认方案：zh_mt_enrerank，开发集预定规则选择，测试后未更改。部署映射到项目.env，仍可关闭或改为多语言/双路。
8. 缺失验证：中文AI译文25条抽样复核全部pending；真实生成/新Qwen Prompt无收费API验收；QASPER是NLP论文段落级已知论文检索，不是PDF页金标、中文原文论文、临床专业质量或跨论文综述质量认证。额外多语言重排未测；Docker运行仍未测。新fresh仅30问，后续调参要另留出新数据。

## 验收和证据
2700次排序、10800组K指标独立复算，311条原始人工证据映射一致；数据/实现/权重/译文SHA先冻结。新本地集成15项通过：真实E5/MT/英文重排，生成仅Mock。初次裸指代范围测试失败已修复，初始失败日志v052-integration-initial.*保留。
免费回归：新增12项单元、原Scholar 11项与v050质量22项单元通过；Scholar完整Mock集成、旧研究接口Mock集成、两进程重启恢复通过。生成均为Mock，本地检索为真实推理。最终前端/健康/类型检查状态汇总见logs/v052-final-checks.json；界面首次因服务未就绪失败，重试发现重复测试会话标题造成选择歧义；选择器新增短ID，测试标题唯一化。新排序使删除来源测试与待恢复图表任务共用同篇时，接口正确拒绝409；已分离测试夹具，没有放宽范围校验。失败日志单独保留。所有自动测试收费调用0。
实验精确源码保留于frozen-source并核对原code_hash。实验后只完善了检索失败分支：跨语言路由失效时禁止再把原始中文送英文重排器；实测使用的classify/fuse/rerank函数未变，未回调参数或改动分数。此新增故障分支由最终单元/集成测试验证，不能冒称其故障状态在全模型可用的科学评测中被测试过。

## 启动与配置
PyCharm继续使用项目.venv，选择RAG - All Services，或运行run_services.py。先停止旧实例，避免8000/8501占用。
本地：http://127.0.0.1:8501/ ，API：http://127.0.0.1:8000/docs 。公网试用原地址在最终v052-health.json中核验。电脑、服务、隧道需保持运行。
环境变量RAG_CROSS_LANGUAGE_MODE=off/multilingual/translation/dual；RAG_CROSS_DEFAULT_RERANK控制中文默认重排；两路启停、权重和翻译可选。模型缺失trace回退；首次E5索引可能较慢，逐块摘要支持中断恢复。个人修订请从取证记录复制独立检索问题，缓存按完整问题匹配。

## 复现（项目根目录，免费）
```powershell
.\.venv\Scripts\python.exe scripts/prepare_v052_models.py
.\.venv\Scripts\python.exe scripts/v052_experiment.py translate
.\.venv\Scripts\python.exe scripts/v052_experiment.py index
.\.venv\Scripts\python.exe scripts/v052_experiment.py dev
.\.venv\Scripts\python.exe scripts/run_v052_final.py freeze
# test/fresh已使用，脚本拒绝把重复执行当新测试；原始runs保留可复算
.\.venv\Scripts\python.exe scripts/report_v052.py
.\.venv\Scripts\python.exe scripts/test_v052.py
.\.venv\Scripts\python.exe scripts/check_v052_integration.py
```
首次最终评测命令为run_v052_final.py test及fresh；现已完成，不能据其结果反复调参再称独立。需要完整重跑应保存旧结果、使用新实验版本与留出集，不删除冻结/校验文件绕过限制。旧v1实验请用旧回退源码或旧frozen-implementation.zip，不在新源码下绕过旧哈希检查。
交付六文件：CROSS_LANGUAGE_ARCHITECTURE.md、CROSS_LANGUAGE_EVALUATION.md、CROSS_LANGUAGE_ERROR_ANALYSIS.md、TRANSLATION_REVIEW.csv、MODEL_COMPARISON.md、本报告。全部配置与原始结果存data/evaluation/cross-language-v052；数据/模型/日志忽略Git，需要本地另备份。最终公开评测证据另打包为data/evaluation/v052-evidence-bundle.zip（不含私人论文、账号库、密钥、模型权重或向量索引），其SHA保存logs/v052-evidence-bundle.json。

## 本轮修改和新增文件

- CROSS_LANGUAGE_ARCHITECTURE.md
- CROSS_LANGUAGE_ERROR_ANALYSIS.md
- CROSS_LANGUAGE_EVALUATION.md
- MODEL_COMPARISON.md
- TRANSLATION_REVIEW.csv
- V052_DELIVERY_REPORT.md
- evaluation/v052_fresh_zh.json
- scripts/check_v052_integration.py
- scripts/prepare_v052_evaluation.py
- scripts/prepare_v052_models.py
- scripts/profile_v052.py
- scripts/report_v052.py
- scripts/run_v052_final.py
- scripts/test_v052.py
- scripts/v052_experiment.py
- server/core/cross_language.py
- .env.example
- README.md
- USER_GUIDE.md
- client/components/scholar_workbench.py
- requirements-lock.txt
- run_services.py
- scripts/check_scholar.py
- scripts/check_v050_ui.py
- server/api/scholar_routes.py
- server/core/research_chat.py
- server/core/research_index.py
- server/core/research_vision.py
- server/core/scholar_agent.py
- server/core/scholar_figures.py
- server/core/scholar_retrieval.py
- server/core/scholar_store.py
- server/main.py
- server/requirements.txt
