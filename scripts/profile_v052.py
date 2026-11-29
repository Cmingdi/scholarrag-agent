"""Standalone CPU probes after ranking runs; no external API or generated answers."""
import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from uuid import uuid4

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/evaluation/cross-language-v052'
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',RAG_RESEARCH_DATA=str(BASE/'profile-runtime'),TOKENIZERS_PARALLELISM='false')
sys.path.insert(0,str(ROOT/'server'));sys.path.insert(0,str(ROOT/'scripts'))


def memory():
    import psutil
    value=psutil.Process().memory_info()
    return {'rss_bytes':value.rss,'peak_bytes':getattr(value,'peak_wset',value.rss)}


def model(kind):
    start=time.perf_counter()
    import torch
    torch.set_num_threads(4)
    from core.cross_language import E5Embeddings,translation_model,translate,manifest
    from core.scholar_retrieval import local_reranker
    if kind=='e5':
        item=E5Embeddings();load=time.perf_counter()-start;t=time.perf_counter();vector=item.embed_query('哪个数据集用于训练？');item.embed_documents(['The model was trained using a public dataset.'])
        details={'dimension':len(vector),'inference_seconds':time.perf_counter()-t,'revision':manifest('e5-small')['revision']}
    elif kind=='translation':
        translation_model();load=time.perf_counter()-start;t=time.perf_counter()
        value=translate('NCEL 在 2024 年使用了 40 个样本吗？','profile',cache=False)
        details={'translation':value,'inference_seconds':time.perf_counter()-t,'revision':manifest('zh-en-marian')['revision']}
    else:
        item=local_reranker(str(ROOT/'data/models/ms-marco-MiniLM-L6-v2'));load=time.perf_counter()-start;t=time.perf_counter()
        scores=item.predict([('How many participants?','The study included 40 participants.'),('How many participants?','The model uses dropout.')],show_progress_bar=False)
        details={'scores':[float(v) for v in scores],'inference_seconds':time.perf_counter()-t,'scope':'synthetic functional probe, not scholarly accuracy'}
    report={'kind':kind,'cold_model_and_library_load_seconds':load,**details,**memory(),'threads':4,'paid_api_calls':0}
    (BASE/('profile-model-'+kind+'.json')).write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))


def selected():
    import torch
    torch.set_num_threads(4)
    from langchain_chroma import Chroma
    from core.vector_database import get_embeddings
    from core.cross_language import translate,E5Embeddings
    from core.scholar_retrieval import fuse,rerank,classify
    from core.research_store import tokenize
    from v052_experiment import chunks
    choice=json.loads((BASE/'frozen-config.json').read_text())['selected'];items=chunks();mapping={c['id']:c for c in items}
    load_begin=time.perf_counter()
    english=Chroma(collection_name='v052_minilm',persist_directory=str(BASE/'index-minilm'),embedding_function=get_embeddings('deepseek'))
    e5=Chroma(collection_name='v052_e5',persist_directory=str(BASE/'index-e5'),embedding_function=E5Embeddings()) if choice in {'zh_e5','zh_dual','zh_dual_enrerank','zh_dual_w05','zh_dual_w2'} else None
    model_load=time.perf_counter()-load_begin;os.environ['RAG_RERANKER_PATH']=str(ROOT/'data/models/ms-marco-MiniLM-L6-v2')
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row;db.execute('CREATE VIRTUAL TABLE fts USING fts5(terms,chunk_id UNINDEXED,paper_id UNINDEXED)')
    db.executemany('INSERT INTO fts VALUES(?,?,?)',[(' '.join(tokenize(c['text'])),c['id'],c['doc_id']) for c in items])
    cases=[c for c in json.loads((BASE/'cases.json').read_text(encoding='utf-8')) if c['split']=='dev'][:5];records=[];namespace='profile-'+uuid4().hex
    for case in cases:
        for condition in ('en_default','zh_cache_miss','zh_cache_hit'):
            start=time.perf_counter();cpu=time.process_time();query=case['question_en'] if condition=='en_default' else case['question_zh'];channels={};translation=None
            if condition!='en_default' and choice!='zh_e5':translation=translate(query,namespace+case['id'])
            if condition!='en_default' and e5:
                result=e5.similarity_search(query,k=64,filter={'doc_id':case['paper_id']});channels['multilingual']=[mapping[d.id or d.metadata['chunk_id']] for d in result]
            english_query=query if condition=='en_default' else translation.get('english') if translation else None
            if english_query:
                result=english.similarity_search(english_query,k=64,filter={'doc_id':case['paper_id']});channels['translated_vector']=[mapping[d.id or d.metadata['chunk_id']] for d in result]
                expansion=' participants recruitment inclusion exclusion study design' if classify(english_query)['type']=='methods' else ''
                terms=list(dict.fromkeys(tokenize(english_query+expansion)))[:32];expression=' OR '.join('"'+t.replace('"','""')+'"' for t in terms)
                channels['translated_lexical']=[mapping[r['chunk_id']] for r in db.execute('SELECT chunk_id FROM fts WHERE fts MATCH ? AND paper_id=? ORDER BY bm25(fts) LIMIT 64',(expression,case['paper_id']))] if terms else []
            weight=.5 if choice=='zh_dual_w05' else 2. if choice=='zh_dual_w2' else 1.
            ranked=fuse(channels,{'multilingual':weight})
            if condition!='en_default' and choice.endswith('enrerank') and english_query:ranked,_=rerank(english_query,ranked[:64])
            records.append({'query_id':case['id'],'condition':condition,'wall_seconds':time.perf_counter()-start,'process_cpu_seconds':time.process_time()-cpu,
                'translation_cache_hit':translation.get('cached') if translation else None,'returned':len(ranked),**memory()})
    report={'selected':choice,'embedding_index_load_seconds':model_load,'records':records,'queries':5,'scope':'standalone known-paper retrieval, 5 fixed DEV questions; real CPU; no LLM or HTTP overhead','paid_api_calls':0,
        'note':'cache-miss first call includes MT/reranker cold loading; cache-hit is immediate repeat; small sample P95 is descriptive, not production SLA'}
    (BASE/'profile-selected.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2))

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('kind',choices=['e5','translation','reranker','selected']);args=parser.parse_args()
    selected() if args.kind=='selected' else model(args.kind)
