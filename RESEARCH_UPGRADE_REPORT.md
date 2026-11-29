# 研证工作台 · 企业化基础版升级报告

> 2026-11-05 增量更新：六个独立工作区、真实DeepSeek叙述性综述、Qwen-VL指定页视觉问答均已实现。操作、真实与Mock验收区别、未实现的全库图像检索见 [第三次升级说明](RESEARCH_V3_GUIDE.md)。本文件以下保留前一版验收记录。

日期：2026-11-04，Asia/Shanghai。面向用户确认的“论文阅读与研究设计”场景。

## 交付定位

本次交付是已在 Windows 本机实装和验收的单实例论文证据工作台，具备团队使用所需的账号/知识库授权基础。
不把它描述成已经完成 SSO、渗透测试、真实业务评测或高可用验收的正式企业生产系统。
旧项目及旧向量库未删除，升级前源码保存在 `logs/before-research-upgrade.zip`，不含密钥或用户 PDF。

## 已实现功能

| 模块 | 实际行为 |
|---|---|
| 知识库目录 | 新建并切换知识库，显示就绪文档数和文本块数 |
| 文档归档 | 保留原 PDF、SHA256、页码、版本与状态，支持原文件下载和页图核对 |
| 后台入库 | 单工作线程、持久化任务、阶段进度、失败原因、显式重试、启动恢复未完成任务 |
| 上传去重 | 相同库内同内容不再写入；不同库不通过重复标志泄露文件是否存在 |
| 版本替换 | 同名不同内容生成新版本；新版本成功后才排除旧版 |
| 回收站 | 删除后排除检索；保留文件可恢复；删除或替换来源后隐藏相应历史回答 |
| 指定论文聊天 | 全部/单篇/多篇选择，后端验证文档归属与就绪状态，空范围不回退到全库 |
| 连续对话 | 持久化个人会话，基于最近历史改写追问；范围或模式变化开启新会话 |
| 论文对照 | 分别从 2–6 篇论文取证，预留每篇片段，返回中文对照与引用 |
| 研究设计拆解 | 主体队列、招募、纳排、样本流转、训练拆分和外部验证的结构化阅读指引 |
| 混合检索 | 现有本地 MiniLM + SQLite FTS5（英文词/中文双字词）+ RRF 排名融合 |
| 引用与取证记录 | 文件、版本、物理页码、片段、改写问题、每篇覆盖数量与耗时；校验引用标号 |
| 账号与权限 | 本地回环开发模式或 accounts 模式；管理员/editor/viewer、知识库成员授权、撤销与停用 |
| 会话边界 | 会话仅本人可读，文档范围不可偷偷改变，跨知识库访问和已删除来源请求失败关闭 |
| 操作审计 | 保存动作、对象与数量；不保存密钥、密码或论文正文到审计记录 |
| 备份恢复 | SQLite 一致性快照 + 原 PDF + 哈希清单；只恢复到新目录；失效旧令牌并自动重建向量 |
| 服务管理 | 保留 PyCharm 一键入口；增加受项目 PID/命令行约束的 `run_services.py --stop` |

## 针对原问题的改造

1. “用中文回答”不再独立检索这几个字，而是结合历史问题改写；回答默认中文。
2. “能挑选一篇 PDF 吗”等操作问题直接返回本地操作说明，不以论文片段作答。
3. 比较论文时不依赖全库 top-3 碰巧包含两篇，每篇独立检索并预留证据片段。
4. 方法问题增加招募、纳排、主体队列等检索词与方法片段排序提示，并明确区分外部验证队列。
5. 证据不足表述为“本次检索片段未提供”，不把检索失败说成整篇论文没有相关内容。
6. 回答没有有效引用标号时，不展示未经引用的模型结论；同时显示取回片段供人工核对。

## 自己可持续优化的特点

这些是针对论文场景的工程组合与产品设计，不宣称发明了向量检索、RRF 或聊天历史等底层算法。

- **按研究问题取证**：把研究设计问题引导到队列建立与验证证据，减少图注和作者贡献片段占据上下文。
- **按篇均衡的比较**：为每篇分配片段预算，同时显示每篇“取回数/引用数”，让只回答一篇的问题可见。
- **可追溯阅读记录**：独立问题、检索改写、来源版本、页码与引用标号共同形成可导出的证据记录。
- **带范围边界的记忆**：知识库、文档集合、模式共同限定会话；删除和版本更新后不沿用失效证据。
- **索引与回答模型分离**：论文统一在本地索引，切换 DeepSeek/Groq/Gemini 不需要重做 Embedding。

## 架构

```mermaid
flowchart LR
  UI[Streamlit 研证工作台] --> API[FastAPI research API]
  API --> ACL[账号与知识库范围校验]
  ACL --> Rewrite[追问补全与中英检索改写]
  Rewrite --> Retrieve[FTS5 与向量检索融合]
  Retrieve --> Balance[按篇取证与研究方法提示]
  Balance --> LLM[所选模型中文回答]
  LLM --> Check[引用标号与范围再次校验]
  Check --> Evidence[证据片段 页码 取证记录]
  API --> Queue[持久化入库任务]
  Queue --> PDF[本地 PDF 解析]
  PDF --> SQLite[SQLite 目录及全文索引]
  PDF --> Chroma[独立 Chroma 向量库]
```

## 实际验收

所有自动化论文都由脚本合成，标题明确标注 synthetic，未将用户的真实论文发送用于自动测试。
测试目录为 `data/research-tests`，与真实工作台 `data/research` 隔离。

