"""Evidence-backed delivery reports. Does not run models or overwrite v040 results."""
import json
import subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
def read(name):return json.loads((ROOT/'logs'/name).read_text(encoding='utf-8'))
def write(name,value):(ROOT/name).write_text(value.strip()+'\n',encoding='utf-8')


def main():
    original=read('v050-original-evaluation.json');replay=read('v050-reproduced-evaluation.json');diagnostic=read('v050-retrieval-diagnostic.json')
    units=read('v050-unit.json');integration=read('v050-quality-integration.json');public=read('v050-public-smoke.json');neural=read('v050-neural-smoke.json');ui=read('v050-ui.json')
    assert original['metrics']==replay['metrics'],'Old benchmark changed during reproduction'
    assert all(item['status']=='PASS' for item in (diagnostic,integration,public,neural,ui))
    assert units['failures']==units['errors']==0
    manifest=json.loads((ROOT/'data/evaluation/v050-public/manifest.json').read_text(encoding='utf-8'))
    metrics='\n'.join(f"| {key} | {value['recall']:.4f} | {value['mrr']:.4f} | {value['ndcg']:.4f} |" for key,value in diagnostic['metrics'].items())
    write('RETRIEVAL_ERROR_ANALYSIS.md','''# 检索错误分析与修复（0.5.0）
日期：2026-11-05。先复核FEATURE_MATRIX、TEST_REPORT、EVALUATION_REPORT及原始JSON，并在修改前复跑原实验。原始结果保存于logs/v050-original-evaluation.json，复现保存于logs/v050-reproduced-evaluation.json，聚合指标完全一致。

## 已确认问题
1. **分数**：原代码已使用RRF，没有直接相加BM25与向量距离；两者原始值不可当作同一量纲概率。问题在于候选和融合层级，不应把不存在的分数相加错误写成已发现问题。
2. **查询污染**：Agent把所有多论文任务当compare，并附加participants/cohort/results/limitations；普通事实查询被无关词干扰。现在仅明确比较任务做覆盖保留，方法扩展只在方法查询触发。
3. **重复与层级**：先按块RRF截断，再按页与图注再融合；同一页的文本/图表可能二次加分。现在按“文档+物理页+规范文本摘要”去重，在来源内去重后计排名，最终按页限制重复。不同论文相同文字不跨文档合并。
4. **图表挤占**：旧图表页与文本同权二次RRF，导致图注弱命中的页面升位。现在图注/个人视觉观察作为补充证据，不再反向提升正文页面得分，正文名额保留。读图任务仍明确检索图表并请求授权。
5. **精确约束**：文件名、DOI、PDF页码、Figure/Table编号改为范围约束；缺失图号/页码返回空，不悄悄返回其他图。Figure3与3b区分。DOI依赖已提取或人工修正的元数据，缺失不猜。
6. **过早截断**：向量/词项候选各64，去重/可选重排/页多样性后选12；单页最多2个块。原始Baseline保留原向量Top10，无查询路由，便于对照。新策略没有将文档级分数当段落相关度。

## 配置与解释
RAG_FUSION_STRATEGY=rrf（默认）或rank_sum（逆名次加权）；RAG_FUSION_WEIGHTS支持vector/lexical/exact的0–5权重，非法/全零安全回退。RRF固定k=60，默认等权；未对旧6问搜索最优权重。
可选择本地神经重排。模型cross-encoder/ms-marco-MiniLM-L6-v2（Apache2，官方固定提交233902d25c440f23af6f7d6e94d2946bac0bee0a）已下载到data/models，仅本地safetensors、禁用远程代码。模型主要面向英文，不能承诺中文跨语种能力。缺失或异常保留原排序并记录fallback。
解释信息包括路由、来源候选数、去重数量、各来源名次、融合分数、最终页码与重排状态；保存在所属任务事件/receipt，不打印原文到普通日志。免费API：POST /research/scholar/retrieval/inspect（仍需认证与知识库权限）。

## 诊断重放（仅旧6问，不是独立测试）
| 模式 | Recall@3 | MRR@3 | nDCG@3 |
|---|---:|---:|---:|
'''+metrics+'''

这组变化主要验证精确文件名/图号路由修复，不代表真实科研场景提升。没有据此更改默认权重。新增独立反例见test_v050_quality.py和check_v050_integration.py；原始基线/失败日志保留。
旧代码通过retrieve_v040与rollback-v040-20261105保留。旧六问复现：scripts/evaluate_scholar.py；新诊断：scripts/evaluate_v050.py。真实论文暂只验证本地工程链路，尚无人工金标准Recall/MRR。

主要剩余风险：英文MiniLM文本Embedding、中文到英文论文的跨语言检索；词项OR召回对长查询的泛词影响；64候选在大库的覆盖；图表复杂布局；神经重排的学术领域适配。需在冻结独立数据上验证，不能继续用旧六问调参并宣称泛化。
参考：[官方CrossEncoder接口](https://sbert.net/docs/package_reference/cross_encoder/model.html)、[模型卡与许可](https://huggingface.co/cross-encoder/ms-marco-MiniLM-L6-v2)。
''')
    papers='\n'.join(f"| {p['split']} | {p['title']} | {p['doi']} | CC BY，出版商XML明示 |" for p in manifest if p['status']=='downloaded')
    write('REAL_PAPER_EVALUATION_PLAN.md',f'''# 真实论文评测集：已准备内容与执行计划
日期：2026-11-05。当前实际规模**4篇公开方法/科研实践论文，2开发、2保留测试；15条开发候选问题；0条人工金标准**。未达到建议30–50篇/100–150问。没有编造人工标签或用模型自评分替代。

| 分区 | 标题 | DOI | 许可 |
|---|---|---|---|
{papers}

官方来源为PLOS Computational Biology；每篇manifest包含来源链接、许可原文、下载时间、PDF SHA256、XML和固定分区。虽然XML部分article-type写research-article，这些文献以方法/实践建议为主，不等于多疾病或实验数值研究的代表性样本。
数据目录：data/evaluation/v050-public。开发候选问题来自章节标题模板，expected_evidence为空、reviewer为空、label_status=pending_human_review。程序执行的是原文/索引/页码工程检查，不是人工验证语义相关性。
test两篇未入库、未计算检索排名；heldout-inventory.json固定其PDF摘要。开发和测试文献在下载脚本中先分开，公开开发检查只选择dev；测试集不得用于反复选权重。

## 本轮真实论文已验证
2篇开发论文上传本地隔离API、PDF解析/切块/本地Embedding/Chroma、图表扫描、文件名/页码/DOI约束、召回片段与原始PDF一致性、本地神经重排能运行。原始结果logs/v050-public-smoke.json含15条查询及来源页码。**没有调用DeepSeek/Qwen，没有验证问答或读图语义准确率。**

## 人工标注流程
1. 扩充到至少30篇许可明确、含实际方法与实验图表的研究论文；按DOI/论文家族分组划分开发/最终测试，避免同一研究版本泄漏。覆盖领域、人群、表格、多子图和阴性结果，不能仅采纳“十条规则”类文章。
2. 先冻结问题与PDF摘要，再标注事实、方法比较、数值/单位、图表定位、跨论文综合和连续指代六类；目标100–150问，跨论文问题同一分区，保存turn关系。
3. 两名实际研究者独立标注原文片段、物理页码、Figure/Table号和相关性0–3；分歧仲裁，记录真实reviewer、时间、理由。区分正文证据与视觉读数，不能自动生成human_reviewed。
4. scripts/validate_real_gold.py验证复核声明、版本、页码和原文一致性。程序无法证明填表者是人或其判断正确，仍依赖真实人工流程；当前运行结果ready=false，15条均待审。
5. 开发集选检索参数/Prompt；最终测试只在配置冻结后运行一次并保留失败。若查看测试后修复，需新留出集，旧测试转回归集。

## 指标和费用边界
人工金标准就绪后再计算Recall@K、MRR、nDCG、跨论文覆盖；对同一页不同块先定义相关性粒度。证据支持、数值错误、视觉准确、综述冲突/缺口、连续追问由标注者评分并保留分母/置信区间。
本轮这些真实质量指标均**尚未验证**。再次调用收费模型、上传私人论文或扩大收费评测须用户新授权；本轮无新增收费调用。

复现：prepare_real_papers.py（入站公开下载）、check_public_papers_v050.py（只测dev）、validate_real_gold.py（只报准备度）。最终test无自动评测入口，避免误把未审标签算成成绩。
''')
    write('EVIDENCE_QUALITY_REPORT.md','''# 证据与图表质量报告（0.5.0）
## 已实现
来源三层分离：文档/页码/原文定位；模型语义判断；用户人工复核。新增证据内容摘要检查及逐页PDF原文一致性复查（NFKC/空白标准化），不再只信索引数据库。生成前剔除未定位证据；失效来源保持stale并隐藏旧原文。
修复句号后[S1]导致论断丢失的边界问题。数值检查改进可识别20与120的差异，新增有限单位维度比较及换算（ms/s、mg/g等）；数值/单位不匹配仅提示需复核，不自动证明错误或语义蕴含。百分比与无单位小数不擅自视为相同终点。
新增未引用片段提示，仍属启发式，可能把说明性文字标为待审。人工复核可保存追加历史，不覆盖旧历史；来源未验证不能标为支持。模型辅助判断不会覆盖人工标签。无需收费API即可查看原文和填写人工标注。
结构化矩阵增加显式研究设计、样本量和指标数值的原文句子提取，附证据ID/页码；没有出现的值保持未知。跨论文质量项明确可比性未建立、设计描述不同待核对，不将不同数值自动认定矛盾。研究缺口始终限制在当前文献集合。

## 图表改进
图注可关联全文中对应Figure/Table引用段落；图号与页码约束硬匹配。增加本地子图候选接口与编辑区：嵌入图片交集、明确文字子图标签、手动坐标修正；矢量多子图不保证自动分割。旧裁剪修正仍产生新ID并使旧引用失效。
Qwen提示要求结构化类型、变量/单位、读数、趋势、不确定性和回答；读数区分direct/estimated/unreadable，unreadable数值必须为null。解析失败保留未结构化标记；明显违反拒答格式时不展示读数。原来的发送前确认、TLS验证、官方域名限制保持。

## 已测试与边界
新增单元覆盖单位换算/维度错误/百分比/数字子串、大小写单位保留、句号后引用、不可读值拒绝、没有JSON时不伪造结构。新集成覆盖PDF一致性、伪造片段、禁止将未核验来源标支持、删除/重建、人工标注历史和子图候选接口。
真实公开开发论文2篇的召回片段与PDF原文比对通过。**这只验证来源一致性，不验证结论支持率**。对图片无法用文本一致性证明读数正确；视觉结果仍是model_unreviewed。
本轮没有真实Qwen/DeepSeek调用，新视觉Prompt和结构化读图只经解析器及Mock回归；未获得真实复杂统计图语义验收。不能沿用0.4.0的3次真实视觉调用声称新Prompt已验证。
没有人工支持率、无依据论断率、数值错误率或专家评分。单位解析覆盖有限；医学单位/复合单位、单位大小写、跨句指代、表格列关系仍需人工核对。没有OCR/全自动复杂子图准确率保证。

证据：logs/v050-unit.json、v050-quality-integration.json、v050-public-smoke.json、v050-integration-final.log。初次新集成因句后引用遗漏失败的日志保留于v050-quality-integration.log，修复后最终通过。
''')
    write('MULTITURN_RELIABILITY_REPORT.md','''# 多轮可靠性报告（0.5.0）
## 已实现
文件名显式指定优先；“不是第二篇，是第三篇”“改为/更正为”采用纠正后的对象；失效current_paper_id不再继续猜测。多图模糊指代要求澄清；单图后续可携带已知Figure/Table号。
原始论文顺序、近期主题与用户意图摘要、证据/图号ID继续持久化。历史只辅助意图，原文重新取证；失效/未验证旧证据不进入生成。最近历史预算2400 tokens、意图摘要512 tokens、输入总预算约22000 tokens；不是无限精准记忆。
文献范围变更采用显式fork：保留主题、另建会话、重新确认论文顺序；不复制旧答案/证据/当前图号。旧会话不变。含失效文献的原会话会提示调整范围，不会静默缩小范围或跨集合串用。
原LangGraph checkpoint、重启后显式重试、流式事件、取消/再生成机制保留，没有新增Agent。

## 已测试
22项新增确定性测试含文件名覆盖旧指代、纠错、失效对象澄清、图号记忆；原11项含稳定顺序、歧义和45轮持久历史预算。新15项集成检查含范围fork顺序/旧范围不变、删除/重建后证据状态；原13组Mock集成包括连续追问、澄清、视觉确认、取消、失败及隔离。
独立Windows进程重启脚本再次通过，两次不同Uvicorn进程恢复会话和待澄清checkpoint（测试端口18081），0真实调用。前端实际AppTest验证神经选项、范围fork控件、新顺序及导航无异常。
这些并非固定五轮模板的重复调用，但仍以合成数据/规则反例为主；没有真实多轮语义正确率、复杂英文指代成功率或长期用户实验。

## 尚未验证与风险
自然语言指代是规则化解析，跨句多对象/省略/复合纠正仍可能歧义。当前摘要是有预算的意图记录，不是经过事实审核的完整会话摘要；人工可重新明确对象。范围切换通过新会话实现，不原地变更。
会话重启恢复通过不代表供应商支持幂等重试；恢复生成可能再次计费，界面继续要求确认。缺失已删除论文的研究事实无法恢复，应回到原PDF或重建索引。
本轮无收费模型调用，不能宣称0.5.0连续问答在真实模型/真实论文上完成语义验收。
''')
    write('SECURITY_REVIEW.md','''# 工程与安全复核（0.5.0）
日期：2026-11-05。此文件采用标准名称SECURITY_REVIEW.md。该复核不是渗透测试认证。

| 项目 | 结果 | 证据/风险 |
|---|---|---|
| API Key | 保留忽略的.env，未输出/提交 | 终检文本密钥扫描；模型/数据目录忽略 |
| 公网认证 | accounts模式，前端登录；后端loopback | 无登录API拒绝，旧无隔离接口关闭；无SSO |
| 用户/文献/会话隔离 | 原ACL保留，新inspect/fork/panels/history检查所有者与知识库权限 | 旧隔离回归+新范围测试 |
| 上传限制 | 解析前校验身份；传输总量210MB；单PDF50MB/批200MB、每批10件 | 声明超限413；chunked超过传输限制被解析器中止；头与扩展拒绝 |
| PDF处理 | 1500页/2000万字符等旧限制，原生操作专用单线程 | 不是恶意PDF进程沙箱；原生卡死无法强制中断 |
| 外发 | 视觉仍逐次确认，官方HTTPS白名单，不关闭TLS | 本轮自动测试不发送私人论文，不调用收费模型 |
| 本地神经模型 | 官方固定提交/safetensors，禁远程代码，本地加载 | 英文模型，仅局部推理/公开dev工程验证，不代表质量 |
| 日志 | 仅类别/ID；完整研究trace留本地受权限数据库 | 数据库/备份含敏感原文，必须保护，不应上传Git |
| 用量 | 生成、视觉、语义复核新增usage记录 | 无供应商usage时标unknown；失败/取消的最终账单可能未知，不是财务计费系统 |
| Docker | 提供非root、后端不映射公网、前端127.0.0.1、持久卷、健康检查 | 本机无Docker，只有静态检查；未构建/运行 |
| 恢复 | session与checkpoint持久化、显式恢复重试 | 单实例，非HA；备份需停服务复制整个研究数据目录 |

Content-Length以外的实际接收字节也受ASGI中间件约束；分块边界以小阈值ASGI单测验证，未传输真实210MB压力包。实际网关仍应配置传输/超时限制，应用不能抵抗所有连接耗尽攻击。认证早于multipart落盘，不代表有全面DDoS防护。
没有购买/安装Docker或改系统安全设置。镜像目前不内置本机模型，容器首次加载Embedding仍需可信下载或独立模型卷；本地可选Reranker需在容器显式挂载/配置，不能照搬Windows路径。Docker Compose不能直接宣称生产就绪。
高级安全、依赖漏洞扫描、并发压测、容灾/SSO/审计防篡改仍未验收。已有账号/隧道试用只适合受控小规模试用。
''')
    changes=subprocess.check_output(['git','diff','--name-only','rollback-v040-20261105'],cwd=ROOT,text=True).splitlines()
    additions=subprocess.check_output(['git','ls-files','--others','--exclude-standard'],cwd=ROOT,text=True).splitlines()
    (ROOT/'logs/v050-change-manifest.json').write_text(json.dumps(sorted(set(changes+additions)),ensure_ascii=False,indent=2),encoding='utf-8')
    write('V050_DELIVERY_REPORT.md',f'''# ScholarRAG-Agent 0.5.0 交付报告
日期：2026-11-05。重点为质量与稳定性，未增加页面或Agent。

## 回退与代码
新分支feature/scholarrag-quality-v050。开发前将既有可运行0.4.0保存为本地提交4bfe7ea及标签rollback-v040-20261105（保留之前用户已有修改，不只保存干净上游）。未推送。新增均为增量建表，无私人数据删除/破坏迁移。
回退代码可在停止服务后`git switch -c rollback-local rollback-v040-20261105`；请先保存后续未提交修改。代码回退不回滚用户数据，也不撤销.env的可选本地模型路径。完整数据备份另行保管。

## 实际实现与检查
| 内容 | 已实现 | 已测试 | 真实论文验证 | 待验证/授权 |
|---|---|---|---|---|
| 查询路由/去重/可配置融合/解释 | 是，保留Baseline与v040 | 旧实验复现、6精确路由反例 | 2篇公开dev工程链路 | 人工金标准检索质量未测 |
| 本地神经重排 | 官方固定模型，CPU本地运行 | 两段英文反例真实推理 | 公开dev查询实际运行 | 中文/学术效果未证实，非默认策略 |
| 原文/数值/单位/引用核验 | 是，模型/人工分离 | {units['tests']}项新单元、15项新集成 | 公开dev片段与PDF比对 | 语义支持率/专家审核缺失 |
| 指代纠正/图号记忆/范围fork | 是 | Mock多轮/独立重启/真实前端控件 | 未做真实论文语义连续对话 | 复杂指代仍需澄清 |
| 图表/综述结构 | 全文图注关联、子图候选、结构化视觉校验、显式研究事实 | 本地/Mock回归 | 部分本地扫描 | 新视觉Prompt没有真实Qwen测试 |
| 工程/安全 | 上传前认证/传输限制/标注历史/usage | 隔离和恢复回归、静态Compose | 不适用 | Docker未运行；非生产认证 |

## 测试证据
- 新单元{units['tests']}项，0失败；原单元11项，0失败。
- 新质量/安全集成{len(integration['checks'])}项通过；原13组Scholar Mock集成和旧研究功能回归通过。
- 公开论文实际4篇（2开发/2保留），开发候选{public['candidate_questions']}问，人工金标准0。不是30–50篇/100–150问的完整评测集。
- 独立进程重启、前端范围切换/神经选项、Ruff、mypy（8文件，跳过依赖源码）、compileall、pip check，详见logs/v050-*。
- 本轮新增收费API调用**0**；旧授权账本仍DeepSeek12/Qwen3。所有新版本语义效果均不借用0.4.0真实调用冒充验证。

旧6问诊断中新路由Recall@3=1.0000、MRR@3=0.9167，仅是已见样例修复证据；不宣称真实论文质量提升。原始结果和首次失败均保留。真实论文金标准准备度ready=false。

## 启动与使用
PyCharm解释器仍为`.venv/Scripts/python.exe`，运行Python配置 **RAG - All Services**（或run_services.py），不要重复启动占用8000/8501的实例。
前端 http://127.0.0.1:8501/ ，后端 http://127.0.0.1:8000/docs ，原临时隧道 https://example.invalid/ 。以最终logs/v050-live-health.json为当前状态证据。
默认“查询路由＋混合”；可切回“原始向量基线”，或选择可选本地神经重排。`.env`仅新增RAG_RERANKER_PATH=data/models/ms-marco-MiniLM-L6-v2，原API密钥未更改。
旧会话需更换/移除论文时，在会话管理选择新范围点击“以新范围继续研究”；旧会话保留，新会话重新编号/取证。图表编辑区可查看本地子图候选，人工核对再保存坐标；图像外发仍需逐次确认。

## 复现（免费）
```powershell
.\\.venv\\Scripts\\python.exe scripts/test_v050_quality.py
.\\.venv\\Scripts\\python.exe scripts/check_v050_integration.py
.\\.venv\\Scripts\\python.exe scripts/evaluate_scholar.py
.\\.venv\\Scripts\\python.exe scripts/evaluate_v050.py
.\\.venv\\Scripts\\python.exe scripts/check_public_papers_v050.py
.\\.venv\\Scripts\\python.exe scripts/validate_real_gold.py
```
UI测试会短暂启用受限合成账号，结束自动停用；不向第三方传数据。模型下载脚本只下载公开模型，本地推理不计外部API费用。
完整文件清单：logs/v050-change-manifest.json。核心新增scholar_retrieval.py、scholar_quality.py、scholar_study.py、upload_boundary.py及免费测试/数据准备脚本；改动Agent/证据/矩阵/视觉/路由/前端现有控件。

交付六份报告：RETRIEVAL_ERROR_ANALYSIS.md、REAL_PAPER_EVALUATION_PLAN.md、EVIDENCE_QUALITY_REPORT.md、MULTITURN_RELIABILITY_REPORT.md、SECURITY_REVIEW.md、本文件。0.4.0文档保留为历史记录。
''')
    for name in ('README.md','USER_GUIDE.md'):
        p=ROOT/name;old=p.read_text(encoding='utf-8');marker='<!-- V050-QUALITY -->'
        if marker not in old:p.write_text(marker+'\n> 当前版本0.5.0：质量修复及真实/合成验证边界见 [V050_DELIVERY_REPORT.md](V050_DELIVERY_REPORT.md)。0.4.0测试和报告保留为历史记录。\n\n'+old,encoding='utf-8')
    print('Six v050 reports generated from recorded evidence; no model calls.')

if __name__=='__main__':main()
