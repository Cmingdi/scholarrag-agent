# 检索错误分析与修复（0.5.0）
日期：2026-11-05。先复核FEATURE_MATRIX、TEST_REPORT、EVALUATION_REPORT及原始JSON，并在修改前复跑原实验。原始结果保存于logs/v050-original-evaluation.json，复现保存于logs/v050-reproduced-evaluation.json，聚合指标完全一致。

## 已确认问题
1. **分数**：原代码已使用RRF，没有直接相加BM25与向量距离；两者原始值不可当作同一量纲概率。问题在于候选和融合层级，不应把不存在的分数相加错误写成已发现问题。
2. **查询污染**：Agent把所有多论文任务当compare，并附加participants/cohort/results/limitations；普通事实查询被无关词干扰。现在仅明确比较任务做覆盖保留，方法扩展只在方法查询触发。
3. **重复与层级**：先按块RRF截断，再按页与图注再融合；同一页的文本/图表可能二次加分。现在按“文档+物理页+规范文本摘要”去重，在来源内去重后计排名，最终按页限制重复。不同论文相同文字不跨文档合并。
4. **图表挤占**：旧图表页与文本同权二次RRF，导致图注弱命中的页面升位。现在图注/个人视觉观察作为补充证据，不再反向提升正文页面得分，正文名额保留。读图任务仍明确检索图表并请求授权。
5. **精确约束**：文件名、DOI、PDF页码、Figure/Table编号改为范围约束；缺失图号/页码返回空，不悄悄返回其他图。Figure3与3b区分。DOI依赖已提取或人工修正的元数据，缺失不猜。
6. **过早截断**：向量/词项候选各64，去重/可选重排/页多样性后选12；单页最多2个块。原始Baseline保留原向量Top10，无查询路由，便于对照。新策略没有将文档级分数当段落相关度。

## 配置与解释
RAG_FUSION_STRATEGY=rrf（默认）或rank_sum（逆名次加权）；RAG_FUSION_WEIGHTS支持vector/lexical/exact的0–5权重，非法/全零安全回退。RRF固定k=60，默认等权；未对旧6问搜索最优权重。
可选择本地神经重排。模型cross-encoder/ms-marco-MiniLM-L6-v2（Apache2，官方固定提交233902d25c440f23af6f7d6e94d2946bac0bee0a）已下载到data/models，仅本地safetensors、禁用远程代码。模型主要面向英文，不能承诺中文跨语种能力。缺失或异常保留原排序并记录fallback。
解释信息包括路由、来源候选数、去重数量、各来源名次、融合分数、最终页码与重排状态；保存在所属任务事件/receipt，不打印原文到普通日志。免费API：POST /research/scholar/retrieval/inspect（仍需认证与知识库权限）。

## 诊断重放（仅旧6问，不是独立测试）
| 模式 | Recall@3 | MRR@3 | nDCG@3 |
|---|---:|---:|---:|
| baseline | 1.0000 | 0.6944 | 0.7718 |
| v040_hybrid | 0.8333 | 0.6667 | 0.7103 |
| v050_routed | 1.0000 | 0.9167 | 0.9385 |

这组变化主要验证精确文件名/图号路由修复，不代表真实科研场景提升。没有据此更改默认权重。新增独立反例见test_v050_quality.py和check_v050_integration.py；原始基线/失败日志保留。
旧代码通过retrieve_v040与rollback-v040-20261105保留。旧六问复现：scripts/evaluate_scholar.py；新诊断：scripts/evaluate_v050.py。真实论文暂只验证本地工程链路，尚无人工金标准Recall/MRR。

主要剩余风险：英文MiniLM文本Embedding、中文到英文论文的跨语言检索；词项OR召回对长查询的泛词影响；64候选在大库的覆盖；图表复杂布局；神经重排的学术领域适配。需在冻结独立数据上验证，不能继续用旧六问调参并宣称泛化。
参考：[官方CrossEncoder接口](https://sbert.net/docs/package_reference/cross_encoder/model.html)、[模型卡与许可](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2)。
