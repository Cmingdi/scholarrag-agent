"""Report observed measurements and explicitly separate imported gold from translations."""
import hashlib
import json
import random
import statistics
import zipfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/evaluation/qasper-bilingual-v1'


def paired_gap(rows,mode):
    pairs={}
    for row in rows:
        if row['strategy']==mode:pairs.setdefault(row['case_id'],{'paper_id':row['paper_id']})[row['language']]=row['metrics']['3']['recall']
    papers={}
    for value in pairs.values():papers.setdefault(value['paper_id'],[]).append(value['en']-value['zh'])
    means=[statistics.mean(items) for items in papers.values()];rng=random.Random(20261105)
    draws=sorted(statistics.mean(rng.choices(means,k=len(means))) for _ in range(2000))
    return {'english_minus_chinese_recall_at_3':statistics.mean(means),'paper_cluster_bootstrap_95_interval':[draws[49],draws[1949]],'papers':len(means),'resamples':2000,'seed':20261105}


def percentile(values,p):
    values=sorted(values);position=(len(values)-1)*p;lower=int(position);upper=min(lower+1,len(values)-1)
    return values[lower]+(values[upper]-values[lower])*(position-lower)


def main():
    audit=json.loads((BASE/'gold-audit.json').read_text(encoding='utf-8'))
    assert audit['status']=='PASS'
    runs={split:json.loads((BASE/('results-'+split+'.json')).read_text(encoding='utf-8')) for split in ('dev','test')}
    assert all(run['status']=='PASS' and run['paid_api_calls']==0 for run in runs.values())
    frozen=json.loads((BASE/'freeze.json').read_text(encoding='utf-8'));cases=json.loads((BASE/'cases.bilingual.json').read_text(encoding='utf-8'))
    papers={p['id']:p for p in json.loads((BASE/'papers.json').read_text(encoding='utf-8'))}
    units={p['id']:p for p in json.loads((BASE/'paragraphs.json').read_text(encoding='utf-8'))}
    names={'vector':'向量（等候选预算）','hybrid':'混合RRF','hybrid_neural':'混合＋本地神经重排'}
    tables=[];summary={}
    for split,run in runs.items():
        lines=[f'## {split}：20篇、60个问题、120个语言变体','',
            '| 查询语言 | 检索方式 | Recall@3 | MRR@3 | nDCG@3 | Recall@10 | 完整覆盖任一标注@3 |',
            '|---|---|---:|---:|---:|---:|---:|']
        for language in ('en','zh'):
            for mode in frozen['strategies']:
                values=run['metrics'][language][mode];v=values['3']
                lines.append(f"| {language} | {names[mode]} | {v['recall']:.4f} | {v['mrr']:.4f} | {v['ndcg']:.4f} | {values['10']['recall']:.4f} | {v['complete_any_annotation']:.4f} |")
        gaps={mode:paired_gap(run['raw'],mode) for mode in frozen['strategies']}
        lines+=['','英文−中文Recall@3差值（正数表示英文较高；按论文聚类bootstrap，2000次、固定种子）：']
        for mode,gap in gaps.items():
            lower,upper=gap['paper_cluster_bootstrap_95_interval'];lines.append(f"- {names[mode]}：{gap['english_minus_chinese_recall_at_3']:.4f}，近似95%区间[{lower:.4f}, {upper:.4f}]。")
        # One observation per question/language, not three duplicated strategies.
        base_rows=[r for r in run['raw'] if r['strategy']=='hybrid']
        lexical={lang:sum(r['candidate_counts']['lexical_chunks']==0 for r in base_rows if r['language']==lang) for lang in ('en','zh')}
        timings=[r['pipeline_seconds'] for r in run['raw'] if r['strategy']=='hybrid_neural'][1:]
        warm={'p50':percentile(timings,.5),'p95':percentile(timings,.95),'samples':len(timings),'first_neural_call_excluded':True}
        lines+=['',f"词项候选为空：英文{lexical['en']}/60，中文{lexical['zh']}/60。零命中是运行观察，不能单独证明所有性能差距的原因。",
            f"含共享向量/FTS时间、排除本进程首条神经调用后的P50={warm['p50']:.3f}s，P95={warm['p95']:.3f}s（{warm['samples']}条）；不含建库，不是生产压测。"]
        tables.append('\n'.join(lines));summary[split]={'metrics':run['metrics'],'paired_language_gaps':gaps,'zero_lexical_candidates':lexical,'cases':run['cases'],'warm_pipeline_seconds':warm}
    intro='''# 真实论文中英文检索评测报告
日期：2026-11-05。已实际完成40篇论文、120个问题、240个中英文查询变体、3种检索方式，共720次排序。开发集与测试集各360次排序。
**英文证据金标来自公开QASPER原始人工标注；中文查询由本助手翻译，尚未经过人工等价性复核。不能宣称新建了中文原生人工金标。**
原始数据、每条排名、正确/失败案例及配置位于data/evaluation/qasper-bilingual-v1，不需要访问收费模型。

## 协议
已知目标论文范围内检索英文全文，配对比较英文/中文问题；不把泛化的“用了什么数据集”当作全库唯一指代。没有测试中文论文、跨论文综合、视觉理解或生成回答质量。
使用原始dev/test分区，按论文ID摘要确定性抽取20篇/区、3问/篇。所有保留标注均须可回答、非空、纯文本且精确匹配原始段落；未按检索效果筛题。原文与全部替代标注集均保留。两分区论文ID和全文摘要无交集。
900字符切块、120重叠；每路候选64，RRF k=60且等权；神经重排64候选。使用项目同款本地MiniLM Embedding和英文CrossEncoder。候选分数不直接相加。原段落命中在Top-K前去重，不伪造物理PDF页码。
这是一套等候选预算的段落排名实验，复用生产tokenize/RRF/重排模块；不完整复刻生产的PDF页分散、12条上下文打包或图表流程。不能与旧3篇合成/6问指标直接比较，也不能冒充生产端到端验收。
主Recall取所有人工标注证据段落的并集；另报告“任一原始标注证据集完整覆盖率”，避免把替代证据集合误当必须同时找到的唯一答案。nDCG以二元相关性计算，未虚构0–3人工评分。
问题/翻译/模型版本/实现SHA先冻结，再按同一参数运行dev和test。看到结果后没有改权重或模型、没有选择最佳一次成绩。test现已使用，后续若据此调参，必须另留出新测试集。
'''
    ending='''
## 解释与局限
执行状态PASS仅表示评测程序完成，不代表达到预设检索质量门槛。未预设合格阈值，不将低分写成质量验收成功。结果只适用于此40篇NLP论文的筛选子集，不能外推到医学、材料学或整个科研领域。
中文测试衡量AI译文对英文论文的跨语言检索；译文可能引入偏差，人工复核数量仍为0。英语模型的配置是解释语言差距的候选因素，但该实验不能单独确定因果。
金标为段落，不是原始PDF页码；同一段落被某个切块命中不保证模型上下文包含整段证据。视觉/FLOAT标注及不可回答问题被明确排除，未测试无依据拒答和图表定位准确率。
本轮未调用DeepSeek或Qwen-VL，没有自动发送私人论文，没有新增按量API费用。
时延勘误：原结果JSON中的latency_note将冷启动排除说得过宽，首条神经调用实际可能包含模型加载。本报告保留原始测量，排除每个进程的首条神经调用后重算上述时延；没有修改排名或检索指标。

原始结果：data/evaluation/qasper-bilingual-v1/results-dev.json、results-test.json；失败案例见BILINGUAL_RETRIEVAL_FAILURES.md。复现与来源见evaluation/QASPER_BILINGUAL_PROTOCOL.md。
'''
    (ROOT/'BILINGUAL_RETRIEVAL_EVALUATION.md').write_text(intro+'\n\n'+'\n\n'.join(tables)+'\n'+ending,encoding='utf-8')
    (ROOT/'logs/bilingual-evaluation-summary.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
    gold=f'''# 真实论文金标准接入与审计
日期：2026-11-05。实际接入**40篇真实NLP论文、120个英文问题、{audit['human_annotation_records']}条上游人工证据标注**。数据来源为[Ai2 QASPER](https://huggingface.co/datasets/allenai/qasper)，v0.3，数据卡标明CC BY 4.0与人工标注来源；引文：Dasigi等，A Dataset of Information-Seeking Questions and Answers Anchored in Research Papers，NAACL 2021。

这解决了先前“只有合成标签、公开论文待审”的一部分阻碍：可以合法复用已发布的人类证据标签，**没有虚构本地标注者或专家复核**。原4篇PLOS数据及2篇未评测库存不改写，仍是独立历史资产。

| 项目 | 实际状态 |
|---|---|
| 英文人工证据 | 已接入120问；全部{audit['human_annotation_records']}条标注逐条核对上游原始字节 |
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
'''
    (ROOT/'GOLD_STANDARD_REPORT.md').write_text(gold,encoding='utf-8')
    review=['# 中文问题等价性复核清单','','状态：AI翻译，尚未人工复核。请逐条对照英文语义；真实复核人、时间和意见记录在同目录translation-review-template.json。不要将本文件存在视为审核通过。','',
        '| 序号 | 分区 | 英文原问题 | 中文译文 |','|---:|---|---|---|']
    for number,case in enumerate(cases,1):review.append(f"| {number} | {case['split']} | {case['question_en'].replace('|','/')} | {case['question_zh'].replace('|','/')} |")
    (BASE/'ZH_TRANSLATION_REVIEW.md').write_text('\n'.join(review)+'\n',encoding='utf-8')
    # Deterministic illustrative failures; selection happens after measurement, never tuning.
    failures=['# 中英文检索失败案例','','以下仅用于解释已经冻结的结果，不用于本轮调参。所有定位均为原始段落ID，不是PDF页码。']
    case_map={c['id']:c for c in cases}
    for split,run in runs.items():
        groups={}
        for row in run['raw']:
            if row['strategy']=='hybrid_neural':groups.setdefault(row['case_id'],{})[row['language']]=row
        incomplete=[key for key in groups if min(groups[key]['en']['metrics']['3']['recall'],groups[key]['zh']['metrics']['3']['recall'])<1]
        chosen=sorted(incomplete,key=lambda key:(-(groups[key]['en']['metrics']['3']['recall']-groups[key]['zh']['metrics']['3']['recall']),key))[:5]
        failures+=['',f'## {split}：按英文−中文Recall@3差值排序的前5例']
        for key in chosen:
            pair=groups[key];case=case_map[key];evidence=case['annotations'][0]['paragraph_ids'][0]
            failures+=['',f"### {key}",f"论文：{papers[case['paper_id']]['title']}",f"- EN：{case['question_en']}",f"- ZH：{case['question_zh']}",
                f"- 神经重排Recall@3：EN={pair['en']['metrics']['3']['recall']:.4f}，ZH={pair['zh']['metrics']['3']['recall']:.4f}",
                '- 中文Top3：'+', '.join(pair['zh']['ranked_paragraphs'][:3]),'- 一条原始金标证据：'+evidence,
                '- 原文摘录：'+units[evidence]['text'][:450].replace('\n',' '),'- 说明：只观察命中差异，尚未人工判定其成因。']
    (ROOT/'BILINGUAL_RETRIEVAL_FAILURES.md').write_text('\n'.join(line.rstrip() for line in failures)+'\n',encoding='utf-8')
    with zipfile.ZipFile(BASE/'frozen-implementation.zip','w',compression=zipfile.ZIP_DEFLATED) as archive:
        for name,value in frozen['implementation_hashes'].items():
            assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==value
            archive.write(ROOT/name,name)
    for name in ('REAL_PAPER_EVALUATION_PLAN.md','EVALUATION_REPORT.md'):
        path=ROOT/name;old=path.read_text(encoding='utf-8');marker='<!-- BILINGUAL-GOLD-V1 -->'
        if marker not in old:
            path.write_text(marker+'\n> 最新进展（2026-11-05）：已另行接入QASPER的40篇/120问公开英文人工证据金标并完成中英文配对检索。见 [金标报告](GOLD_STANDARD_REPORT.md) 与 [真实论文双语评测](BILINGUAL_RETRIEVAL_EVALUATION.md)。中文译文尚待人工复核；以下保留历史实验/计划，不能与新指标直接横比。\n\n'+old,encoding='utf-8')
    print('Gold audit, bilingual metrics, failure examples and review artifact written from measured results.')

if __name__=='__main__':main()
