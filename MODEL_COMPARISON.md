# 模型比较与资源实测

| 候选 | 许可（模型卡） | 权重MiB | 架构隐藏维度 | 本轮状态 |
|---|---|---:|---:|---|
| intfloat/multilingual-e5-small | mit | 448.8 | 384 | 已下载并本地推理 |
| intfloat/multilingual-e5-base | mit | 1060.7 | 768 | 仅检查规格，未下载/评测 |
| BAAI/bge-m3 | mit | 2165.9 | 1024 | 仅检查规格，未下载/评测 |
| cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 | apache-2.0 | 448.8 | 384 | 仅检查规格，未下载/评测 |
| Helsinki-NLP/opus-mt-zh-en | cc-by-4.0 | 297.6 | 512 | 已下载并本地推理 |

E5-small实际检索向量384维；Marian隐藏维度512不是检索向量。E5-base/BGE-M3没有填模拟性能，多语言Reranker未运行，不能推断其效果。仅下载两项新CPU模型，新增权重约747MiB，另有词表和索引。既有MiniLM与英文CrossEncoder保留。
官方来源：https://huggingface.co/intfloat/multilingual-e5-small 、https://huggingface.co/Helsinki-NLP/opus-mt-zh-en ，其余候选的固定repo/revision与许可证见logs/v052-model-specifications.json；完整实际权重SHA见model-versions.json。
本机Windows 11、约16GiB RAM，开始时约3GiB可用，实验Torch4线程。不同时间可用内存会变化；不以模型文件大小冒充实际RSS。未下载额外多语言重排器是本轮资源预算选择，不宣称其一定无法在本机运行。

- e5：冷进程模型+库加载15.361s；单次功能探针0.078s；进程峰值744.6MiB。此探针不是科研准确率评测。

- translation：冷进程模型+库加载13.560s；单次功能探针0.431s；进程峰值735.6MiB。此探针不是科研准确率评测。

- reranker：冷进程模型+库加载12.928s；单次功能探针0.031s；进程峰值457.0MiB。此探针不是科研准确率评测。

## 独立完整调用探针
固定5条开发问题，各测试英文默认、中文首次缓存未命中与立即重复命中。实际计时包含检索/本地译文/重排，未调用LLM、不含HTTP；不是生产负载测试。

| 条件 | n | 平均墙钟秒 | P50秒 | P95秒 | 平均进程CPU秒 | 峰值MiB |
|---|---:|---:|---:|---:|---:|---:|
| en_default | 5 | 0.153 | 0.119 | 0.303 | 0.409 | 1001.5 |
| zh_cache_miss | 5 | 5.827 | 5.632 | 6.878 | 15.369 | 1001.5 |
| zh_cache_hit | 5 | 4.979 | 5.339 | 5.938 | 13.328 | 1001.5 |

首次未命中可含MT/重排器冷加载，命中重复更接近暖态；5条样本P95仅描述性。同一探针进程保留前序模型缓存，表中各条件峰值不是单模型独占内存。CPU秒为本地计算成本，外部按量API费用为0；不虚构电费、人民币单价或供应商账单。
索引实际大小与断点构建数据：{"indexes": {"minilm": {"chunks": 2713, "rss_bytes": 919470080, "directory_bytes": 15469300}, "e5": {"chunks": 2713, "rss_bytes": 1077293056, "directory_bytes": 15460360}}, "seconds": 585.3730938000081, "prefixes": {"e5_query": "query: ", "e5_passage": "passage: "}, "separate_indexes": true}
