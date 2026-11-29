<!-- BILINGUAL-GOLD-V1 -->
> 最新进展（2026-11-05）：已另行接入QASPER的40篇/120问公开英文人工证据金标并完成中英文配对检索。见 [金标报告](GOLD_STANDARD_REPORT.md) 与 [真实论文双语评测](BILINGUAL_RETRIEVAL_EVALUATION.md)。中文译文尚待人工复核；以下保留历史实验/计划，不能与新指标直接横比。

# 真实论文评测集：已准备内容与执行计划
日期：2026-11-05。当前实际规模**4篇公开方法/科研实践论文，2开发、2保留测试；15条开发候选问题；0条人工金标准**。未达到建议30–50篇/100–150问。没有编造人工标签或用模型自评分替代。

| 分区 | 标题 | DOI | 许可 |
|---|---|---|---|
| dev | Ten Simple Rules for Reproducible Computational Research | 10.1371/journal.pcbi.1003285 | CC BY，出版商XML明示 |
| dev | Ten Simple Rules for Effective Statistical Practice | 10.1371/journal.pcbi.1004961 | CC BY，出版商XML明示 |
| test | Ten simple rules for writing and sharing computational analyses in Jupyter Notebooks | 10.1371/journal.pcbi.1007007 | CC BY，出版商XML明示 |
| test | Ten simple rules for quick and dirty scientific programming | 10.1371/journal.pcbi.1008549 | CC BY，出版商XML明示 |

官方来源为PLOS Computational Biology；每篇manifest包含来源链接、许可原文、下载时间、PDF SHA256、XML和固定分区。虽然XML部分article-type写research-article，这些文献以方法/实践建议为主，不等于多疾病或实验数值研究的代表性样本。
数据目录：data/evaluation/v050-public。开发候选问题来自章节标题模板，expected_evidence为空、reviewer为空、label_status=pending_human_review。程序执行的是原文/索引/页码工程检查，不是人工验证语义相关性。
test两篇未入库、未计算检索排名；heldout-inventory.json固定其PDF摘要。开发和测试文献在下载脚本中先分开，公开开发检查只选择dev；测试集不得用于反复选权重。

## 本轮真实论文已验证
2篇开发论文上传本地隔离API、PDF解析/切块/本地Embedding/Chroma、图表扫描、文件名/页码/DOI约束、召回片段与原始PDF一致性、本地神经重排能运行。原始结果logs/v050-public-smoke.json含15条查询及来源页码。**没有调用DeepSeek/Qwen，没有验证问答或读图语义准确率。**

## 人工标注流程
1. 扩充到至少30篇许可明确、含实际方法与实验图表的研究论文；按DOI/论文家族分组划分开发/最终测试，避免同一研究版本泄漏。覆盖领域、人群、表格、多子图和阴性结果，不能仅采纳“十条规则”类文章。
2. 先冻结问题与PDF摘要，再标注事实、方法比较、数值/单位、图表定位、跨论文综合和连续指代六类；目标100–150问，跨论文问题同一分区，保存turn关系。
3. 两名实际研究者独立标注原文片段、物理页码、Figure/Table号和相关性0–3；分歧仲裁，记录真实reviewer、时间、理由。区分正文证据与视觉读数，不能自动生成human_reviewed。
4. scripts/validate_real_gold.py验证复核声明、版本、页码和原文一致性。程序无法证明填表者是人或其判断正确，仍依赖真实人工流程；当前运行结果ready=false，15条均待审。
5. 开发集选检索参数/Prompt；最终测试只在配置冻结后运行一次并保留失败。若查看测试后修复，需新留出集，旧测试转回归集。

## 指标和费用边界
人工金标准就绪后再计算Recall@K、MRR、nDCG、跨论文覆盖；对同一页不同块先定义相关性粒度。证据支持、数值错误、视觉准确、综述冲突/缺口、连续追问由标注者评分并保留分母/置信区间。
本轮这些真实质量指标均**尚未验证**。再次调用收费模型、上传私人论文或扩大收费评测须用户新授权；本轮无新增收费调用。

复现：prepare_real_papers.py（入站公开下载）、check_public_papers_v050.py（只测dev）、validate_real_gold.py（只报准备度）。最终test无自动评测入口，避免误把未审标签算成成绩。
