# 跨语言候选与排序错误分析

全部失败条件逐查询保留于failure-diagnoses.json，自动归因均为候选诊断，不冒充人工确认。候选rank和重排输入rank保存完整；末端只保存Top10，因此>10是边界而非伪造精确名次。QASPER没有PDF物理页，不填假页码。

| 类别 | 失败条件记录数 |
|---|---:|
| multi_evidence_union_partial | 1132 |
| long_paragraph_chunking_review | 388 |
| cross_language_ranking_gap_candidate | 192 |
| chinese_lexical_zero_matches | 244 |
| translation_difference_needs_human_review | 238 |
| reranker_top3_loss | 62 |
| ranking_below_top3 | 454 |
| candidate_truncation_loss | 29 |
| initial_candidate_miss | 30 |
| terminology_append_needs_review | 16 |

## multi_evidence_union_partial

- query_id：04d1b3b41fb62a7b896afe55e0e8bc5ffb8c6e39；dev / en_vector；paper=1806.05513
- 证据ID：1806.05513:Pa3ccd66e463acefa
- 排名：候选=6；重排输入=6；最终=6
- 中文：每篇文本由多少名标注者进行标注？
- 参考英文：How many annotators tagged each text?
- 实际MT：How many labels do each text mark?
- 原文：The final code-mixed tweets were forwarded to a group of three annotators who were university students and fluent in both English and Hindi. Approximately 60 hours were spent in tagging tweets for the presence of humor. Tweets which consisted of any anecdotes, fantasy, irony, jokes, insults were annotated as humorous whereas tweets stating any facts, dialogues or speech which did not contain amuse
- 状态：自动候选诊断，非人工确认。

- query_id：04d1b3b41fb62a7b896afe55e0e8bc5ffb8c6e39；dev / en_hybrid；paper=1806.05513
- 证据ID：1806.05513:Pa3ccd66e463acefa
- 排名：候选=4；重排输入=4；最终=4
- 中文：每篇文本由多少名标注者进行标注？
- 参考英文：How many annotators tagged each text?
- 实际MT：How many labels do each text mark?
- 原文：The final code-mixed tweets were forwarded to a group of three annotators who were university students and fluent in both English and Hindi. Approximately 60 hours were spent in tagging tweets for the presence of humor. Tweets which consisted of any anecdotes, fantasy, irony, jokes, insults were annotated as humorous whereas tweets stating any facts, dialogues or speech which did not contain amuse
- 状态：自动候选诊断，非人工确认。

## long_paragraph_chunking_review

- query_id：04d1b3b41fb62a7b896afe55e0e8bc5ffb8c6e39；dev / en_hybrid_enrerank；paper=1806.05513
- 证据ID：1806.05513:P8cf8991542545fd2
- 排名：候选=2；重排输入=2；最终=5
- 中文：每篇文本由多少名标注者进行标注？
- 参考英文：How many annotators tagged each text?
- 实际MT：How many labels do each text mark?
- 原文：Annotators were given certain guidelines to decide whether a tweet was humorous or not. The context of the tweet could be found by searching about hashtag or keywords used in the tweet. Example (1) uses a hashtag `#WontGiveItBack' which was trending during the ICC cricket world cup 2015. Searching it on Google gave 435k results and the time of the tweet was after the final match of the tournament.
- 状态：自动候选诊断，非人工确认。

- query_id：04d1b3b41fb62a7b896afe55e0e8bc5ffb8c6e39；dev / zh_vector；paper=1806.05513
- 证据ID：1806.05513:P8cf8991542545fd2
- 排名：候选=9；重排输入=9；最终=9
- 中文：每篇文本由多少名标注者进行标注？
- 参考英文：How many annotators tagged each text?
- 实际MT：How many labels do each text mark?
- 原文：Annotators were given certain guidelines to decide whether a tweet was humorous or not. The context of the tweet could be found by searching about hashtag or keywords used in the tweet. Example (1) uses a hashtag `#WontGiveItBack' which was trending during the ICC cricket world cup 2015. Searching it on Google gave 435k results and the time of the tweet was after the final match of the tournament.
- 状态：自动候选诊断，非人工确认。

## cross_language_ranking_gap_candidate

