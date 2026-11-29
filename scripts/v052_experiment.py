"""Resumable local cross-language ablation with full candidate-stage logs."""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/evaluation/cross-language-v052'
os.environ.update(RAG_RESEARCH_DATA=str(BASE/'runtime'),HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',TOKENIZERS_PARALLELISM='false',ANONYMIZED_TELEMETRY='False')
sys.path.insert(0,str(ROOT/'server'))
from core.cross_language import translate,release_translation_model,E5Embeddings
from core.research_store import tokenize
from core.scholar_retrieval import fuse,rerank,classify
from core.scholar_eval import retrieval_metrics

GROUPS=['en_vector','en_hybrid','en_hybrid_enrerank','zh_vector','zh_hybrid','zh_english_rerank','zh_e5','zh_mt_english','zh_mt_enrerank','zh_dual','zh_dual_enrerank','zh_reference_english','zh_reference_enrerank','en_e5','zh_dual_w05','zh_dual_w2','zh_dual_no_lexical','zh_dual_no_translated_vector']


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def read(name):return json.loads((BASE/name).read_text(encoding='utf-8'))
def write(name,value):(BASE/name).write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
def score(ranked,case,k):
    sets=[set(a['paragraph_ids']) for a in case['annotations']];union=set().union(*sets)
    value=retrieval_metrics(ranked,union,k);hits=set(ranked[:k]);value['complete_any_annotation']=int(any(s<=hits for s in sets))
    return value


def chunks():
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    splitter=RecursiveCharacterTextSplitter(chunk_size=900,chunk_overlap=120,separators=['\n\n','\n','。','. ',' ',''])
    return [dict(id=p['id']+':C'+str(i),doc_id=p['paper_id'],unit_id=p['id'],text=text) for p in read('paragraphs.json') for i,text in enumerate(splitter.split_text(p['text']))]


def prepare_translations():
    cases=read('cases.json');new=json.loads((ROOT/'evaluation/v052_fresh_zh.json').read_text(encoding='utf-8'))
    fresh=[c for c in cases if c['split']=='fresh'];assert len(fresh)==len(new['translations'])==30
    for c,text in zip(fresh,new['translations']):c.update(question_zh=text,translation_status=new['status'])
    write('cases.json',cases)
    for i,case in enumerate(cases):
        path=BASE/'translations'/((case['id'])+'.json');path.parent.mkdir(exist_ok=True)
        if path.exists():continue
        result=translate(case['question_zh'],'evaluation',cache=True)
        path.write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
        if i%10==0:print('TRANSLATE',i+1,'/',len(cases),flush=True)
    release_translation_model()
    print('Translation stage complete; failures preserved.',flush=True)


def stores():
    from langchain_chroma import Chroma
    from core.vector_database import get_embeddings
    for name,folder in [('minilm','all-MiniLM-L12-v2'),('e5','e5-small')]:
        info=json.loads((ROOT/'data/models'/folder/'download-complete.json').read_text(encoding='utf-8'))
        expected={'model':info['repo'],'revision':info.get('revision',info.get('commit')),'dimension':384,'query_prefix':'query: ' if name=='e5' else '',
            'passage_prefix':'passage: ' if name=='e5' else '','distance':'cosine' if name=='e5' else 'l2'}
        target=BASE/('index-'+name);target.mkdir(exist_ok=True);record=target/'model-fingerprint.json'
        if record.exists():assert json.loads(record.read_text())==expected,'Index model mismatch'
        else:record.write_text(json.dumps(expected,indent=2),encoding='utf-8')
    return {'minilm':Chroma(collection_name='v052_minilm',persist_directory=str(BASE/'index-minilm'),embedding_function=get_embeddings('deepseek')),
            'e5':Chroma(collection_name='v052_e5',persist_directory=str(BASE/'index-e5'),embedding_function=E5Embeddings(),collection_metadata={'hnsw:space':'cosine'})}


def index():
    from langchain_core.documents import Document
    import psutil
    items=chunks();metadata={};start=time.perf_counter()
    for name,store in stores().items():
        existing=set(store.get(include=[])['ids']);assert existing<={c['id'] for c in items}
        missing=[c for c in items if c['id'] not in existing]
        for offset in range(0,len(missing),16):
            batch=missing[offset:offset+16]
            store.add_documents([Document(page_content=c['text'],metadata={'doc_id':c['doc_id'],'paragraph_id':c['unit_id'],'chunk_id':c['id']}) for c in batch],ids=[c['id'] for c in batch])
            if offset%256==0:print('INDEX',name,offset+len(batch),'/',len(missing),flush=True)
        metadata[name]={'chunks':len(items),'rss_bytes':psutil.Process().memory_info().rss,'directory_bytes':sum(p.stat().st_size for p in (BASE/('index-'+name)).rglob('*') if p.is_file())}
    write('index-metrics.json',{'indexes':metadata,'seconds':time.perf_counter()-start,'prefixes':{'e5_query':'query: ','e5_passage':'passage: '},'separate_indexes':True})


def run(split):
    import psutil
    started=time.perf_counter();indexes=stores();load_seconds=time.perf_counter()-started
    os.environ['RAG_RERANKER_PATH']=str(ROOT/'data/models/ms-marco-MiniLM-L6-v2')
    cases=[c for c in read('cases.json') if c['split']==split];mapping={c['id']:c for c in chunks()}
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row;db.execute('CREATE VIRTUAL TABLE fts USING fts5(terms,chunk_id UNINDEXED,paper_id UNINDEXED)')
    db.executemany('INSERT INTO fts VALUES(?,?,?)',[(' '.join(tokenize(c['text'])),c['id'],c['doc_id']) for c in mapping.values()])
    output=BASE/'runs'/split;output.mkdir(parents=True,exist_ok=True)
    code_hash=hashlib.sha256((ROOT/'scripts/v052_experiment.py').read_bytes()+(ROOT/'server/core/cross_language.py').read_bytes()+(ROOT/'server/core/scholar_retrieval.py').read_bytes()).hexdigest()
    if split!='dev':
        frozen=read('frozen-config.json');assert frozen['code_hash']==code_hash,'Implementation changed after freeze'
        assert frozen['cases_sha256']==sha(BASE/'cases.json')
    for i,case in enumerate(cases):
        path=output/(case['id']+'.json')
        if path.exists():assert json.loads(path.read_text())['code_hash']==code_hash;continue
        translation=json.loads((BASE/'translations'/(case['id']+'.json')).read_text(encoding='utf-8'))
        queries={'en':case['question_en'],'zh':case['question_zh'],'mt':translation.get('english')};channels={};times={};rerank_cache={}
        def candidates(language,model='minilm'):
            key=language+'_'+model
            if key not in channels:
                if not queries.get(language):return [],[]
                t=time.perf_counter();docs=indexes[model].similarity_search(queries[language],k=64,filter={'doc_id':case['paper_id']})
                channels[key]=[mapping[d.id or d.metadata['chunk_id']] for d in docs];times[key]=time.perf_counter()-t
            lexical_key=language+'_lexical'
            if lexical_key not in channels:
                t=time.perf_counter();query=queries[language]
                expansion=' participants recruitment inclusion exclusion study design' if classify(query)['type']=='methods' else ''
                terms=list(dict.fromkeys(tokenize(query+expansion)))[:32];expression=' OR '.join('"'+term.replace('"','""')+'"' for term in terms)
                ids=[r['chunk_id'] for r in db.execute('SELECT chunk_id FROM fts WHERE fts MATCH ? AND paper_id=? ORDER BY bm25(fts) LIMIT 64',(expression,case['paper_id']))] if terms else []
                channels[lexical_key]=[mapping[key] for key in ids];times[lexical_key]=time.perf_counter()-t
            return channels[key],channels[lexical_key]
        en,el=candidates('en');zh,zl=candidates('zh');ev,_=candidates('zh','e5');ee,_=candidates('en','e5');mt,ml=candidates('mt')
        eh=fuse({'vector':en,'lexical':el});zhh=fuse({'vector':zh,'lexical':zl});mh=fuse({'vector':mt,'lexical':ml})
        dual=fuse({'multilingual':ev,'translated_vector':mt,'translated_lexical':ml})
        definitions={'en_vector':(en,'en',False),'en_hybrid':(eh,'en',False),'en_hybrid_enrerank':(eh,'en',True),
            'zh_vector':(zh,'zh',False),'zh_hybrid':(zhh,'zh',False),'zh_english_rerank':(zhh,'zh',True),'zh_e5':(ev,'zh',False),
            'zh_mt_english':(mh,'mt',False),'zh_mt_enrerank':(mh,'mt',True),'zh_dual':(dual,'mt',False),'zh_dual_enrerank':(dual,'mt',True),
            'zh_reference_english':(eh,'en',False),'zh_reference_enrerank':(eh,'en',True),'en_e5':(ee,'en',False),
            'zh_dual_w05':(fuse({'multilingual':ev,'translated_vector':mt,'translated_lexical':ml},{'multilingual':.5}), 'mt',False),
            'zh_dual_w2':(fuse({'multilingual':ev,'translated_vector':mt,'translated_lexical':ml},{'multilingual':2.}), 'mt',False),
            'zh_dual_no_lexical':(fuse({'multilingual':ev,'translated_vector':mt}),'mt',False),
            'zh_dual_no_translated_vector':(fuse({'multilingual':ev,'translated_lexical':ml}),'mt',False)}
        rows=[]
        for group in GROUPS:
            before,language,use_neural=definitions[group];after=before;neural_seconds=0.;status={'status':'not_requested'}
            if use_neural and queries.get(language) and before:
                key=(queries[language],tuple(c['id'] for c in before[:64]))
                if key not in rerank_cache:
                    t=time.perf_counter();ranked,state=rerank(queries[language],before[:64]);rerank_cache[key]=(ranked,state,time.perf_counter()-t)
                after,status,neural_seconds=rerank_cache[key];assert status['status']=='applied',status
            elif use_neural:status={'status':'translation_failed_or_no_candidates'}
            ranked=list(dict.fromkeys(c['unit_id'] for c in after));pool=list(dict.fromkeys(c['unit_id'] for c in before[:64]));full=list(dict.fromkeys(c['unit_id'] for c in before))
            union=set().union(*(set(a['paragraph_ids']) for a in case['annotations']))
            if group.startswith('en_'):components=['en_e5'] if group=='en_e5' else ['en_minilm']+([] if group=='en_vector' else ['en_lexical'])
            elif group.startswith('zh_reference'):components=['en_minilm','en_lexical']
            elif group in {'zh_vector','zh_hybrid','zh_english_rerank'}:components=['zh_minilm']+([] if group=='zh_vector' else ['zh_lexical'])
            elif group=='zh_e5':components=['zh_e5']
            elif group.startswith('zh_mt'):components=['mt_minilm','mt_lexical']
            else:components=['zh_e5','mt_minilm','mt_lexical']
            translate_seconds=translation.get('seconds',0) if group.startswith(('zh_mt','zh_dual')) else 0
            rows.append({'group':group,'query_id':case['id'],'paper_id':case['paper_id'],'split':split,'original_chinese':case['question_zh'],
                'retrieval_query':queries.get(language),'translation_kind':'paired_reference_NOT_machine_translation' if group.startswith('zh_reference') else translation['status'] if group.startswith(('zh_mt','zh_dual')) else 'none',
                'ranked':ranked[:10],'candidate_paragraphs_before_truncation':full,'reranker_input_paragraphs':pool,'reranker_input_chunk_ids':[c['id'] for c in before[:64]],
                'candidate_recall':len(set(pool)&union)/len(union),'pretruncate_candidate_recall':len(set(full)&union)/len(union),
                'gold_sets':[a['paragraph_ids'] for a in case['annotations']],
                'metrics':{str(k):score(ranked,case,k) for k in (1,3,5,10)},'reranker_status':status,
                'component_seconds':{key:times.get(key,0) for key in components},'translation_measured_seconds':translate_seconds,'neural_seconds':neural_seconds,
                'pipeline_component_sum_seconds':sum(times.get(key,0) for key in components)+translate_seconds+neural_seconds,'rss_bytes':psutil.Process().memory_info().rss,
                'process_peak_bytes':getattr(psutil.Process().memory_info(),'peak_wset',psutil.Process().memory_info().rss)})
        record={'code_hash':code_hash,'model_load_seconds':load_seconds,'case':case['id'],'rows':rows,'channels':{key:[c['id'] for c in value] for key,value in channels.items()},'translation':translation,'pid':os.getpid()}
        path.write_text(json.dumps(record,ensure_ascii=False,indent=2),encoding='utf-8')
        if i%3==0:print('RUN',split,i+1,'/',len(cases),'rss_MB',round(psutil.Process().memory_info().rss/1e6),flush=True)
    records=[json.loads(path.read_text(encoding='utf-8')) for path in output.glob('*.json')];assert len(records)==len(cases)
    all_rows=[row for record in records for row in record['rows']];aggregate={}
    for group in GROUPS:
        selected=[r for r in all_rows if r['group']==group]
        aggregate[group]={str(k):{name:sum(r['metrics'][str(k)][name] for r in selected)/len(selected) for name in ('recall','mrr','ndcg','complete_any_annotation')} for k in (1,3,5,10)}
    write('results-'+split+'.json',{'status':'PASS','meaning':'execution, not quality gate','split':split,'groups':aggregate,'raw':all_rows,'code_hash':code_hash,'paid_api_calls':0,'latency_method':'measured local stage durations summed; shared computation and rerank cache reused across ablations, not independent wall time','extra_multilingual_reranker':'not_run_resource_budget'})


def freeze():
    results=read('results-dev.json');allowed=['zh_e5','zh_mt_english','zh_mt_enrerank','zh_dual','zh_dual_enrerank','zh_dual_w05','zh_dual_w2']
    # Highest dev recall, but prefer a cheaper non-neural option within .03 recall.
    best=max(results['groups'][name]['3']['recall'] for name in allowed)
    affordable=[name for name in allowed if results['groups'][name]['3']['recall']>=best-.03]
    priority=['zh_e5','zh_mt_english','zh_dual','zh_dual_w05','zh_dual_w2','zh_mt_enrerank','zh_dual_enrerank']
    selected=next(name for name in priority if name in affordable)
    config={'code_hash':results['code_hash'],'cases_sha256':sha(BASE/'cases.json'),'selection_rule':'dev recall within .03 of best; prefer lower-complexity route in predefined order; English routes untouched',
            'selected':selected,'dev_recall':results['groups'][selected]['3']['recall'],'all_groups':GROUPS,'seed':20261105,'old_test_exposed':True,'fresh_test_unseen_at_freeze':True}
    if (BASE/'frozen-config.json').exists():assert read('frozen-config.json')==config
    else:write('frozen-config.json',config)
    print(json.dumps(config,indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('phase',choices=['translate','index','dev','test','fresh','freeze']);arg=parser.parse_args()
    import torch
    torch.set_num_threads(4)
    {'translate':prepare_translations,'index':index,'dev':lambda:run('dev'),'test':lambda:run('test'),'fresh':lambda:run('fresh'),'freeze':freeze}[arg.phase]()
