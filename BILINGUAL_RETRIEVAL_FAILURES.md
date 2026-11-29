# 中英文检索失败案例

以下仅用于解释已经冻结的结果，不用于本轮调参。所有定位均为原始段落ID，不是PDF页码。

## dev：按英文−中文Recall@3差值排序的前5例

### 114934e1a1e818630ff33ac5c4cd4be6c6f75bb2
论文：Neural Collective Entity Linking
- EN：How effective is their NCEL approach overall?
- ZH：他们的 NCEL 方法总体效果如何？
- 神经重排Recall@3：EN=1.0000，ZH=0.0000
- 中文Top3：1811.08603:P6058315c8cb636e1, 1811.08603:P988b36251e6f3143, 1811.08603:P379c84e7087d84b2
- 一条原始金标证据：1811.08603:P4942d8fa5007d1be
- 原文摘录：In experiments, we first verify the efficiency of NCEL via theoretically comparing its time complexity with other collective alternatives. Afterwards, we train our neural model using collected Wikipedia hyperlinks instead of dataset-specific annotations, and perform evaluations on five public available benchmarks. The results show that NCEL consistently outperforms various baselines with a favorable generalization ability. Finally, we further pre
- 说明：只观察命中差异，尚未人工判定其成因。

### 154a721ccc1d425688942e22e75af711b423e086
论文：MCScript: A Novel Dataset for Assessing Machine Comprehension Using Script Knowledge
- EN：what crowdsourcing platform was used?
- ZH：使用了什么众包平台？
- 神经重排Recall@3：EN=1.0000，ZH=0.0000
- 中文Top3：1803.05223:P5afcbd274dab9569, 1803.05223:P6a13b7b38a3c917c, 1803.05223:Pc823fd1df69cafe8
- 一条原始金标证据：1803.05223:Pdc8cb72220b361fc
- 原文摘录：Machine comprehension datasets consist of three main components: texts, questions and answers. In this section, we describe our data collection for these 3 components. We first describe a series of pilot studies that we conducted in order to collect commonsense inference questions (Section SECREF4 ). In Section SECREF5 , we discuss the resulting data collection of questions, texts and answers via crowdsourcing on Amazon Mechanical Turk (hencefort
- 说明：只观察命中差异，尚未人工判定其成因。

### 184b0082e10ce191940c1d24785b631828a9f714
论文：Revisiting Summarization Evaluation for Scientific Articles
- EN：What is the common belief that this paper refutes? (c.f. 'contrary to the common belief, ROUGE is not much [sic] reliable'
- ZH：这篇论文反驳的普遍看法是什么？原问题引用了“ROUGE 并不那么可靠”这一表述。
- 神经重排Recall@3：EN=1.0000，ZH=0.0000
- 中文Top3：1604.00400:Pe70333fde29ed0b0, 1604.00400:Pa4eebcc1ca3e4abf, 1604.00400:P462ffbbff4a95538
- 一条原始金标证据：1604.00400:P41ecc785dcc09e61
- 原文摘录：Scientific summarization has attracted more attention recently (examples include works by abu2011coherent, qazvinian2013generating, and cohan2015scientific). Thus, it is important to study the validity of existing methodologies applied to the evaluation of news article summarization for this task. In particular, we raise the important question of how effective is Rouge, as an evaluation metric for scientific summarization? We answer this question
- 说明：只观察命中差异，尚未人工判定其成因。

### 2275b0e195cd9cb25f50c5c570da97a4cce5dca8
论文：From English To Foreign Languages: Transferring Pre-trained Language Models
- EN：How is the model transferred to other languages?
- ZH：如何将模型迁移到其他语言？
- 神经重排Recall@3：EN=1.0000，ZH=0.0000
- 中文Top3：2002.07306:Pa52aa86a0469da41, 2002.07306:P25f23c61c0281759, 2002.07306:P65378d9d0e7408c2
- 一条原始金标证据：2002.07306:Pd7e2429a3741508b
- 原文摘录：Do multilingual models always need to be trained from scratch? Can we transfer linguistic knowledge learned by English pre-trained models to other languages? In this work, we develop a technique to rapidly transfer an existing pre-trained model from English to other languages in an energy efficient way BIBREF8. As the first step, we focus on building a bilingual language model (LM) of English and a target language. Starting from a pre-trained Eng
- 说明：只观察命中差异，尚未人工判定其成因。

### 2f901dab6b757e12763b23ae8b37ae2e517a2271
论文：Quasi-Recurrent Neural Networks
- EN：What languages pairs are used in machine translation?
- ZH：机器翻译使用了哪些语言对？
- 神经重排Recall@3：EN=1.0000，ZH=0.0000
- 中文Top3：1611.01576:P04cff8ca35f4e6c7, 1611.01576:P87a835918e6379e7, 1611.01576:P0c062f93e0736c60
- 一条原始金标证据：1611.01576:Pc566f8f0b8ec3154
- 原文摘录：We evaluate the sequence-to-sequence QRNN architecture described in SECREF5 on a challenging neural machine translation task, IWSLT German–English spoken-domain translation, applying fully character-level segmentation. This dataset consists of 209,772 sentence pairs of parallel training data from transcribed TED and TEDx presentations, with a mean sentence length of 103 characters for German and 93 for English. We remove training sentences with m
- 说明：只观察命中差异，尚未人工判定其成因。

## test：按英文−中文Recall@3差值排序的前5例

### 10edfb9428b8a4652274c13962917662fdf84f8a
论文：Exploiting Token and Path-based Representations of Code for Identifying Security-Relevant Commits
- EN：How long is the dataset?
- ZH：数据集的长度是多少？
- 神经重排Recall@3：EN=1.0000，ZH=0.0000
- 中文Top3：1911.07620:Pabccfd4f178cde53, 1911.07620:Pf3f4890dc0466b70, 1911.07620:Peb080af978f37c35
- 一条原始金标证据：1911.07620:Pa550170565f6190f
- 原文摘录：For training our classification models, we use a manually-curated dataset of publicly disclosed vulnerabilities in 205 distinct open-source Java projects mapped to commits fixing them, provided by BIBREF23. These repositories are split into training, validation, and test splits containing 808, 265, and 264 commits, respectively. In order to minimize the occurrence of duplicate commits in two of these splits (such as in both training and test), co
- 说明：只观察命中差异，尚未人工判定其成因。

### 19ebfba9aa5a9596b09a0cfb084ff8ebf24a3b91
论文：Learning Distributed Representations of Sentences from Unlabelled Data
- EN：Which unsupervised representation-learning objectives do they introduce?
- ZH：他们引入了哪些无监督表示学习目标？
- 神经重排Recall@3：EN=1.0000，ZH=0.0000
- 中文Top3：1602.03483:Pb6bedfc346c43154, 1602.03483:P1b6508a93eb6f034, 1602.03483:P0c12b8f45bcb49d6
- 一条原始金标证据：1602.03483:Pb6a7f3e338255f2e
- 原文摘录：We address this issue with a systematic comparison of cutting-edge methods for learning distributed representations of sentences. We constrain our comparison to methods that do not require labelled data gathered for the purpose of training models, since such methods are more cost-effective and applicable across languages and domains. We also propose two new phrase or sentence representation learning objectives - Sequential Denoising Autoencoders
- 说明：只观察命中差异，尚未人工判定其成因。

### 1a2b69dfa81dfeadd67b133229476086f2cc74a8
论文：Incorporating External Knowledge to Answer Open-Domain Visual Questions with Dynamic Memory Networks
- EN：What type of external knowledge has been used for this paper?
- ZH：这篇论文使用了什么类型的外部知识？
- 神经重排Recall@3：EN=1.0000，ZH=0.0000
- 中文Top3：1712.00733:Pd7462303870d2c64, 1712.00733:P19bce3e0d6668143, 1712.00733:Pdf9482e8a48a3998
- 一条原始金标证据：1712.00733:Pb3cb49ec4ad1414f
- 原文摘录：Given an image, we apply the Fast-RCNN BIBREF27 to detect the visual objects of the input image, and extract keywords of the corresponding questions with syntax analysis. Based on these information, we propose to learn a mechanism to retrieve the candidate knowledge by querying the large-scale knowledge graph, yielding a subgraph of relevant knowledge to facilitate the question answering. During the past years, a substantial amount of large-scale
- 说明：只观察命中差异，尚未人工判定其成因。

### 243cf21c4e34c4b91fcc4905aa4dc15a72087f0c
论文：Neural Language Modeling with Visual Features
- EN：what is the size of the training data?
- ZH：训练数据的规模是多少？
- 神经重排Recall@3：EN=1.0000，ZH=0.0000
- 中文Top3：1903.02930:Pc213fcad343861b3, 1903.02930:P694eeb5cf2f99e10, 1903.02930:P4fd68fdfbaf196c0
- 一条原始金标证据：1903.02930:P0b66e7c35d0dd812
- 原文摘录：Our training data consist of about 64M segments from YouTube videos comprising a total of INLINEFORM0 B tokens BIBREF14 . We tokenize the training data using a vocabulary of 66K wordpieces BIBREF15 . Thus, the input to the model is a sequence of wordpieces. Using wordpieces allows us to address out-of-vocabulary (OOV) word issues that would arise from having a fixed word vocabulary. In practice, a wordpiece RNNLM gives similar performance as a wo
- 说明：只观察命中差异，尚未人工判定其成因。

### 246e924017c48fa1f069361c44133fdf4f0386e1
论文：Different Absorption from the Same Sharing: Sifted Multi-task Learning for Fake News Detection
- EN：How is the selected sharing layer trained?
- ZH：所选择的共享层是如何训练的？
- 神经重排Recall@3：EN=1.0000，ZH=0.0000
- 中文Top3：1909.01720:Pff3be83cfd005c2d, 1909.01720:Pf9daf9a873844fe8, 1909.01720:Pf2987bb6c60dc5b3
- 一条原始金标证据：1909.01720:Pcdc3f9a44af316ae
- 原文摘录：We propose a novel sifted multi-task learning method on the ground of shared-private model to jointly train the tasks of stance detection and fake news detection, filter original outputs of shared layer by a selected sharing layer. Our model consists of a 4-level hierarchical structure, as shown in Figure FIGREF6. Next, we will describe each level of our proposed model in detail.
- 说明：只观察命中差异，尚未人工判定其成因。
