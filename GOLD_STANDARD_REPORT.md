# 真实论文金标准接入与审计
日期：2026-11-05。实际接入**40篇真实NLP论文、120个英文问题、238条上游人工证据标注**。数据来源为[Ai2 QASPER](https://huggingface.co/datasets/allenai/qasper)，v0.3，数据卡标明CC BY 4.0与人工标注来源；引文：Dasigi等，A Dataset of Information-Seeking Questions and Answers Anchored in Research Papers，NAACL 2021。

这解决了先前“只有合成标签、公开论文待审”的一部分阻碍：可以合法复用已发布的人类证据标签，**没有虚构本地标注者或专家复核**。原4篇PLOS数据及2篇未评测库存不改写，仍是独立历史资产。

| 项目 | 实际状态 |
|---|---|
| 英文人工证据 | 已接入120问；全部238条标注逐条核对上游原始字节 |
| 原文段落映射 | 1923个原始段落；精确文本映射，未模糊分配缺失证据 |
| 开发/测试隔离 | 20篇/60问各一组，无论文ID或全文摘要交集，哈希先冻结 |
| 中英文配对 | 120条中文译文、240个总查询变体；AI翻译，非人类原生中文问题 |
| 中文人工等价性复核 | 0；模板已生成，需实际人员审核 |
| 本地新增专家标注 | 0；不将完整性审计冒充专家正确性复核 |
| 物理PDF页金标 | 0；保留原始段落ID、章节、原文，不生成假页码 |
| 图表与跨论文金标 | 此版本不包含；FLOAT/视觉、不可回答或无法精确映射问题不纳入 |

准备/审计文件：selection.json记录过滤规则及排除原因，freeze.json记录数据/实现/模型SHA，cases.source.json保留原始人工标签，cases.bilingual.json附AI译文，gold-audit.json记录审计通过。目录为data/evaluation/qasper-bilingual-v1。
数据是出版论文的QASPER全文版本，**不是下载或重新生成的原始PDF**。不能据此宣称上传PDF端到端页码定位通过。当前范围也不能替代中文原始科研文献的专家标注。

人工后续复核可使用ZH_TRANSLATION_REVIEW.md和translation-review-template.json，填写真实人员与时间、修改理由；若改译文必须新建数据集版本并重新冻结，不覆盖已测test。程序能校验复核声明，不能证明填写者身份或判断正确。
