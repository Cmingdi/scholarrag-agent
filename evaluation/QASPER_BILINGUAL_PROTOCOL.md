# QASPER 中英文配对检索协议 v1

此版本只测文本段落检索，不测收费模型生成。来源：[Ai2官方数据卡](https://huggingface.co/datasets/allenai/qasper)、[原始研究论文](https://aclanthology.org/2021.naacl-main.365/)。引用 Dasigi, Lo, Beltagy, Cohan, Smith, Gardner (2021)，数据许可 CC BY 4.0。中文问题是本助手制作的翻译衍生物，随原许可归属，不冒充人工翻译。

数据：`data/evaluation/qasper-bilingual-v1`。论文和问题选择按SHA256排序预先确定；原始dev/test各20篇、3问/篇，共120问、240个语言变体。英语人类证据来源在原始annotation_id中保留，没有新增假标注者。中文语义等价性尚需人工审核。

主评测是已知目标论文中的段落检索，中文和英文使用同一英文论文、同一证据金标。对各段落做900字符/120重叠切块，局部向量及FTS各取64候选，比较向量、RRF、RRF+本地CrossEncoder；命中按原段落ID去重再计算Recall、MRR、nDCG和任一原标注集完整覆盖率。原始并集Recall不等同于必须找齐所有替代标注才算正确，须结合完整覆盖指标解读。

**不能与生产向量Top10切块、PDF页分散或旧6条合成查询指标直接横比。** 此评测没有物理PDF页信息，不将段落序号伪装成页码。局部神经模型为英文模型；本实验记录中文查询实际结果，不预设其跨语言效果良好。

冻结后不改权重/模型；先运行dev，再用相同实现运行test。结果PASS是执行通过，不是质量门槛通过。test使用后不再是可反复调参的独立留出集。修改译文、样本、候选或模型必须新建版本，不覆盖旧指标。

在项目根目录使用现有虚拟环境：

```powershell
# 首次准备：已生成时拒绝覆盖，避免丢失冻结数据
.\.venv\Scripts\python.exe scripts/prepare_qasper_gold.py
.\.venv\Scripts\python.exe scripts/freeze_bilingual_gold.py
.\.venv\Scripts\python.exe scripts/audit_qasper_gold.py
.\.venv\Scripts\python.exe scripts/test_bilingual_evaluation.py

# 本次交付已运行dev/test，重现必须显式声明相同版本
.\.venv\Scripts\python.exe scripts/evaluate_bilingual_gold.py --split dev --repeat-identical
.\.venv\Scripts\python.exe scripts/evaluate_bilingual_gold.py --split test --repeat-identical
.\.venv\Scripts\python.exe scripts/report_bilingual_gold.py
```

数据与实现使用原始字节SHA，当前Windows文件换行也是冻结字节的一部分。`frozen-implementation.zip`保留精确源码快照；换机器或换行格式改变时应核对它，不能直接删除校验绕过。模型版本记录在freeze.json。大数据、索引和日志被Git忽略，代码和翻译表保留在本地Git；请另行备份该数据目录以保持复现资产。

结果JSON保留每次问题、语言、排名、全部人工证据集合、模型/代码版本和指标。完整性校验不等于重新做专家语义复核。私人论文不参与、DeepSeek/Qwen调用为0，公开数据下载及本地CPU推理不使用收费API。