- query_id：04d1b3b41fb62a7b896afe55e0e8bc5ffb8c6e39；dev / zh_vector；paper=1806.05513
- 证据ID：1806.05513:P8cf8991542545fd2
- 排名：候选=9；重排输入=9；最终=9
- 中文：每篇文本由多少名标注者进行标注？
- 参考英文：How many annotators tagged each text?
- 实际MT：How many labels do each text mark?
- 原文：Annotators were given certain guidelines to decide whether a tweet was humorous or not. The context of the tweet could be found by searching about hashtag or keywords used in the tweet. Example (1) uses a hashtag `#WontGiveItBack' which was trending during the ICC cricket world cup 2015. Searching it on Google gave 435k results and the time of the tweet was after the final match of the tournament.
- 状态：自动候选诊断，非人工确认。

- query_id：04d1b3b41fb62a7b896afe55e0e8bc5ffb8c6e39；dev / zh_hybrid；paper=1806.05513
- 证据ID：1806.05513:P8cf8991542545fd2
- 排名：候选=9；重排输入=9；最终=9
- 中文：每篇文本由多少名标注者进行标注？
- 参考英文：How many annotators tagged each text?
- 实际MT：How many labels do each text mark?
- 原文：Annotators were given certain guidelines to decide whether a tweet was humorous or not. The context of the tweet could be found by searching about hashtag or keywords used in the tweet. Example (1) uses a hashtag `#WontGiveItBack' which was trending during the ICC cricket world cup 2015. Searching it on Google gave 435k results and the time of the tweet was after the final match of the tournament.
- 状态：自动候选诊断，非人工确认。

## chinese_lexical_zero_matches

- query_id：04d1b3b41fb62a7b896afe55e0e8bc5ffb8c6e39；dev / zh_hybrid；paper=1806.05513
- 证据ID：1806.05513:P8cf8991542545fd2
- 排名：候选=9；重排输入=9；最终=9
- 中文：每篇文本由多少名标注者进行标注？
- 参考英文：How many annotators tagged each text?
- 实际MT：How many labels do each text mark?
- 原文：Annotators were given certain guidelines to decide whether a tweet was humorous or not. The context of the tweet could be found by searching about hashtag or keywords used in the tweet. Example (1) uses a hashtag `#WontGiveItBack' which was trending during the ICC cricket world cup 2015. Searching it on Google gave 435k results and the time of the tweet was after the final match of the tournament.
- 状态：自动候选诊断，非人工确认。

- query_id：04d1b3b41fb62a7b896afe55e0e8bc5ffb8c6e39；dev / zh_english_rerank；paper=1806.05513
- 证据ID：1806.05513:P8cf8991542545fd2
- 排名：候选=9；重排输入=9；最终=8
- 中文：每篇文本由多少名标注者进行标注？
- 参考英文：How many annotators tagged each text?
- 实际MT：How many labels do each text mark?
- 原文：Annotators were given certain guidelines to decide whether a tweet was humorous or not. The context of the tweet could be found by searching about hashtag or keywords used in the tweet. Example (1) uses a hashtag `#WontGiveItBack' which was trending during the ICC cricket world cup 2015. Searching it on Google gave 435k results and the time of the tweet was after the final match of the tournament.
- 状态：自动候选诊断，非人工确认。

## translation_difference_needs_human_review

- query_id：04d1b3b41fb62a7b896afe55e0e8bc5ffb8c6e39；dev / zh_mt_english；paper=1806.05513
- 证据ID：1806.05513:P8cf8991542545fd2
- 排名：候选=5；重排输入=5；最终=5
- 中文：每篇文本由多少名标注者进行标注？
- 参考英文：How many annotators tagged each text?
- 实际MT：How many labels do each text mark?
- 原文：Annotators were given certain guidelines to decide whether a tweet was humorous or not. The context of the tweet could be found by searching about hashtag or keywords used in the tweet. Example (1) uses a hashtag `#WontGiveItBack' which was trending during the ICC cricket world cup 2015. Searching it on Google gave 435k results and the time of the tweet was after the final match of the tournament.
- 状态：自动候选诊断，非人工确认。

- query_id：04d1b3b41fb62a7b896afe55e0e8bc5ffb8c6e39；dev / zh_mt_enrerank；paper=1806.05513
- 证据ID：1806.05513:P8cf8991542545fd2
- 排名：候选=5；重排输入=5；最终=>10
- 中文：每篇文本由多少名标注者进行标注？
- 参考英文：How many annotators tagged each text?
- 实际MT：How many labels do each text mark?
- 原文：Annotators were given certain guidelines to decide whether a tweet was humorous or not. The context of the tweet could be found by searching about hashtag or keywords used in the tweet. Example (1) uses a hashtag `#WontGiveItBack' which was trending during the ICC cricket world cup 2015. Searching it on Google gave 435k results and the time of the tweet was after the final match of the tournament.
- 状态：自动候选诊断，非人工确认。

