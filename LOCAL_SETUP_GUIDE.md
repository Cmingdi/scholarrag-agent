<!-- SCHOLAR-DELIVERY -->
> 2026-11-05：当前已升级至 ScholarRAG-Agent 0.4.0。请先阅读 [使用指南](USER_GUIDE.md)、[功能验收矩阵](FEATURE_MATRIX.md)、[测试报告](TEST_REPORT.md) 与 [评测报告](EVALUATION_REPORT.md)。以下历史说明保留供参考。

# Windows 本地部署与使用指南（研证工作台）

> 2026-11-05 更新了六个工作区、综述写作与Qwen-VL指定页解读。最新操作与边界见 [RESEARCH_V3_GUIDE.md](RESEARCH_V3_GUIDE.md)，下文旧标签名称对应新版侧栏工作区。

> 当前入口已升级为“研证 · 论文证据工作台”。原部署过程与旧接口测试保留在 DEPLOYMENT_REPORT.md，新增功能与验收见 RESEARCH_UPGRADE_REPORT.md。

> 公网试用准备已将本机 `.env` 切换为 accounts 模式，打开网页需登录。随机管理员凭据仅保存在被 Git 忽略的 `PRIVATE_ACCESS.txt`，勿分享管理员账号。隧道使用与关闭见 `PUBLIC_TRIAL_GUIDE.md`。

## 1. 启动与停止

项目目录：`.`。
解释器：`.\.venv\Scripts\python.exe`。

PyCharm 打开项目，选择 **Python 类型 `RAG - All Services`**，点击 Run。
它运行根目录 `run_services.py`，同时启动 FastAPI 与 Streamlit。
独立调试项为 `RAG - Backend`、`RAG - Frontend`；另保留 `RAG - Compound Services`，推荐使用 Python 启动器。

命令行启动：

```powershell
Set-Location .
.\.venv\Scripts\python.exe .\run_services.py
```

停止：在 PyCharm 停止该运行项，或在上述控制台按 Ctrl+C。
若服务由升级过程在后台启动，可以运行：

```powershell
.\.venv\Scripts\python.exe .\run_services.py --stop
```

停止命令会检查项目 PID 记录和进程命令行，只终止匹配本项目启动器的进程树。
不要重复启动不同入口占用同一端口。首次冷启动需等待依赖加载；以健康接口返回为准。

- 前端：http://127.0.0.1:8501
- API 文档：http://127.0.0.1:8000/docs
- 健康检查：http://127.0.0.1:8000/health

## 2. 环境与安装

Windows 11 x64、PowerShell 7.6.5、Python 3.12.14、PyCharm 2026.2.4。
基础 Python 复用已有 Codex runtime，位于 C 盘；项目虚拟环境、依赖、模型和数据在 E 盘。
如果基础 Python 被卸载，需要用另一个 Python 3.12 重建 `.venv`，不要覆盖其他环境。

