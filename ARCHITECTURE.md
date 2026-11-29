# 架构与运行边界
Streamlit → 仅本机FastAPI → SQLite目录/会话/权限 + Chroma文本向量；DeepSeek用于生成，Qwen-VL仅在确认后接收选定合成/用户授权图像。

## 核心链路
上传PDF → 本地解析/切块/Embedding → Chroma及目录 → 图注/图表候选提取 → 科研Agent。
LangGraph：load → plan → research → visual → generate → persist。visual或歧义节点可中断等待确认。一个科研工作流而非多Agent堆叠。
会话保存固定文献顺序、当前论文、主题、证据/图表/论断ID。历史只用于意图理解；科研事实重新读取原文。新工作流采用规则化指代与上下文补充，不应宣传为完整LLM问题改写器。

## 持久化
`data/research/catalog.sqlite3`：原目录和新增scholar_*表；增量建表不破坏旧数据。
`data/research/workflow.sqlite3`：LangGraph checkpoint。Chroma、PDF也在项目data目录下（可通过RAG_RESEARCH_DATA调整研究数据根目录）。
运行、事件、原始模型输入输出保存在本地受权限控制的数据中；普通日志不打印密钥或原文。原始trace仍属于敏感研究资料，备份必须保护。

## 检索与证据
保留原始向量基线；混合模式结合向量和词项召回；图文融合加入图注、元数据及已确认的个人视觉观察，按页面合并排序。没有图像Embedding或神经重排。
视觉解释属于模型观察，不能冒充原文事实。来源存在性和语义支持程度分开；失效证据在返回时重新检查并隐藏原文。

## 预算和并发
历史打包约2400 tokens，生成证据输入总预算约22000 tokens，单来源约700 tokens；长期消息仍落盘。单会话最多20篇，综述最多8篇，每轮最多3张新图，任务300秒，递归上限12，全局2并行、每用户2个活动任务及20次任务/分钟。
Token是预算估算；有供应商usage则记录实际返回值。成本需MODEL_PRICES_JSON人工配置，仅估算，不代表账单。

## PDF线程与安全
PyMuPDF原生操作串行进入专用单线程，避免多线程并发调用。原文/模型输出视作不可信输入，引用ID白名单、CSV公式防护及外部Markdown图片抑制生效。没有操作系统级PDF沙箱；180秒等待不能强杀卡住的原生解析。

## 部署
Python3.12项目虚拟环境；本机8000/8501仅loopback。试用公网隧道只转发前端，保留登录、TLS及跨域保护。Docker方案提供非root和持久卷，后端不发布公网；尚未运行容器验收。生产需要HTTPS网关、备份、资源隔离、并发压测与密钥轮换。
完整备份需停止服务后复制整个data/research，包含catalog和workflow及向量/PDF。旧备份脚本没有完整workflow快照，不可据此承诺中断任务恢复。