## reranker_top3_loss

- query_id：06cc8fcafc0880cf69a2514bb7341642b9833041；dev / zh_english_rerank；paper=1809.06537
- 证据ID：1809.06537:P1610c6f214d22d83
- 排名：候选=5；重排输入=5；最终=10
- 中文：真实民事案件数据集的规模是多少？
- 参考英文：what is the size of the real-world civil case dataset?
- 实际MT：What is the size of the real civil case data set?
- 原文：Since none of the datasets from previous works have been published, we decide to build a new one. We randomly collect INLINEFORM0 cases from China Judgments Online, among which INLINEFORM1 cases are for training, INLINEFORM2 each for validation and testing. Among the original cases, INLINEFORM3 are granted divorce and others not. There are INLINEFORM4 valid pleas in total, with INLINEFORM5 support
- 状态：自动候选诊断，非人工确认。

- query_id：06cc8fcafc0880cf69a2514bb7341642b9833041；dev / zh_dual_enrerank；paper=1809.06537
- 证据ID：1809.06537:P1610c6f214d22d83
- 排名：候选=3；重排输入=3；最终=10
- 中文：真实民事案件数据集的规模是多少？
- 参考英文：what is the size of the real-world civil case dataset?
- 实际MT：What is the size of the real civil case data set?
- 原文：Since none of the datasets from previous works have been published, we decide to build a new one. We randomly collect INLINEFORM0 cases from China Judgments Online, among which INLINEFORM1 cases are for training, INLINEFORM2 each for validation and testing. Among the original cases, INLINEFORM3 are granted divorce and others not. There are INLINEFORM4 valid pleas in total, with INLINEFORM5 support
- 状态：自动候选诊断，非人工确认。

## ranking_below_top3

- query_id：114934e1a1e818630ff33ac5c4cd4be6c6f75bb2；dev / en_vector；paper=1811.08603
- 证据ID：1811.08603:P4942d8fa5007d1be
- 排名：候选=7；重排输入=7；最终=7
- 中文：他们的 NCEL 方法总体效果如何？
- 参考英文：How effective is their NCEL approach overall?
- 实际MT：How's their NCEL approach overall?
- 原文：In experiments, we first verify the efficiency of NCEL via theoretically comparing its time complexity with other collective alternatives. Afterwards, we train our neural model using collected Wikipedia hyperlinks instead of dataset-specific annotations, and perform evaluations on five public available benchmarks. The results show that NCEL consistently outperforms various baselines with a favorab
- 状态：自动候选诊断，非人工确认。

- query_id：114934e1a1e818630ff33ac5c4cd4be6c6f75bb2；dev / en_hybrid；paper=1811.08603
- 证据ID：1811.08603:P4942d8fa5007d1be
- 排名：候选=8；重排输入=8；最终=8
- 中文：他们的 NCEL 方法总体效果如何？
- 参考英文：How effective is their NCEL approach overall?
- 实际MT：How's their NCEL approach overall?
- 原文：In experiments, we first verify the efficiency of NCEL via theoretically comparing its time complexity with other collective alternatives. Afterwards, we train our neural model using collected Wikipedia hyperlinks instead of dataset-specific annotations, and perform evaluations on five public available benchmarks. The results show that NCEL consistently outperforms various baselines with a favorab
- 状态：自动候选诊断，非人工确认。

## candidate_truncation_loss

- query_id：4944cd597b836b62616a4e37c045ce48de8c82ca；dev / zh_mt_english；paper=1908.10084
- 证据ID：1908.10084:P0ecb34d27c0c4de8
- 排名：候选=64；重排输入=None；最终=not_in_candidate_pool
- 中文：评估了哪些迁移学习任务？
- 参考英文：What transfer learning tasks are evaluated?
- 实际MT：Which migration learning missions have been evaluated?
- 原文：CR: Sentiment prediction of customer product reviews BIBREF26.
- 状态：自动候选诊断，非人工确认。

- query_id：4944cd597b836b62616a4e37c045ce48de8c82ca；dev / zh_mt_enrerank；paper=1908.10084
- 证据ID：1908.10084:P0ecb34d27c0c4de8
- 排名：候选=64；重排输入=None；最终=not_in_candidate_pool
- 中文：评估了哪些迁移学习任务？
- 参考英文：What transfer learning tasks are evaluated?
- 实际MT：Which migration learning missions have been evaluated?
- 原文：CR: Sentiment prediction of customer product reviews BIBREF26.
- 状态：自动候选诊断，非人工确认。

