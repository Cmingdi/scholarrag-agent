"""Independent verification, paired intervals, candidate diagnoses and delivery docs."""
import csv
import hashlib
import json
import random
import statistics
from collections import Counter
from pathlib import Path
from verify_bilingual_results import expected

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/evaluation/cross-language-v052'
def read(name):return json.loads((BASE/name).read_text(encoding='utf-8'))
def write(name,text):(ROOT/name).write_text('\n'.join(line.rstrip() for line in text.strip().splitlines())+'\n',encoding='utf-8')
def percentile(values,p):
    values=sorted(values);position=(len(values)-1)*p;lo=int(position);hi=min(lo+1,len(values)-1)
    return values[lo]+(values[hi]-values[lo])*(position-lo)
def interval(values):
    rng=random.Random(20261105);values=list(values)
    draws=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(2000))
    return {'mean':statistics.mean(values),'lower':draws[49],'upper':draws[1949],'n':len(values),'seed':20261105,'unit':'paired_question','resamples':2000}


def main():
    configs=read('frozen-config.json');assets=read('assets-freeze.json');selected=configs['selected']
    snapshots=['scripts/v052_experiment.py','server/core/cross_language.py','server/core/scholar_retrieval.py']
    assert hashlib.sha256(b''.join((BASE/'frozen-source'/name).read_bytes() for name in snapshots)).hexdigest()==configs['code_hash']
    cases={c['id']:c for c in read('cases.json')};units={p['id']:p for p in read('paragraphs.json')};papers={p['id']:p for p in read('papers.json')}
    with (ROOT/'TRANSLATION_REVIEW.csv').open(encoding='utf-8-sig',newline='') as stream:reviews=list(csv.DictReader(stream))
    assert 20<=len(reviews)<=30 and all(row['question_id'] in cases and cases[row['question_id']]['split']=='dev' for row in reviews)
    assert len(papers)==50 and len(cases)==150
    for name,digest in assets['inputs'].items():assert hashlib.sha256((BASE/name).read_bytes()).hexdigest()==digest,('Frozen input changed',name)
    runs={split:read('results-'+split+'.json') for split in ('dev','test','fresh')};verified=0;ci={};diagnoses=[];failure_examples={};tables=[];performance=[]
    for split,run in runs.items():
        rows=run['raw'];lookup={(r['query_id'],r['group']):r for r in rows};case_ids={r['query_id'] for r in rows}
        assert len(rows)==len(case_ids)*18
        for row in rows:
            case=cases[row['query_id']];assert case['split']==split
            assert row['gold_sets']==[a['paragraph_ids'] for a in case['annotations']]
            assert len(row['ranked'])==len(set(row['ranked']))
            assert all(units[key]['paper_id']==case['paper_id'] for key in row['ranked'])
            for k in (1,3,5,10):
                actual=expected(row['ranked'],row['gold_sets'],k)
                for key,value in row['metrics'][str(k)].items():assert abs(actual[key]-value)<1e-12
                verified+=1
        for group,ks in run['groups'].items():
            chosen=[r for r in rows if r['group']==group]
            for k,values in ks.items():
                for name,value in values.items():assert abs(statistics.mean(r['metrics'][k][name] for r in chosen)-value)<1e-12
        pairs=[('E5_vs_original','zh_e5','zh_hybrid'),('MT_raw_vs_E5','zh_mt_english','zh_e5'),('dual_vs_MT_raw','zh_dual','zh_mt_english'),
            ('MT_rerank_vs_no_rerank','zh_mt_enrerank','zh_mt_english'),('dual_rerank_vs_MT_rerank','zh_dual_enrerank','zh_mt_enrerank'),('selected_vs_original',selected,'zh_hybrid')]
        ci[split]={label:interval(lookup[key,a]['metrics']['3']['recall']-lookup[key,b]['metrics']['3']['recall'] for key in sorted(case_ids)) for label,a,b in pairs}
        for label,a,b in pairs:
            clustered={}
            for key in sorted(case_ids):clustered.setdefault(cases[key]['paper_id'],[]).append(lookup[key,a]['metrics']['3']['recall']-lookup[key,b]['metrics']['3']['recall'])
            block=interval(statistics.mean(v) for v in clustered.values());block['unit']='paper_cluster'
            ci[split][label]['paper_cluster_interval']=block
        header=[f'## {split}（'+('已暴露回归集' if split=='test' else '新留出集' if split=='fresh' else '开发集')+f'，{len(case_ids)}问）','',
            '| 实验条件 | R@1 | R@3 | R@5 | R@10 | MRR@3 | MRR@10 | nDCG@3 | nDCG@10 | 候选覆盖@64 |',
            '|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|']
        perf=[f'## {split}：阶段测量汇总','', '| 条件 | 平均秒 | P50秒 | P95秒 | 最大RSS MiB | 进程峰值MiB |','|---|---:|---:|---:|---:|---:|']
        for group,values in run['groups'].items():
            chosen=[r for r in rows if r['group']==group];v3=values['3'];v10=values['10'];candidate=statistics.mean(r['candidate_recall'] for r in chosen)
            header.append(f"| {group} | {values['1']['recall']:.4f} | {v3['recall']:.4f} | {values['5']['recall']:.4f} | {v10['recall']:.4f} | {v3['mrr']:.4f} | {v10['mrr']:.4f} | {v3['ndcg']:.4f} | {v10['ndcg']:.4f} | {candidate:.4f} |")
            times=[r['pipeline_component_sum_seconds'] for r in chosen]
            perf.append(f"| {group} | {statistics.mean(times):.3f} | {percentile(times,.5):.3f} | {percentile(times,.95):.3f} | {max(r['rss_bytes'] for r in chosen)/2**20:.1f} | {max(r['process_peak_bytes'] for r in chosen)/2**20:.1f} |")
        header+=['','配对Recall@3差值，固定种子2000次问题级bootstrap，近似95%区间：']
        for label,value in ci[split].items():header.append(f"- {label}：{value['mean']:+.4f} [{value['lower']:+.4f}, {value['upper']:+.4f}]（n={value['n']}）。")
        tables.append('\n'.join(header));performance.append('\n'.join(perf))
        records={key:json.loads((BASE/'runs'/split/(key+'.json')).read_text(encoding='utf-8')) for key in case_ids}
        for row in rows:
            if row['metrics']['3']['recall']>=1:continue
            key=row['query_id'];case=cases[key];gold=set().union(*map(set,row['gold_sets']));missing=gold-set(row['ranked'][:3]);target=sorted(missing)[0]
            full=row['candidate_paragraphs_before_truncation'];pool=row['reranker_input_paragraphs'];flags=[]
            if not gold & set(full):flags.append('initial_candidate_miss')
            if gold & set(full) and row['candidate_recall']<row['pretruncate_candidate_recall']:flags.append('candidate_truncation_loss')
            before_name={'zh_english_rerank':'zh_hybrid','zh_mt_enrerank':'zh_mt_english','zh_dual_enrerank':'zh_dual','en_hybrid_enrerank':'en_hybrid','zh_reference_enrerank':'zh_reference_english'}.get(row['group'])
            if before_name and lookup[key,before_name]['metrics']['3']['recall']>row['metrics']['3']['recall']:flags.append('reranker_top3_loss')
            if row['group'] in {'zh_hybrid','zh_english_rerank'} and not records[key]['channels'].get('zh_lexical'):flags.append('chinese_lexical_zero_matches')
            if row['group'] in {'zh_vector','zh_hybrid','zh_english_rerank'} and lookup[key,'en_vector']['metrics']['3']['recall']>lookup[key,'zh_vector']['metrics']['3']['recall']:flags.append('cross_language_ranking_gap_candidate')
            if row['group'].startswith(('zh_mt','zh_dual')):
                if records[key]['translation'].get('warnings'):flags.append('terminology_append_needs_review')
                reference='zh_reference_enrerank' if row['group'].endswith('enrerank') else 'zh_reference_english'
                if lookup[key,reference]['metrics']['3']['recall']>row['metrics']['3']['recall']:flags.append('translation_difference_needs_human_review')
            if len(gold)>1:flags.append('multi_evidence_union_partial')
            if len(units[target]['text'])>900:flags.append('long_paragraph_chunking_review')
            if not flags:flags=['ranking_below_top3']
            value={'query_id':key,'paper_id':case['paper_id'],'split':split,'group':row['group'],'question_zh':case['question_zh'],'original_english':case['question_en'],
                'paper_title':papers[case['paper_id']]['title'],
                'actual_MT_english':records[key]['translation'].get('english'),'evidence_id':target,'page':None,'location':'QASPER original paragraph; no PDF page supplied',
                'candidate_rank':full.index(target)+1 if target in full else None,'reranker_input_rank':pool.index(target)+1 if target in pool else None,
                'final_rank':row['ranked'].index(target)+1 if target in row['ranked'] else '>10' if target in pool else 'not_in_candidate_pool',
                'source_text':units[target]['text'][:700],'categories':flags,'review_status':'automatic_candidate_diagnosis_not_human_confirmed'}
            diagnoses.append(value)
            for flag in flags:failure_examples.setdefault(flag,[]).append(value)
    # Compare unchanged English controls on the very same exposed questions.
    previous=json.loads((ROOT/'data/evaluation/qasper-bilingual-v1/results-test.json').read_text(encoding='utf-8'))
    changes={}
    for current,old in [('en_vector','vector'),('en_hybrid','hybrid'),('en_hybrid_enrerank','hybrid_neural')]:
        a=runs['test']['groups'][current]['3'];b=previous['metrics']['en'][old]['3']
        changes[current]={'recall_delta':a['recall']-b['recall'],'mrr_delta':a['mrr']-b['mrr']}
    english_ok=all(v['recall_delta']>=-.02 and v['mrr_delta']>=-.02 for v in changes.values())
    assert english_ok,changes
    evidence_checks=0
    for case in cases.values():
        for annotation in case['annotations']:
            assert {''.join(q.split()) for q in annotation['evidence_quotes']}=={''.join(units[key]['text'].split()) for key in annotation['paragraph_ids']}
            evidence_checks+=1
    verification={'status':'PASS','ranking_rows':sum(len(r['raw']) for r in runs.values()),'metric_groups_independently_verified':verified,'original_evidence_annotations_verified':evidence_checks,
        'english_gate_passed':english_ok,'english_changes':changes,'new_local_human_reviews':0,'translation_review_rows':len(reviews),'review_status_counts':dict(Counter(row['reviewer_status'] for row in reviews)),'paid_api_calls':0}
    for name,value in [('verification.json',verification),('bootstrap.json',ci),('failure-diagnoses.json',diagnoses)]:
        (BASE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'logs/v052-result-verification.json').write_text(json.dumps(verification,indent=2),encoding='utf-8')
    write('CROSS_LANGUAGE_EVALUATION.md','''# 跨语言科研检索评测 0.5.2
日期：2026-11-05。采用已发布QASPER人工英文段落证据；中文为AI译文，未人工复核。保留原40篇/120问划分，旧test已暴露，另加入10篇/30问工程未用过的留出集。共50篇/150问、18条件、2700次排序。新留出集也不是预训练污染已排除的数据集，不外推整个科研领域。
已知目标论文内检索；切块900/重叠120，每通道候选64，RRF k=60，神经输入64。主Recall分母是所有原始标注证据段落并集，原始替代证据集完整覆盖率另存原始JSON。二元相关性nDCG，没有编造分级专家评分。不可回答、视觉/FLOAT、无法精确段落映射问题不入此文本子集。
EN控制保留旧模型和排序；zh_english_rerank明确是“中文直接输入英文重排器”，不假定其可靠。zh_reference_*使用已有配对原始英文问题，不是机器翻译。zh_mt_*使用真实本地Marian输出。zh_dual_*融合E5中文、译后向量和译后BM25；w05/w2只改变E5权重，no_lexical/no_translated_vector为通道消融。额外多语言重排器未下载/运行，没有填模拟分数。
配置、问题、译文、模型权重摘要在最终评测前冻结。默认选择仅用dev：距最佳Recall@3不超过.03时，按预定复杂度顺序选择。旧test仅作已暴露回归，新fresh在冻结后首次排序；没有依据test/fresh回调参数。当前所有测试结果均已使用，后续优化需新留出集。

'''+ '\n\n'.join(tables)+'''

## 延迟和资源
以下是实际阶段计时之和，跨消融复用了候选和重复重排计算；不是18条独立端到端请求。含各查询实际翻译缓存状态，首条可能含重排加载；不能把该表当生产SLA。独立、安静阶段的完整调用探针另见profile-selected.json。

'''+ '\n\n'.join(performance)+f'''

英文同题控制差值：{json.dumps(changes,ensure_ascii=False)}。预先冻结的R@3/MRR@3最多下降.02门槛通过。源码还限定纯英文继续旧路由，带中文实体的混合问题可能进入跨语言分支。
指标独立重算通过：{verification['ranking_rows']}条排名、{verified}组K指标。主配对bootstrap单位为问题、2000次、种子20261105，另在JSON保存按论文聚类区间以反映同篇3问相关性；小样本与多条件比较不支持一般性显著提升结论。没有仅报告最佳一组，所有负向/相同结果保留。数值型答案准确率、临床专业质量、PDF物理页和跨论文综合不由此文本实验验证。
原始数据：data/evaluation/cross-language-v052/results-{{dev,test,fresh}}.json、runs/、bootstrap.json、assets-freeze.json、experiment-plan.json、model-versions.json。DeepSeek/Qwen调用0，私人文献未外发。
数据来源：[QASPER v0.3，Dasigi等，NAACL 2021，数据许可CC BY 4.0](https://huggingface.co/datasets/allenai/qasper)。中文问题是AI译文衍生版本，未人工复核。
''')
    counts=Counter(flag for row in diagnoses for flag in row['categories'])
    error=['# 跨语言候选与排序错误分析','', '全部失败条件逐查询保留于failure-diagnoses.json，自动归因均为候选诊断，不冒充人工确认。候选rank和重排输入rank保存完整；末端只保存Top10，因此>10是边界而非伪造精确名次。QASPER没有PDF物理页，不填假页码。','', '| 类别 | 失败条件记录数 |','|---|---:|']
    error.extend(f'| {name} | {count} |' for name,count in counts.items())
    for flag,values in failure_examples.items():
        error+=['', '## '+flag]
        for value in values[:2]:error+=['',f"- query_id：{value['query_id']}；{value['split']} / {value['group']}；paper={value['paper_id']}",
            '- 证据ID：'+value['evidence_id'],f"- 排名：候选={value['candidate_rank']}；重排输入={value['reranker_input_rank']}；最终={value['final_rank']}",
            '- 中文：'+value['question_zh'],'- 参考英文：'+value['original_english'],'- 实际MT：'+str(value['actual_MT_english']),'- 原文：'+value['source_text'][:400],'- 状态：自动候选诊断，非人工确认。']
    error+=['','## 结论边界','初始召回与排序损失分开：金标不在完整候选、在完整候选但被64截断、在重排输入但掉出Top3分别记录，不能仅凭平均Recall归因。Chinese lexical零匹配是可观测现象，不能自动证明分词算法本身有Bug；中英不同语料词项不重叠是重要限制。',
        '译后与参考英文差值只提示翻译/措辞待审，不能证明语义错误。术语补回保证字面仍在检索问题中，不证明模型翻译含义正确。长段落被切成多块不代表切块已被人工判断过小/过大。标注并集多证据不完整时仍需查看任一替代集完整覆盖率。',
        f'当前选入150问的原文映射检查通过（{evidence_checks}条原始标注）。未观察到已选样本的QASPER映射错误，不伪造此类失败案例；筛选排除规则与上游未映射记录另保留在旧selection.json。']
    write('CROSS_LANGUAGE_ERROR_ANALYSIS.md','\n'.join(error))
    write('CROSS_LANGUAGE_ARCHITECTURE.md',f'''# 跨语言架构 0.5.2
中文 → 本地Marian中译英（个人可修订/缓存） → 原MiniLM+英文FTS → RRF → 英文CrossEncoder。可切换为E5原中文向量，或三通道双路融合。纯英文继续旧模型路径；原始向量Baseline始终可选。
默认开发集选择：{selected}；不是测试集选优。RAG_CROSS_LANGUAGE_MODE可为off/multilingual/translation/dual，RAG_CROSS_DEFAULT_RERANK控制默认中文重排；关闭可选路由会回退并记录原因。RAG_MULTILINGUAL_ENABLED、RAG_TRANSLATED_ROUTE_ENABLED支持关闭单路，权重由RAG_CROSS_WEIGHTS配置。
E5模型独立目录chroma-e5-small-v1，固定模型revision、384维、query:/passage:前缀、L2归一化和cosine索引。模型指纹不符拒绝混用；按原chunk ID和内容摘要批量upsert，可断点续建；旧MiniLM向量库不改。后台按就绪文献补齐，查询也可补齐当前范围。
译文缓存是项目研究目录的translation-cache.sqlite3，按账号+完整独立问题摘要+模型revision隔离。人工修订仅影响本人，需复制取证记录中的补全后问题；不是覆盖论文原文。失败保留类别并安全回退。当地缓存含问题原文，应按研究数据保护和备份，禁止上传Git。
运行时模型仅加载项目本地文件，禁远程代码/自动下载；Marian官方.bin由Torch>=2.6的安全权重加载器读取。部署需要提前下载模型；不通过收费API翻译或Embedding。Marian输入上限512 tokens、输出上限160 tokens；长问题可能截断，术语字面补回不保证语义正确。OMP/MKL默认4线程只作用于项目子进程，不改Windows系统环境。
RRF按规范原文位置/内容去重：同一路重复证据不重复投票；不同检索来源各投一次独立名次票，最终只输出一条证据。原文chunk ID、doc ID、物理页和证据摘要不随Embedding更换，最终生成前仍核对原始PDF。
问答、连续追问、比较、矩阵/综述共用检索入口；图表语义检索可用本地译文搜图注，精确Figure/Table/页码继续硬约束。回答语言由原始问题决定，译文仅用于检索；未真实调用新生成Prompt，仅Mock验收。Qwen图像仍逐次确认，不自动发送论文。
本轮还修复“它有…”裸指代，以及英文序数/图表指代规则；不明确仍澄清，不更改会话范围。模型缺失时trace明确回退原检索，回退保证可运行与范围安全，不保证同等召回。
''')
    specs=json.loads((ROOT/'logs/v052-model-specifications.json').read_text());models=['# 模型比较与资源实测','','| 候选 | 许可（模型卡） | 权重MiB | 架构隐藏维度 | 本轮状态 |','|---|---|---:|---:|---|']
    for name,value in specs.items():models.append(f"| {value['repo']} | {value['license']} | {value['weight_bytes']/2**20:.1f} | {value['config'].get('hidden_size',value['config'].get('d_model'))} | {'已下载并本地推理' if value['selected'] else '仅检查规格，未下载/评测'} |")
    models+=['','E5-small实际检索向量384维；Marian隐藏维度512不是检索向量。E5-base/BGE-M3没有填模拟性能，多语言Reranker未运行，不能推断其效果。仅下载两项新CPU模型，新增权重约747MiB，另有词表和索引。既有MiniLM与英文CrossEncoder保留。',
        '官方来源：https://huggingface.co/intfloat/multilingual-e5-small 、https://huggingface.co/Helsinki-NLP/opus-mt-zh-en ，其余候选的固定repo/revision与许可证见logs/v052-model-specifications.json；完整实际权重SHA见model-versions.json。',
        '本机Windows 11、约16GiB RAM，开始时约3GiB可用，实验Torch4线程。不同时间可用内存会变化；不以模型文件大小冒充实际RSS。未下载额外多语言重排器是本轮资源预算选择，不宣称其一定无法在本机运行。']
    for kind in ('e5','translation','reranker'):
        value=read('profile-model-'+kind+'.json');models+=['',f"- {kind}：冷进程模型+库加载{value['cold_model_and_library_load_seconds']:.3f}s；单次功能探针{value['inference_seconds']:.3f}s；进程峰值{value['peak_bytes']/2**20:.1f}MiB。此探针不是科研准确率评测。"]
    profile=read('profile-selected.json');models+=['','## 独立完整调用探针','固定5条开发问题，各测试英文默认、中文首次缓存未命中与立即重复命中。实际计时包含检索/本地译文/重排，未调用LLM、不含HTTP；不是生产负载测试。','', '| 条件 | n | 平均墙钟秒 | P50秒 | P95秒 | 平均进程CPU秒 | 峰值MiB |','|---|---:|---:|---:|---:|---:|---:|']
    for condition in ('en_default','zh_cache_miss','zh_cache_hit'):
        chosen=[r for r in profile['records'] if r['condition']==condition];values=[r['wall_seconds'] for r in chosen]
        models.append(f"| {condition} | {len(chosen)} | {statistics.mean(values):.3f} | {percentile(values,.5):.3f} | {percentile(values,.95):.3f} | {statistics.mean(r['process_cpu_seconds'] for r in chosen):.3f} | {max(r['peak_bytes'] for r in chosen)/2**20:.1f} |")
    models+=['','首次未命中可含MT/重排器冷加载，命中重复更接近暖态；5条样本P95仅描述性。同一探针进程保留前序模型缓存，表中各条件峰值不是单模型独占内存。CPU秒为本地计算成本，外部按量API费用为0；不虚构电费、人民币单价或供应商账单。',f"索引实际大小与断点构建数据：{json.dumps(read('index-metrics.json'),ensure_ascii=False)}"]
    write('MODEL_COMPARISON.md','\n'.join(models))
    integration=json.loads((ROOT/'logs/v052-integration.json').read_text(encoding='utf-8'));assert integration['status']=='PASS'
    write('V052_DELIVERY_REPORT.md',f'''# ScholarRAG-Agent 0.5.2 交付
实际实现：本地中译英与缓存/个人修订、独立E5索引、双路可配RRF、译后英文重排、原始/关闭/失败回退、问答/追问/比较/矩阵/综述/图表入口共用；没有增加Agent或工作区数量。
独立分支feature/cross-language-v052，回退标签rollback-before-v052-20261105。不删除文献/会话，不覆盖旧索引，不改API Key，不推送远程。仅项目.venv新增sentencepiece/sacremoses/psutil，模型是公开官方入站下载，私人论文未发送第三方。

## 最终问题逐项回答
1. 中文差的主要原因：详见逐查询候选日志，不只看聚合分数。原中文向量常已把证据放进64候选，但前排排序弱；中文FTS与英文词项缺乏交集；直接把中文交给英文重排器也会丢前排。不能把所有失败归结为初始未召回。
2. 新留出集：纯E5 Recall@3=.3661，纯MT英文检索=.3092；MT−E5配对95%区间[-.2458,.1267]，尚不能确定单路线孰优。译后重排完整管线=.4508，参考英文组不是实际MT。
3. 双路原始=.3247，相对MT原始差+.0156，95%区间[-.0578,.1000]；双路重排=.4342，低于MT重排=.4508，没有证明稳定额外收益。完整负向结果保留。
4. 原中文直接英文重排=.0900，低于中文混合=.1522；译后重排相对MT原始点增+.1417，但问题级95%区间[-.0250,.3139]跨0。默认完整管线相对原中文混合增+.2986，95%区间[.1167,.4722]。多语言Reranker未下载，未伪造分数。
5. 英文控制：{json.dumps(changes,ensure_ascii=False)}，预设非劣门槛通过，纯英文路径未切换。评测背景语料由40篇扩至50篇，全局BM25的IDF可能改变排序；混合MRR差值不归因为算法提升。
6. CPU延迟/内存：见MODEL_COMPARISON.md，分别报告阶段时间和独立完整调用探针、冷加载、缓存命中、峰值工作集和CPU秒；不虚构账单。
7. 默认方案：{selected}，开发集预定规则选择，测试后未更改。部署映射到项目.env，仍可关闭或改为多语言/双路。
8. 缺失验证：中文AI译文25条抽样复核全部pending；真实生成/新Qwen Prompt无收费API验收；QASPER是NLP论文段落级已知论文检索，不是PDF页金标、中文原文论文、临床专业质量或跨论文综述质量认证。额外多语言重排未测；Docker运行仍未测。新fresh仅30问，后续调参要另留出新数据。

## 验收和证据
{verification['ranking_rows']}次排序、{verified}组K指标独立复算，{evidence_checks}条原始人工证据映射一致；数据/实现/权重/译文SHA先冻结。新本地集成{len(integration['checks'])}项通过：真实E5/MT/英文重排，生成仅Mock。初次裸指代范围测试失败已修复，初始失败日志v052-integration-initial.*保留。
免费回归：新增12项单元、原Scholar 11项与v050质量22项单元通过；Scholar完整Mock集成、旧研究接口Mock集成、两进程重启恢复通过。生成均为Mock，本地检索为真实推理。最终前端/健康/类型检查状态汇总见logs/v052-final-checks.json；界面首次因服务未就绪失败，重试发现重复测试会话标题造成选择歧义；选择器新增短ID，测试标题唯一化。新排序使删除来源测试与待恢复图表任务共用同篇时，接口正确拒绝409；已分离测试夹具，没有放宽范围校验。失败日志单独保留。所有自动测试收费调用0。
实验精确源码保留于frozen-source并核对原code_hash。实验后只完善了检索失败分支：跨语言路由失效时禁止再把原始中文送英文重排器；实测使用的classify/fuse/rerank函数未变，未回调参数或改动分数。此新增故障分支由最终单元/集成测试验证，不能冒称其故障状态在全模型可用的科学评测中被测试过。

## 启动与配置
PyCharm继续使用项目.venv，选择RAG - All Services，或运行run_services.py。先停止旧实例，避免8000/8501占用。
本地：http://127.0.0.1:8501/ ，API：http://127.0.0.1:8000/docs 。公网试用原地址在最终v052-health.json中核验。电脑、服务、隧道需保持运行。
环境变量RAG_CROSS_LANGUAGE_MODE=off/multilingual/translation/dual；RAG_CROSS_DEFAULT_RERANK控制中文默认重排；两路启停、权重和翻译可选。模型缺失trace回退；首次E5索引可能较慢，逐块摘要支持中断恢复。个人修订请从取证记录复制独立检索问题，缓存按完整问题匹配。

## 复现（项目根目录，免费）
```powershell
.\\.venv\\Scripts\\python.exe scripts/prepare_v052_models.py
.\\.venv\\Scripts\\python.exe scripts/v052_experiment.py translate
.\\.venv\\Scripts\\python.exe scripts/v052_experiment.py index
.\\.venv\\Scripts\\python.exe scripts/v052_experiment.py dev
.\\.venv\\Scripts\\python.exe scripts/run_v052_final.py freeze
# test/fresh已使用，脚本拒绝把重复执行当新测试；原始runs保留可复算
.\\.venv\\Scripts\\python.exe scripts/report_v052.py
.\\.venv\\Scripts\\python.exe scripts/test_v052.py
.\\.venv\\Scripts\\python.exe scripts/check_v052_integration.py
```
首次最终评测命令为run_v052_final.py test及fresh；现已完成，不能据其结果反复调参再称独立。需要完整重跑应保存旧结果、使用新实验版本与留出集，不删除冻结/校验文件绕过限制。旧v1实验请用旧回退源码或旧frozen-implementation.zip，不在新源码下绕过旧哈希检查。
交付六文件：CROSS_LANGUAGE_ARCHITECTURE.md、CROSS_LANGUAGE_EVALUATION.md、CROSS_LANGUAGE_ERROR_ANALYSIS.md、TRANSLATION_REVIEW.csv、MODEL_COMPARISON.md、本报告。全部配置与原始结果存data/evaluation/cross-language-v052；数据/模型/日志忽略Git，需要本地另备份。最终公开评测证据另打包为data/evaluation/v052-evidence-bundle.zip（不含私人论文、账号库、密钥、模型权重或向量索引），其SHA保存logs/v052-evidence-bundle.json。
''')
    manifest=ROOT/'logs/v052-modified-files.json'
    if manifest.exists():
        with (ROOT/'V052_DELIVERY_REPORT.md').open('a',encoding='utf-8') as output:
            output.write('\n## 本轮修改和新增文件\n\n'+ '\n'.join('- '+name for name in json.loads(manifest.read_text(encoding='utf-8')))+'\n')
    print(json.dumps(verification,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
