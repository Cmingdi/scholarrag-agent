# 跨语言架构 0.5.2
中文 → 本地Marian中译英（个人可修订/缓存） → 原MiniLM+英文FTS → RRF → 英文CrossEncoder。可切换为E5原中文向量，或三通道双路融合。纯英文继续旧模型路径；原始向量Baseline始终可选。
默认开发集选择：zh_mt_enrerank；不是测试集选优。RAG_CROSS_LANGUAGE_MODE可为off/multilingual/translation/dual，RAG_CROSS_DEFAULT_RERANK控制默认中文重排；关闭可选路由会回退并记录原因。RAG_MULTILINGUAL_ENABLED、RAG_TRANSLATED_ROUTE_ENABLED支持关闭单路，权重由RAG_CROSS_WEIGHTS配置。
E5模型独立目录chroma-e5-small-v1，固定模型revision、384维、query:/passage:前缀、L2归一化和cosine索引。模型指纹不符拒绝混用；按原chunk ID和内容摘要批量upsert，可断点续建；旧MiniLM向量库不改。后台按就绪文献补齐，查询也可补齐当前范围。
译文缓存是项目研究目录的translation-cache.sqlite3，按账号+完整独立问题摘要+模型revision隔离。人工修订仅影响本人，需复制取证记录中的补全后问题；不是覆盖论文原文。失败保留类别并安全回退。当地缓存含问题原文，应按研究数据保护和备份，禁止上传Git。
运行时模型仅加载项目本地文件，禁远程代码/自动下载；Marian官方.bin由Torch>=2.6的安全权重加载器读取。部署需要提前下载模型；不通过收费API翻译或Embedding。Marian输入上限512 tokens、输出上限160 tokens；长问题可能截断，术语字面补回不保证语义正确。OMP/MKL默认4线程只作用于项目子进程，不改Windows系统环境。
RRF按规范原文位置/内容去重：同一路重复证据不重复投票；不同检索来源各投一次独立名次票，最终只输出一条证据。原文chunk ID、doc ID、物理页和证据摘要不随Embedding更换，最终生成前仍核对原始PDF。
问答、连续追问、比较、矩阵/综述共用检索入口；图表语义检索可用本地译文搜图注，精确Figure/Table/页码继续硬约束。回答语言由原始问题决定，译文仅用于检索；未真实调用新生成Prompt，仅Mock验收。Qwen图像仍逐次确认，不自动发送论文。
本轮还修复“它有…”裸指代，以及英文序数/图表指代规则；不明确仍澄清，不更改会话范围。模型缺失时trace明确回退原检索，回退保证可运行与范围安全，不保证同等召回。