## initial_candidate_miss

- query_id：a29c071065d26e5ee3c3bcd877e7f215c59d1d33；dev / zh_vector；paper=1908.10084
- 证据ID：1908.10084:Ped59c4c14ebf1623
- 排名：候选=None；重排输入=None；最终=not_in_candidate_pool
- 中文：语义文本相似度任务使用了哪些指标？
- 参考英文：What metrics are used for the STS tasks?
- 实际MT：What are the indicators used for the semantic synonym task?
- 原文：We evaluate the performance of SBERT for STS without using any STS specific training data. We use the STS tasks 2012 - 2016 BIBREF16, BIBREF17, BIBREF18, BIBREF19, BIBREF20, the STS benchmark BIBREF10, and the SICK-Relatedness dataset BIBREF21. These datasets provide labels between 0 and 5 on the semantic relatedness of sentence pairs. We showed in BIBREF22 that Pearson correlation is badly suited
- 状态：自动候选诊断，非人工确认。

- query_id：a29c071065d26e5ee3c3bcd877e7f215c59d1d33；dev / zh_hybrid；paper=1908.10084
- 证据ID：1908.10084:Ped59c4c14ebf1623
- 排名：候选=None；重排输入=None；最终=not_in_candidate_pool
- 中文：语义文本相似度任务使用了哪些指标？
- 参考英文：What metrics are used for the STS tasks?
- 实际MT：What are the indicators used for the semantic synonym task?
- 原文：We evaluate the performance of SBERT for STS without using any STS specific training data. We use the STS tasks 2012 - 2016 BIBREF16, BIBREF17, BIBREF18, BIBREF19, BIBREF20, the STS benchmark BIBREF10, and the SICK-Relatedness dataset BIBREF21. These datasets provide labels between 0 and 5 on the semantic relatedness of sentence pairs. We showed in BIBREF22 that Pearson correlation is badly suited
- 状态：自动候选诊断，非人工确认。

## terminology_append_needs_review

- query_id：c845110efee2f633d47f5682573bc6091e8f5023；test / zh_mt_english；paper=1911.05652
- 证据ID：1911.05652:Pf200a72e93c6dd1d
- 排名：候选=12；重排输入=12；最终=>10
- 中文：关于 Shakespeare 与 Flectcher 的结论有多大把握？
- 参考英文：How confident is the conclusion about Shakespeare vs Flectcher?
- 实际MT：How sure are the conclusions about Shakespare and Flickr? [original terms: Shakespeare, Flectcher]
- 原文：Combined versification-based and word-based models trained on 17th century English drama yield a high accuracy of authorship recognition. We can thus state with high reliability that H8 is a result of collaboration between William Shakespeare and John Fletcher, while the participation of Philip Massinger is rather unlikely.
- 状态：自动候选诊断，非人工确认。

- query_id：c845110efee2f633d47f5682573bc6091e8f5023；test / zh_mt_enrerank；paper=1911.05652
- 证据ID：1911.05652:Pf200a72e93c6dd1d
- 排名：候选=12；重排输入=12；最终=>10
- 中文：关于 Shakespeare 与 Flectcher 的结论有多大把握？
- 参考英文：How confident is the conclusion about Shakespeare vs Flectcher?
- 实际MT：How sure are the conclusions about Shakespare and Flickr? [original terms: Shakespeare, Flectcher]
- 原文：Combined versification-based and word-based models trained on 17th century English drama yield a high accuracy of authorship recognition. We can thus state with high reliability that H8 is a result of collaboration between William Shakespeare and John Fletcher, while the participation of Philip Massinger is rather unlikely.
- 状态：自动候选诊断，非人工确认。

## 结论边界
初始召回与排序损失分开：金标不在完整候选、在完整候选但被64截断、在重排输入但掉出Top3分别记录，不能仅凭平均Recall归因。Chinese lexical零匹配是可观测现象，不能自动证明分词算法本身有Bug；中英不同语料词项不重叠是重要限制。
译后与参考英文差值只提示翻译/措辞待审，不能证明语义错误。术语补回保证字面仍在检索问题中，不证明模型翻译含义正确。长段落被切成多块不代表切块已被人工判断过小/过大。标注并集多证据不完整时仍需查看任一替代集完整覆盖率。
当前选入150问的原文映射检查通过（311条原始标注）。未观察到已选样本的QASPER映射错误，不伪造此类失败案例；筛选排除规则与上游未映射记录另保留在旧selection.json。