### 功能与真实模型：15 项通过

执行 `scripts/check_research_upgrade.py --real`，真实验收结果冻结保存在 `logs/research-real-acceptance.json` 和同名 log。
最终代码还执行不调用真实模型的完整回归，结果见 `logs/research-acceptance.json` 与 `logs/research-final-regression.log`。

- 账号登录、角色与知识库隔离。
- 真实本地 Embedding 的异步 PDF 入库，文件名及物理页码保留。
- 内容哈希去重。
- 单篇严格过滤、双篇均衡取证。
- 空范围与越权知识库拒绝访问。
- 授权下载原 PDF 和页图。
- 操作帮助不进入论文检索。
- 真实检索配合 Mock LLM：历史传递、范围不可变、引用标号和外链图片处理。
- **真实 DeepSeek**：中文比较两篇合成论文，正确给出 86/240 的主体队列人数，并引用两篇。
- **真实 DeepSeek**：连续追问排除条件，保持两篇论文的比较上下文。
- 删除、失效历史隐藏与可恢复重建。
- 同名新版本成功替换旧版检索范围。
- 授权撤销、账号停用、账号模式关闭旧版无隔离接口。
- 登录失败限流。
- 审计不包含密码、令牌或论文正文。

实际真实模型输出保存在验收目录的 `real-comparison.json`，仅包含合成资料。
引用标号存在校验不等同于逐句事实蕴含校验；未宣称真实论文任务准确率。

### 备份恢复：6 项通过

`scripts/check_research_recovery.py` 验证备份哈希、拒绝覆盖、恢复后账号登录、模拟处理中任务恢复、自动向量重建、重建后双篇检索。
证据：`logs/research-recovery.json`。
初次测试发现 Windows SQLite 连接未显式关闭导致快照文件无法删除，已使用 closing 显式关闭连接后复测通过。

### 权限并发与范围边界

`scripts/check_research_permissions.py` 验证系统只读角色不能提升为编辑者、并发停用管理员仍保留一个有效管理员、已停用账号的旧身份快照被拒绝。
另包含超过 20 篇的全库范围元数据边界检查，避免把全库模式误当成指定选择上限。
并验证取证记录随会话落盘、恢复后可读取，避免只恢复回答而丢失检索依据。
证据：`logs/research-permissions.json`。

### 前端交互

`scripts/check_research_frontend.py` 通过四个区域渲染、单篇选择、方法模式、双篇比较选择、论文数量不足时禁用问答等检查。
证据：`logs/research-frontend.log`。示例知识库只含合成论文，不混入用户旧索引。

### 运行与依赖

最终浏览器验证已完成：在真实 DeepSeek 双论文比较之后，恢复历史会话，再追问“这次只比较每篇论文的排除条件”，回答正确引用两篇合成论文，取证记录随消息持久化。证据：`logs/research-browser-check.json`。
最终前后端健康检查均返回 HTTP 200；界面截图：`logs/research-workbench-final.jpg`。当前浏览器停留在“文档管理”，可直接上传论文。

- `python -m compileall -q server client scripts run_services.py` 通过。
- `pip check`：No broken requirements found。
- PyMuPDF 从原验收工具依赖提升为后端显式依赖，当前环境已安装，不需修改系统 Python。
- `run_services.py --stop` 已验证两个端口均停止，然后重新启动服务。

## 本次主要文件

新增后端：`research_store.py`、`research_auth.py`、`research_index.py`、`research_chat.py`、`api/research_routes.py`。
新增前端：`components/research_workbench.py`、`utils/research_api.py`。
新增验收/维护脚本：`check_research_upgrade.py`、`check_research_recovery.py`、`check_research_permissions.py`、
`check_research_frontend.py`、`seed_research_demo.py`、`research_backup.py`。
修改入口 `server/main.py`、`client/app.py`，DeepSeek 输出预算 `llm_chain_factory.py`，启动器 `run_services.py`，
后端依赖、`.env.example`、`client/.streamlit/config.toml`、README 与中文指南。旧组件和旧 API 保留；账号模式封闭无隔离旧数据接口。

## 数据保留与迁移

旧索引目录保持原样，未将未知临时 UUID 伪装成原文件名。
原系统已清理的 PDF 无法凭空恢复，因此需要重新上传建立新档案。
尝试保存当前旧浏览器会话残留的上传字节；本次观察到的会话没有可恢复上传内容，未自动读取其他浏览器或无关目录。
新上传原 PDF 和历史版本都保留在本机；回收站是逻辑删除。备份包括这些保留数据和密码哈希，不包括 `.env`。

## 正式上线仍需完成

当前默认是仅回环访问的 local 模式，不能当作公网多用户系统使用。账号模式已实现并在隔离测试中验证，但尚未接入组织 SSO/MFA、组织租户体系、HTTPS 网关、分布式队列/高可用。
尚无 OCR、复杂表格专用解析、文件解析进程沙箱、加密备份、完整告警平台和业务规模压测。
MiniLM、英文查询改写、FTS5 和方法片段提示需要用真实授权论文构建评测集，评估召回、引用正确性、拒答和比较完整性。
检索覆盖不是事实置信度，Prompt 约束也不等于彻底消除文档提示注入风险。
上述能力属于后续生产验收，不用合成样本通过来代替。

参考：[Chroma metadata filtering](https://docs.trychroma.com/docs/querying-collections/metadata-filtering)、
[Python PBKDF2](https://docs.python.org/3/library/hashlib.html#hashlib.pbkdf2_hmac)。
