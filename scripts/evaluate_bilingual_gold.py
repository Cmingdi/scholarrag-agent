"""CPU-only retrieval against published human gold; Chinese translation is AI-derived."""
import argparse
import hashlib
import json
import os
import sqlite3
import sys
import time
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/evaluation/qasper-bilingual-v1'
# No inference/download provider may be consulted by this benchmark.
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',ANONYMIZED_TELEMETRY='False',TOKENIZERS_PARALLELISM='false')
sys.path.insert(0,str(ROOT/'server'))
from core.scholar_retrieval import classify,fuse,rerank
from core.research_store import tokenize
from core.scholar_eval import retrieval_metrics,percentile


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def score(ranked,annotations,k):
    groups=[set(a['paragraph_ids']) for a in annotations]
    union=set().union(*groups)
    result=retrieval_metrics(ranked,union,k)
    hit=set(ranked[:k]);result['complete_any_annotation']=int(any(group<=hit for group in groups))
    result['best_annotation_recall']=max(len(hit & group)/len(group) for group in groups)
    return result


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--split',choices=['dev','test'],required=True);parser.add_argument('--repeat-identical',action='store_true');args=parser.parse_args()
    frozen=json.loads((BASE/'freeze.json').read_text(encoding='utf-8'))
    for name,value in frozen['hashes'].items():assert sha(BASE/name)==value,('Dataset modified',name)
    for name,value in frozen['implementation_hashes'].items():assert sha(ROOT/name)==value,('Implementation modified after freeze',name)
    output=BASE/('results-'+args.split+'.json')
    if output.exists() and not args.repeat_identical:raise SystemExit('Split already evaluated; use --repeat-identical for exact reproduction, not a fresh independent test.')
    if args.split=='test':assert (BASE/'results-dev.json').exists(),'Run frozen development checks first'
    import torch
    torch.set_num_threads(4)
    from langchain_chroma import Chroma
    from langchain_core.documents import Document
    from langchain_text_splitters import RecursiveCharacterTextSplitter
    from core.vector_database import get_embeddings
    assert (ROOT/'data/models/all-MiniLM-L12-v2/download-complete.json').is_file()
    assert (ROOT/'data/models/ms-marco-MiniLM-L6-v2/model.safetensors').is_file()
    os.environ['RAG_RERANKER_PATH']=str(ROOT/'data/models/ms-marco-MiniLM-L6-v2')
    cases=[c for c in json.loads((BASE/'cases.bilingual.json').read_text(encoding='utf-8')) if c['split']==args.split]
    units=json.loads((BASE/'paragraphs.json').read_text(encoding='utf-8'))
    splitter=RecursiveCharacterTextSplitter(chunk_size=900,chunk_overlap=120,separators=['\n\n','\n','。','. ',' ',''])
    chunks=[]
    for unit in units:
        for index,text in enumerate(splitter.split_text(unit['text'])):
            chunks.append({'id':unit['id']+':C'+str(index),'doc_id':unit['paper_id'],'unit_id':unit['id'],'text':text})
    mapping={c['id']:c for c in chunks}
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
    db.execute('CREATE VIRTUAL TABLE evidence_fts USING fts5(terms,chunk_id UNINDEXED,paper_id UNINDEXED)')
    db.executemany('INSERT INTO evidence_fts VALUES(?,?,?)',[(' '.join(tokenize(c['text'])),c['id'],c['doc_id']) for c in chunks])
    vectors=Chroma(collection_name='bilingual_human_gold_v1',persist_directory=str(BASE/'chroma'),embedding_function=get_embeddings('deepseek'))
    existing=set(vectors.get(include=[])['ids']);assert existing<=set(mapping),'Unexpected benchmark index IDs'
    missing=[c for c in chunks if c['id'] not in existing]
    if missing:
        for offset in range(0,len(missing),64):
            batch=missing[offset:offset+64]
            vectors.add_documents([Document(page_content=c['text'],metadata={'doc_id':c['doc_id'],'chunk_id':c['id'],'paragraph_id':c['unit_id']}) for c in batch],ids=[c['id'] for c in batch])
            if offset%512==0:print('INDEX',min(offset+64,len(missing)),'/',len(missing),flush=True)
    rows=[];started=time.perf_counter()
    for case_index,case in enumerate(cases):
        for language in ('en','zh'):
            query=case['question_'+language];begin=time.perf_counter()
            documents=vectors.similarity_search(query,k=64,filter={'doc_id':case['paper_id']})
            vector=[mapping[d.id or d.metadata['chunk_id']] for d in documents]
            expansion=' participants recruitment inclusion exclusion study design' if classify(query)['type']=='methods' else ''
            terms=list(dict.fromkeys(tokenize(query+expansion)))[:32]
            expression=' OR '.join('"'+t.replace('"','""')+'"' for t in terms)
            ids=[row['chunk_id'] for row in db.execute('SELECT chunk_id FROM evidence_fts WHERE evidence_fts MATCH ? AND paper_id=? ORDER BY bm25(evidence_fts) LIMIT 64',(expression,case['paper_id']))] if terms else []
            lexical=[mapping[key] for key in ids];hybrid=fuse({'vector':vector,'lexical':lexical},frozen['weights'],rrf_k=60)
            shared=time.perf_counter()-begin;neural_begin=time.perf_counter();neural,neural_status=rerank(query,hybrid[:64])
            assert neural_status['status']=='applied',neural_status
            timings={'vector':shared,'hybrid':shared,'hybrid_neural':shared+time.perf_counter()-neural_begin}
            # Shared base timing is intentionally not a per-strategy isolated latency benchmark.
            for mode,selected in [('vector',vector),('hybrid',hybrid),('hybrid_neural',neural)]:
                ranked=list(dict.fromkeys(item['unit_id'] for item in selected))
                rows.append({'case_id':case['id'],'paper_id':case['paper_id'],'language':language,'query':query,'strategy':mode,
                    'gold_provenance':'published_human_annotation','translation_status':case['translation_status'] if language=='zh' else 'original_human_question',
                    'ranked_paragraphs':ranked[:10],'annotation_ids':[a['annotation_id'] for a in case['annotations']],
                    'gold_sets':[a['paragraph_ids'] for a in case['annotations']],
                    'candidate_counts':{'vector_chunks':len(vector),'lexical_chunks':len(lexical),'fused_chunks':len(hybrid)},
                    'metrics':{str(k):score(ranked,case['annotations'],k) for k in frozen['ks']},'pipeline_seconds':timings[mode]})
        if case_index%5==0:print('EVAL',args.split,case_index+1,'/',len(cases),flush=True)
    metrics={}
    for language in ('en','zh'):
        metrics[language]={}
        for mode in frozen['strategies']:
            selected=[r for r in rows if r['language']==language and r['strategy']==mode]
            metrics[language][mode]={str(k):{key:sum(r['metrics'][str(k)][key] for r in selected)/len(selected) for key in ('recall','mrr','ndcg','complete_any_annotation','best_annotation_recall')} for k in frozen['ks']}
    failures=[{'case_id':r['case_id'],'language':r['language'],'strategy':r['strategy'],'query':r['query'],'gold_sets':r['gold_sets'],'top3':r['ranked_paragraphs'][:3]} for r in rows if r['metrics']['3']['recall']<1]
    report={'status':'PASS','meaning':'benchmark execution completed; not a quality acceptance threshold','split':args.split,'cases':len(cases),'query_variants':len(cases)*2,'ranking_runs':len(rows),
        'metrics':metrics,'raw':rows,'failures_at_3':failures,'freeze_sha256':sha(BASE/'freeze.json'),'total_seconds':time.perf_counter()-started,
        'neural_pipeline_seconds':{'p50':percentile([r['pipeline_seconds'] for r in rows if r['strategy']=='hybrid_neural'],.5),'p95':percentile([r['pipeline_seconds'] for r in rows if r['strategy']=='hybrid_neural'],.95)},
        'latency_note':'warm model, shared vector/FTS time; excludes cold loading/indexing, not production P95',
        'gold_granularity':'paragraph; no fabricated PDF pages','english_gold':'published QASPER human evidence','chinese_gold':'same human evidence; AI-translated query equivalence not human reviewed',
        'paid_api_calls':0,'production_data_touched':False,'chunk_count':len(chunks),'new_local_human_labels':0}
    if output.exists():
        prior=json.loads(output.read_text(encoding='utf-8'));assert prior['metrics']==report['metrics'],'Exact repeat changed metrics'
        output=BASE/('results-'+args.split+'-repeat.json')
    output.write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    (ROOT/'logs'/('bilingual-'+args.split+'-summary.json')).write_text(json.dumps({k:v for k,v in report.items() if k not in {'raw','failures_at_3'}},ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({k:v for k,v in report.items() if k not in {'raw','failures_at_3','metrics'}},ensure_ascii=False,indent=2))

if __name__=='__main__':main()