主要版本：LangChain 0.3.27、ChromaDB 1.5.9、FastAPI 0.116.1、Streamlit 1.50.0、
Sentence Transformers 5.1.2、PyTorch 2.8.0、PyMuPDF 1.26.5。
系统 Microsoft Visual C++ x64 运行库已更新到 14.51.36247；安装程序返回 3010，建议方便时重启 Windows。

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
.\.venv\Scripts\python.exe -m pip check
```

没有完整 lock 时使用 `requirements.txt`；验收工具还需 `requirements-dev.txt`。
直接依赖固定版本，不需要盲目升级全部包。

## 3. API Key

根目录 `.env` 已配置本次提供的 DeepSeek Key，实际值不写入文档。
模板为 `.env.example`，`.env` 已被 Git 忽略。

```dotenv
DEEPSEEK_API_KEY=填写你自己的密钥
GROQ_API_KEY=
GOOGLE_API_KEY=
API_URL=http://127.0.0.1:8000
RAG_AUTH_MODE=local
```

[DeepSeek 官方密钥平台](https://platform.deepseek.com/api_keys)。
使用 `deepseek-flash` 或 `deepseek-v4-pro`。Groq/Gemini 保留为可选回答模型。
新工作台的所有论文索引统一使用本地 MiniLM，切换回答模型无需重复入库。
修改 `.env` 后重启服务；已有同名进程环境变量优先。

## 4. 上传、管理与指定论文聊天

1. 左侧创建自己的知识库，例如“神经退行性疾病论文”，并选择它。
2. 打开“文档管理”，上传 1–10 篇 PDF，点击“上传并后台入库”。单文件上限 50MB、批次上限 200MB。
3. 点击“刷新文档和入库进度”，等待状态变为“可阅读”。队列、处理中、失败及错误原因会明确显示。
4. 回到“证据阅读”，选择“指定论文”，勾选一篇或多篇。
5. 选择阅读方式并提问。回答默认中文，下面可展开来源片段、文件版本及物理页码，点击查看原文页面。

三种方式：

指定范围最多 20 篇；单实例全库模式上限 2000 篇。全库问答只取相关片段，不代表逐篇完整阅读。

- **证据问答**：围绕所选论文提问，可连续追问“具体一点”“用中文回答”。
- **研究设计拆解**：加强主体队列、招募、纳入排除、训练拆分与外部验证等方法证据检索。
- **论文证据对照**：选择 2–6 篇论文，分别检索每篇，按研究维度生成有引用的对照表。

“本次取证记录”展示独立问题、英文检索改写、每篇取回和引用的片段数量、耗时。
这些数量是覆盖统计，不是正确率或置信度。模型给出的引用标号会校验是否存在，但仍需核对原文是否支持结论。
“仅检索，不调用大模型”可先查看原文证据，避免不必要的模型调用。

切换知识库、论文范围或模式会新建会话，避免串文档。原会话可以在“历史会话”恢复。
若来源文档被删除或替换，其历史答案会隐藏；旧范围不能继续悄悄检索其他资料。

内置“合成示例｜研究设计对照”只含测试论文，不代表真实医学研究，可用来练习：
“比较两篇的主体队列人数、招募地点与验证方式”。请为真实论文另建知识库。

## 5. 去重、版本、删除与恢复

- 同一库中内容哈希一致：不重复入库。
- 同一文件名但内容不同：生成新版本；新版本成功前，旧版仍可阅读。
- 新版本成功后旧版变为“历史版本”，默认检索排除旧版。
- “移入回收站”立即排除检索，原 PDF 留在本地；可点击“重新入库 / 恢复”。
- 恢复历史旧版时，若已有更高版本就绪，它仍为历史版本，不会覆盖新版本。
- 回收站是逻辑删除，不是合规意义上的永久擦除。当前没有永久清理操作。

## 6. 数据位置与旧版迁移

- `data/research/catalog.sqlite3`：文档目录、账号/权限、任务、文本块、会话与操作审计。
- `data/research/pdfs/<文档ID>.pdf`：保留的原 PDF，包括历史版本和回收站文件。
- `data/research/chroma`：新工作台向量索引。
- `data/models/all-MiniLM-L12-v2`：本地 Embedding 模型，下载提交保存在 download-complete.json。
- `data/*_vector_store`：旧版索引，保留且不自动混入新库。
- `logs/before-research-upgrade.zip`：升级前源码备份，不含 `.env` 或运行数据。

原系统上传后删除原 PDF，且索引文件名是临时 UUID，无法可靠恢复原文件名和原始 PDF。
因此旧索引不能假装已经完整迁移；请重新上传原论文，才能建立可预览、可选篇的文档档案。
若当前旧浏览器会话仍持有上传字节，新界面会先在 `data/legacy-upload-recovery` 做本地恢复副本；不调用云模型。

数据库中的会话保留问题和答案，审计只保存操作、对象与数量等元数据。
原 PDF 不作为文件上传模型平台；问答时问题、必要历史（用于改写）和检索片段会发送给所选模型服务。
项目进程禁用 LangSmith tracing、Chroma/HuggingFace 遥测，启动项禁用 Streamlit 使用统计。

## 7. 账号与权限模式

默认 `RAG_AUTH_MODE=local`：仅允许回环地址，本机用户以本地管理员使用。此模式不能用于公网或多人安全隔离部署。

账号模式示例：

```dotenv
RAG_AUTH_MODE=accounts
RAG_ADMIN_USERNAME=admin
RAG_ADMIN_PASSWORD=首次启动设置至少12字符的强密码
RAG_ALLOWED_HOSTS=127.0.0.1,localhost,::1
```

首次账号模式启动会创建管理员；已有管理员时不会按环境变量重置密码。
在登录页登录后，可在“访问与审计”创建用户、停用账号、授权或撤销知识库成员。

- 系统管理员：管理账号与所有知识库。
- editor：可创建自己的知识库；对其他知识库仍需授权。
- viewer：只读，需要知识库成员授权；不可上传、删除或重新索引。
- 知识库所有者：可管理该库的 editor/viewer 成员。
- 会话仅本人可读取；知识库权限撤销后，文档、检索与会话接口都会拒绝访问。

登录令牌 8 小时过期，仅哈希保存在数据库；密码用 PBKDF2-HMAC-SHA256、随机盐和 600000 次迭代保存。
登录失败限流持久化到数据库；单用户问答每分钟上限 12 次，全局模型调用并发上限 2。
账号模式关闭旧版无隔离的上传/检索/chat 接口，使用 `/research` API。
团队接入前还需 HTTPS、可信反向代理与正确的允许 Host；不要直接暴露当前本机开发服务。

## 8. 本地备份与恢复

备份包含目录数据库、账号权限、会话及所有保留 PDF，不包含 API Key、模型权重或可重建向量库。
备份中含敏感资料及密码哈希，请保存在受控目录；当前 ZIP 不加密，清单哈希用于检错，不是数字签名。

```powershell
.\.venv\Scripts\python.exe scripts/research_backup.py backup --output data/backups/research-20261104.zip
.\.venv\Scripts\python.exe scripts/research_backup.py restore --archive data/backups/research-20261104.zip --destination data/research-restored
```

只恢复自己可信的备份。恢复目标必须是尚不存在的新目录，不会覆盖当前库。
恢复后全部登录令牌失效，待重建文档进入队列。停止服务，在 `.env` 中设：

```dotenv
RAG_RESEARCH_DATA=./data/research-restored
```

重启后自动重新生成向量；原路径不删除。删除该变量并重启可回到原库。

## 9. 开发与验收

核心代码：

- `server/core/research_store.py`：SQLite 目录、FTS5、范围及会话。
- `server/core/research_auth.py`：账号、令牌、角色和登录限流。
- `server/core/research_index.py`：后台入库、恢复与混合检索。
- `server/core/research_chat.py`：跨语言追问改写、按篇取证、中文引用与记录。
- `server/api/research_routes.py`：受权限约束的 API。
- `client/components/research_workbench.py`：工作台界面。

```powershell
.\.venv\Scripts\python.exe -m pip check
.\.venv\Scripts\python.exe -m compileall -q server client scripts run_services.py
.\.venv\Scripts\python.exe scripts/check_research_upgrade.py --real
.\.venv\Scripts\python.exe scripts/check_research_recovery.py
.\.venv\Scripts\python.exe scripts/check_research_frontend.py
```

`--real` 使用当前配置的真实 DeepSeek API，只发送脚本生成的合成论文；会消耗现有 API 配额。
测试数据库全部放在 `data/research-tests`，不会读写真实知识库。
原 `check_frontend.py` 等脚本验证旧 UI，升级后不作为工作台验收入口。

## 10. 已知边界

这是已完成本机功能验收的单实例企业化基础版，不等同于完成正式企业生产验收。
尚未接入 SSO/MFA、组织租户体系、分布式队列/高可用、文件解析进程沙箱、加密备份、完整监控告警、OCR及复杂表格专用解析。
默认 MiniLM 主要适合英文；通过英文检索改写与中英关键词检索改善论文场景，但未声称通过真实业务评测。
复杂多栏论文仍可能解析顺序不佳；请通过页码预览核对。没有可提取文字的扫描 PDF 会明确失败，不会伪造入库成功。
正式上线需补充真实论文评测集、负载/安全测试、数据保留策略及组织接入验收。
