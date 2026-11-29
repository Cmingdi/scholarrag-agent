"""Build Chinese delivery notes from recorded results; never calls a model."""
import json
import subprocess
import hashlib
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def read(name):return json.loads((ROOT/'logs'/name).read_text(encoding='utf-8'))
def write(name,text):(ROOT/name).write_text(text.strip()+'\n',encoding='utf-8')

def main():
    real=read('scholar-real.json');evaluation=read('scholar-evaluation.json');units=read('scholar-units.json');integration=read('scholar-integration.json')
    assert real['status']==integration['status']==evaluation['status']=='PASS'
    assert real['approved_invocations']=={'deepseek':12,'qwen':3}
    write('FEATURE_MATRIX.md','''# ScholarRAG-Agent 功能验收矩阵
版本：0.4.0；日期：2026-11-05。已开发不等于所有场景验收完成。真实 API 仅在合成文献上验收。

| 功能 | 已开发 | 单元/局部检查 | 集成测试 | 真实 API | 尚未完成与风险 |
|---|---|---|---|---|---|
| 会话新建、切换、重命名、归档恢复、持久化 | 是 | 状态/长历史通过 | 通过，含独立进程重启 | 合成会话通过 | 删除采用可恢复归档；无全量历史永久上下文 |
| 连续问答、论文顺序、指代澄清 | 是 | 顺序/歧义通过 | 通过 | 三论文追问通过 | 规则化指代，复杂自然语言仍可能需澄清 |
| 流式事件、取消、重新生成 | 是 | 类型检查通过 | SSE/增量/取消通过 | 生成及再生成通过 | 前端轮询事件，非直接SSE消费；取消不能追回已计费请求 |
| 证据定位、失效检测、引用关联 | 是 | 真/伪片段通过 | 删除后失效及访问隔离通过 | 引用输出通过 | 无逐字PDF高亮；定位正确不代表语义正确 |
| 模型语义核验、人工复核 | 是 | 结构校验 | 通过 | 严格JSON映射通过 | 无人工金标准支持率；模型自检不是人工审核 |
| 结构化矩阵及编辑 | 是 | 结构检查 | 编辑/版本冲突通过 | 三论文矩阵通过 | 自动字段以原文摘录和未知为主，复杂数值结构化提取待完善 |
| 综述质量约束与图文草稿 | 是 | 引用约束 | 通过 | 三论文图文综述通过 | 叙述性草稿；不能宣称系统综述或领域级研究空白 |
| 自动图表发现、预览、裁剪修正 | 是 | Caption规则通过 | 合成Fig3通过 | 三张合成图解读通过 | 启发式候选需核对，复杂多子图/扫描件/OCR待完善 |
| 全库图表文本/元数据检索 | 是 | 图号边界通过 | 缺失图号拒绝通过 | Figure3检索后解读通过 | 没有图像Embedding；不是视觉向量检索 |
| 向量基线、混合检索、图文融合 | 是 | 排序指标通过 | 通过 | 部分融合生成通过 | 仅词项重排，无神经Reranker；融合排序未全面优于基线 |
| 元数据与个人文献集合 | 是 | DOI等校验 | 通过 | 非模型功能 | 缺失信息不补造；高级筛选/批量修正可继续加强 |
| LangGraph单工作流及恢复 | 是 | 类型检查 | 确认/超时/失败/恢复通过 | 待确认任务重启恢复通过 | 无分布式调度/高可用；恢复重试可能再次计费 |
| Markdown/JSON/CSV/Word导出 | 是 | CSV公式防护 | 四格式通过 | 真实输出导出通过 | Word仅文件可打开验证，未做出版级渲染验收 |
| 权限、知识库与会话隔离 | 是 | ACL检查 | 跨用户/集合通过 | 跨用户通过 | 无SSO/专业渗透测试/生产安全认证 |
| 评测模块与用量追踪 | 是 | 公式通过 | 固定检索集通过 | 生成usage记录通过 | 人工质量、真实账单、全供应商费用未完整测量 |
| Docker Compose、PyCharm | 是 | Compose静态检查 | 本机Python运行通过 | 不适用 | 本机无Docker，未构建/容器运行验收 |

证据见 TEST_REPORT.md、EVALUATION_REPORT.md。总体达到本地可运行科研工作台，未达到整份需求所包含的所有生产级能力完全验收状态。
''')
    write('ARCHITECTURE.md','''# 架构与运行边界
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
''')
    write('EVIDENCE_SCHEMA.md','''# 统一证据与真实性模型
`scholar_evidence`每行：evidence_id（E+内容摘要）、paper_id、page_number（PDF物理页，1起）、source_text、evidence_type、figure_or_table_id、extraction_method、content_hash、document_hash、location_status、created。
类型包括text、figure相关证据、visual_interpretation等；以实际返回modality为准。证据ID绑定文档版本/页码/内容/图号；删除或重建后重新检查有效性。

论断分离存储：scholar_claims(claim_id,message_id,claim_text,claim_kind,created)；scholar_claim_links(claim_id,evidence_id,support_status,reviewer,reason,checks)。一条论断可有多证据，一条证据可支持多论断。不是将claim_id强行嵌入不可复用证据行。

来源定位状态：located / unverified / stale。located仅表示原始文档/页码/片段可定位，绝不代表研究结论真实。文本必须匹配原切块；图表检查原始文档与活动图表版本。
语义状态：支持、部分支持、冲突、证据不足、无法判断。默认无法判断；程序仅标记数值未找到、因果措辞等风险，不自动证明蕴含。
模型核验返回结构化JSON并映射预期ID；无效/缺失项保留无法判断。scholar_assessments保留模型原始结果，reviewer区分模型与人工；人工标注不被模型覆盖。

图表记录包含F开头id、paper_id、page、label、kind、caption、related_text、bbox、method、status、revision、active。bbox是PDF坐标候选区域，需核对。人工裁剪产生新版本，退休旧ID，旧引用可识别失效。
视觉观察按owner_id隔离；其自然语言输出并非原图中数值的自动真值。矩阵存字段JSON、证据ID、revision和status，修改使用乐观锁。

查看路径：科研Agent回答 → 来源/论断展开 → 原文与页码 → PDF页/图表裁剪。引用验证接口在/research/scholar/evidence/{id}；必须拥有会话和知识库访问权限。
''')
    rows=[]
    for name,items in evaluation['metrics'].items():
        m=items['3'];rows.append(f"| {name} | {m['recall']:.4f} | {m['mrr']:.4f} | {m['ndcg']:.4f} | {items['5']['recall']:.4f} |")
    write('EVALUATION_REPORT.md','''# 可复现评测报告
日期：2026-11-05。原始结果：logs/scholar-evaluation.json；固定输入、页级相关性、排名和耗时都在JSON及对应test_root中。
独立合成3篇论文、6条固定查询、3种模式共18次排序。检索评测不调用外部模型。执行：`.venv\\Scripts\\python.exe scripts/evaluate_scholar.py`。

| 模式 | Recall@3 | MRR@3 | nDCG@3 | Recall@5 |
|---|---:|---:|---:|---:|
'''+ '\n'.join(rows)+f'''

结论：此小合成集上图文融合前排排序较弱，不能宣称提升；保留向量基线和策略切换。图文融合指图注/元数据/已授权视觉观察，不是图像向量模型。后续需扩大盲测集、调整融合权重与候选去重，再验收。
暖态本地检索P50={evaluation['latency_seconds']['p50']:.6f}s，P95={evaluation['latency_seconds']['p95']:.6f}s；这不是端到端模型延迟或生产并发指标。

真实调用只使用合成论文/图表，DeepSeek12次、Qwen-VL3次，达到授权上限停止。10条生成trace均含供应商usage；语义复核和视觉调用费用未统一完整计量。实际账单未读取，不能报告虚构费用。
3张合成图观察均包含20/40/60标签；这是标签存在性检查，不是人工评判的读图准确率。

尚未测量：真实论文集的Recall、语义支持率、无依据论断率、数值错误率、人工综述评分、真实图表解释准确率、总体指代准确率、生产负载P95、真实费用及统计显著性。评测模块已提供基础公式/记录入口，这些指标仍需带金标准数据和人工复核后计算。不能用Mock通过率替代上述质量指标。
''')
    write('TEST_REPORT.md',f'''# 测试与验收报告
日期：2026-11-05；最终可用结果以logs中的JSON及日志为准。

| 检查 | 实际结果 | 证据 |
|---|---|---|
| 单元测试 | {units['tests']}项，0失败/错误，0真实调用 | logs/scholar-units.json/.log |
| 本地集成 | PASS，{len(integration['results'])}组场景，Mock LLM+真实PDF/Embedding/Chroma | logs/scholar-integration.json/.log |
| 旧功能回归 | PASS | logs/scholar-legacy-regression.log |
| Streamlit导航、澄清、取消 | PASS，10工作区，0真实调用 | logs/scholar-ui.json/.log；scholar-legacy-ui.log |
| 独立Windows进程重启 | PASS，会话和待澄清checkpoint恢复 | logs/scholar-process-restart.json/.log |
| 真实DeepSeek/Qwen | PASS（修复后续验）12/3次 | logs/scholar-real.json；scholar-real-completion.log |
| 固定检索评测 | PASS（完成测量，不等于提升） | logs/scholar-evaluation.json |
| mypy | 7核心文件通过（follow-imports=skip，不检查第三方源码） | logs/scholar-typecheck.log |
| Ruff F/compile/pip check | 最终检查见scholar-final-checks.log | logs/scholar-final-checks.log |
| Docker | 静态配置检查通过，未运行 | 本机无Docker |

## 完整连续任务
真实合成三论文上传和本地索引→主要结论→第二篇与第一篇比较→指代澄清→自动Figure3候选→确认发送Qwen→第三篇追问→跨论文矩阵→含个人视觉观察的综述→Markdown/JSON/CSV/Word→会话/待确认状态重载。已执行。来源可返回原文/页码，跨用户访问拒绝。
真实模型语义复核首次测试出现JSON无法映射的断言失败，原始失败保留于logs/scholar-real.log；修复预期ID及安全降级后，在剩余授权调用内复验通过，不隐瞒初始失败。

Mock集成另外覆盖：缺失Figure99拒绝、模糊指代、中断恢复、图像拒绝发送、生成期间取消、供应商错误分类、版本冲突、重生成、来源删除后失效/隐藏原文、会话/文献集合隔离。长历史45轮预算打包在单元测试覆盖；不是45轮真实LLM对话。
独立进程重启用18081测试端口，两次不同Uvicorn进程，未操作生产端口。Word用python-docx打开验证，未做视觉排版评审。

## 复现命令（项目根目录）
```powershell
.\\.venv\\Scripts\\python.exe scripts/test_scholar_units.py
.\\.venv\\Scripts\\python.exe scripts/check_scholar.py
.\\.venv\\Scripts\\python.exe scripts/check_research_upgrade.py
.\\.venv\\Scripts\\python.exe scripts/check_scholar_process_restart.py
.\\.venv\\Scripts\\python.exe scripts/evaluate_scholar.py
```
默认check_scholar不调用真实模型。不要再次执行--real或finish_scholar_real.py：本轮收费测试预算已经用完，重跑需要新授权。UI脚本依赖专用测试账号，交付时账号已停用，需由管理员重新准备测试身份。

最终重启后：本机/docs、Streamlit健康接口、公网入口均HTTP200，见logs/scholar-final-health.json；该检查只证明当前服务可访问，功能证据在上表。实际浏览器图表库截图：logs/scholar-final-ui.jpg。
未验收：私人论文大规模质量、生产压测、SSO、复杂版面/OCR全覆盖、容器运行。合成测试不能代替上述验收。
''')
    write('USER_GUIDE.md','''# ScholarRAG-Agent 使用指南
## 启动
PyCharm打开 `E:\\AI-Projects\\rag-bot-fastapi`，解释器选择 `.venv\\Scripts\\python.exe`。运行Python类型的 **RAG - All Services**；若配置列表未刷新，右键根目录run_services.py → Run，同样启动前后端。Working Directory必须为项目根目录；单独前/后端运行项仍保留。
命令行：`.\\.venv\\Scripts\\python.exe run_services.py`。先停止旧的PyCharm运行再启动，避免8000/8501冲突。后台托管实例可用同一命令加 `--stop`，仅停止本项目记录的进程。
本地前端 http://127.0.0.1:8501/ ，API文档 http://127.0.0.1:8000/docs 。公网试用：https://example.invalid/ ，仅电脑、服务和隧道持续运行时有效；临时隧道重启后可能换地址。

## 连续科研问答
1. 登录，在“文档库”上传PDF，等待索引就绪。侧栏选择正确知识库。
2. 进入“科研Agent”，按希望的顺序选择论文。选择顺序决定第一/第二/第三篇；保存的会话文献范围固定，需要改范围请新建会话。
3. 提问“三篇论文的主要结论是什么？”，继续问“第二篇为什么与第一篇不同？”“它的Figure 3能支持结论吗？”。指代不明确时按提示选论文或补充问题。
4. 读图任务会先展示候选图，核对页码、区域和图号后确认发送。拒绝发送也可继续文字取证。每轮最多3张新图，调用可能按量计费。
5. 结果下查看原文证据、页码、图表、论断核验与执行轨迹；“支持”若由模型给出，只是模型判断，可另做人工复核。
6. 可以取消、重新生成；新建/切换/重命名/归档/恢复会话。关闭重开后选择原会话继续。恢复失败任务会提示重试，重试可能重复费用。

## 图表库、矩阵和综述
“图表库与检索”可直接搜Figure 3、图注词或主题，无需逐篇点页码。显示候选裁剪，复杂图请人工修正；这里是图注/正文/元数据检索，不是视觉Embedding。
“证据矩阵”可查看并编辑源文摘录、样本/方法/结果等字段与证据；未知字段需要查原文，禁止自行补造。版本冲突请刷新后重试。
在科研Agent选择“综述”，或明确要求“生成当前三篇的综述草稿”，可以勾选主动寻找未解读图表。确认后图文观察参与综合。当前集合内的缺口不代表整个领域空白；导出用于继续审核的草稿。
会话导出支持Markdown、JSON、CSV和Word；证据矩阵也支持CSV/JSON。Word当前适合内容交接，复杂表格排版需后续编辑。

## 配置与维护
`.env.example`是模板，真实密钥只放忽略的.env。DeepSeek与百炼分别配置，不通用。Qwen失败先核查所属地域、compatible-mode地址、模型权限及额度；不关闭TLS验证。
原始模型trace保存在本地数据库，包含所用原文；不要把数据库、.env、PRIVATE_ACCESS.txt或私人PDF上传仓库。管理员通过成员与审计分配文献权限；试用访客也可能消耗现有模型额度。
完整备份先停止服务，复制整个data/research（含两个SQLite及其相关文件、向量和PDF）；不要只备份catalog.sqlite3就声称能恢复待确认任务。
若端口占用，停止本项目旧运行项；不要随意结束不明进程。无图表候选可重新扫描/手动裁剪，扫描版PDF尚无完整OCR保证。基线/混合/融合可切换，目前融合在小测试集上并未全面优于基线。

## 当前运行限制
单会话20篇、综述8篇、每轮3张新图、任务300秒、全局2并行；文本上下文按预算截取但历史落盘。不能承诺无限精确记忆。生产部署参考ARCHITECTURE.md、compose.yaml；容器尚未在本机运行验收。
''')
    baseline=ROOT/'logs/scholar-baseline-20261105-110958.zip'
    current=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard'],cwd=ROOT,text=True).splitlines()
    with zipfile.ZipFile(baseline) as archive:
        prior={i.filename:hashlib.sha256(archive.read(i)).hexdigest() for i in archive.infolist() if not i.is_dir()}
    changed=[]
    for name in current:
        path=ROOT/name
        if path.is_file():
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            if prior.get(name)!=digest:changed.append({'path':name,'change':'modified' if name in prior else 'added'})
    (ROOT/'logs/scholar-change-manifest.json').write_text(json.dumps(changed,ensure_ascii=False,indent=2),encoding='utf-8')
    write('DEVELOPMENT_REPORT.md','''# 开发交付报告
日期：2026-11-05；版本0.4.0。项目已在本机及原公网试用入口运行。核心科研闭环通过合成真实模型验收；不宣称整份企业级需求所有细项全部完成。
独立分支feature/scholarrag-agent-20261105；未提交或推送远程。开发前目录已有修改，已保留基线ZIP和catalog备份，位于忽略的logs目录。没有删除私人文档或做破坏性迁移。

## 实际完成
新增会话持久化与有预算的连续研究状态、确定性指代澄清、流式事件/取消/再生成、证据定位/失效处理/模型与人工分离核验、可编辑证据矩阵、图表自动候选和目录检索、确认式Qwen图表观察、图文综述、单一LangGraph持久工作流、四格式导出、隔离与可复现评测。前端整合为10工作区，保留旧阅读入口。
修复SQLite saver与aiosqlite0.22.1兼容问题（固定0.21.0）、中文图号边界、缺失图号误召回、模型复核JSON映射、非管理员知识库所有者列表、PyMuPDF原生并发调用及旧引用失效显示。

## 依赖
项目专属Python3.12虚拟环境。新增LangGraph0.6.11、langgraph-checkpoint-sqlite3.0.1、aiosqlite0.21.0、python-docx1.2.0；开发检查ruff0.14.4、mypy1.18.2。完整依赖见requirements-lock.txt；安装/检查未覆盖其他Python环境。

## 文件
主要新增server/core/scholar_{store,agent,figures,matrix,eval}.py、pdf_runtime.py、server/api/scholar_routes.py、client/components/scholar_workbench.py，以及评测/验收脚本、Dockerfile/compose.yaml和七份文档。
主要修改main.py、research_index.py/research_vision.py/research_store.py、research_routes.py、llm_chain_factory.py、research_workbench.py、依赖模板。与开发前ZIP比较的完整路径清单见logs/scholar-change-manifest.json（包含交付生成脚本）。Git中还有部署阶段已有的修改，不能全部归为本轮新增。

## 验证与遗留
11项单元测试、Mock集成、旧功能回归、前端和独立进程重启通过；DeepSeek12/Qwen3次合成真实验收通过，达到本轮授权上限后停止自动真实调用。完整命令与原始证据见TEST_REPORT.md。
独立小样本检索评测未证明融合优于基线，负向结果保留。图表候选是启发式，自动矩阵仍以摘录为主，无视觉Embedding/神经重排/完整OCR/生产HA/SSO/人工质量金标准。Docker仅静态检查，Word未做出版级视觉验收。
后续优先级：真实公开论文盲测与人工标签→融合排序/元数据结构化→复杂图表版面与OCR→生产负载与安全验收。收费真实评测或私人论文外发须重新授权。
''')
    for name in ('README.md','LOCAL_SETUP_GUIDE.md','DEPLOYMENT_REPORT.md','RESEARCH_V3_GUIDE.md'):
        p=ROOT/name;text=p.read_text(encoding='utf-8-sig');marker='<!-- SCHOLAR-DELIVERY -->'
        if marker not in text:p.write_text(marker+'\n> 2026-11-05：当前已升级至 ScholarRAG-Agent 0.4.0。请先阅读 [使用指南](USER_GUIDE.md)、[功能验收矩阵](FEATURE_MATRIX.md)、[测试报告](TEST_REPORT.md) 与 [评测报告](EVALUATION_REPORT.md)。以下历史说明保留供参考。\n\n'+text,encoding='utf-8')
    print('Seven Chinese delivery documents generated; no model calls.')

if __name__=='__main__':main()
