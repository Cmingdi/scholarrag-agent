"""Query-routed, explainable local retrieval. Raw BM25/distance are never added."""
import hashlib
import json
import math
import os
import re
from functools import lru_cache
from pathlib import Path
from core import research_store as catalog


def classify(query):
    figure=re.search(r'(figure|fig\.?|table|图|表)\s*(\d+[a-z]?)(?![0-9a-z])',query,re.I)
    page=re.search(r'(?:第\s*(\d+)\s*页|\bpage\s+(\d+)\b|\bp\.\s*(\d+)\b)',query,re.I)
    doi=re.search(r'10\.\d{4,9}/[-._;()/:a-z0-9]+',query,re.I)
    kind='figure' if figure else 'page' if page else 'doi' if doi else 'methods' if re.search(r'方法|队列|纳入|招募|研究设计|\bmethods?\b|\bcohort\b',query,re.I) else 'numeric' if re.search(r'数值|样本量|多少|\bauc\b|\bsample size\b|\bhow many\b',query,re.I) else 'semantic'
    return {'type':kind,'figure':(('Table ' if figure.group(1).lower() in {'table','表'} else 'Figure ')+figure.group(2).lower()) if figure else None,
            'page':int(next(g for g in page.groups() if g)) if page else None,'doi':doi.group().rstrip('.,;').lower() if doi else None}


def scoped_query(query,documents):
    """Explicit filenames and DOI are hard scope constraints, never soft bonuses."""
    route=classify(query);selected=list(documents);matched=[d for d in selected if d['filename'].casefold() in query.casefold()]
    if matched:selected=matched
    if route['doi']:
        matches=[]
        with catalog.db() as c:
            for doc in selected:
                row=c.execute('SELECT fields FROM scholar_metadata WHERE paper_id=?',(doc['id'],)).fetchone()
                if row and str(json.loads(row['fields']).get('doi','')).lower()==route['doi']:matches.append(doc)
        selected=matches
    return selected,route


def identity(item):
    text=re.sub(r'\s+',' ',item.get('text','')).strip()
    # Benchmarks with published paragraph annotations have no physical PDF page.
    # Their explicit unit_id prevents inventing page numbers or collapsing units.
    location=item['unit_id'] if 'unit_id' in item else int(item['page'])
    return (item['doc_id'],location,hashlib.sha256(text.encode()).hexdigest())


def fuse(rankings,weights=None,strategy='rrf',rrf_k=60):
    if strategy not in {'rrf','rank_sum'}:raise ValueError('Unknown retrieval fusion strategy')
    candidates={};scores={};ranks={}
    for channel,items in rankings.items():
        weight=(weights or {}).get(channel,1.0);seen=set();rank=0
        for item in items:
            key=identity(item)
            if key in seen:continue
            seen.add(key);rank+=1;candidates.setdefault(key,dict(item));ranks.setdefault(key,{})[channel]=rank
            contribution=weight/(rrf_k+rank) if strategy=='rrf' else weight/rank
            scores[key]=scores.get(key,0)+contribution
    ordered=sorted(candidates,key=lambda key:(-scores[key],key))
    return [dict(candidates[key],fusion_score=scores[key],retrieval_ranks=ranks[key]) for key in ordered]


def diversify(items,limit,per_page=2,cover_ids=()):
    result=[];seen=set();pages={}
    def add(item):
        key=identity(item);page=key[:2]
        if key in seen or pages.get(page,0)>=per_page:return
        seen.add(key);pages[page]=pages.get(page,0)+1;result.append(item)
    for doc_id in cover_ids:
        first=next((item for item in items if item['doc_id']==doc_id),None)
        if first:add(first)
    for item in items:
        if len(result)>=limit:break
        add(item)
    return result[:limit]


@lru_cache(maxsize=1)
def local_reranker(path):
    # Opt-in local artifact only; never download a model or run remote model code.
    from sentence_transformers import CrossEncoder
    return CrossEncoder(path,local_files_only=True,trust_remote_code=False,device='cpu',model_kwargs={'use_safetensors':True})


def rerank(query,items):
    path=os.getenv('RAG_RERANKER_PATH','')
    if not path:return items,{'status':'disabled','neural':False}
    if not Path(path).is_absolute():
        from config.settings import PROJECT_ROOT
        path=str(PROJECT_ROOT/path)
    if not Path(path).is_dir():return items,{'status':'local_model_missing','neural':False}
    try:
        model=local_reranker(str(Path(path).resolve()))
        values=model.predict([(query,item['text'][:4000]) for item in items],batch_size=8,show_progress_bar=False)
        if len(values)!=len(items) or not all(math.isfinite(float(v)) for v in values):raise ValueError('Invalid reranker output')
        return sorted([dict(item,reranker_score=float(value)) for item,value in zip(items,values)],key=lambda item:-item['reranker_score']),{'status':'applied','neural':True}
    except Exception as error:
        return items,{'status':'fallback','neural':False,'error_type':type(error).__name__}


def retrieve(query,documents,mode='qa',keywords='',limit=12,explain=None,owner_id=''):
    from core.research_index import vector_store,write_lock
    papers,route=scoped_query(query,documents)
    trace={'version':'v050','route':route,'scope_count':len(papers),'strategy':os.getenv('RAG_FUSION_STRATEGY','rrf'),
           'score_semantics':'weighted reciprocal ranks; raw BM25 and vector distance are not comparable','candidate_limit':64}
    if trace['strategy'] not in {'rrf','rank_sum'}:trace['strategy']='rrf';trace['config_warning']='invalid_strategy_fallback'
    if not papers:
        trace['empty_reason']='exact_scope_not_found'
        if explain is not None:explain.update(trace)
        return []
    from core.cross_language import chinese,retrieve_cross
    if chinese(query) and os.getenv('RAG_CROSS_LANGUAGE_MODE','off') in {'translation','multilingual','dual'} and not route['page'] and not route['figure']:
        try:
            result=retrieve_cross(query,papers,mode,owner_id,limit,trace)
            if explain is not None:explain.update(trace)
            return result
        except Exception as error:
            trace['cross_language_fallback']={'error_type':type(error).__name__,'status':'original_retrieval'}
            if mode in {'neural','compare_neural'}:
                # Never silently feed raw Chinese to an English reranker after
                # the translation/multilingual route failed.
                mode='compare' if mode=='compare_neural' else 'qa'
                trace['cross_language_fallback']['reranker']='skipped_raw_chinese_english_model'
    ids=[p['id'] for p in papers];names={p['id']:p for p in papers};rankings={}
    if route['page'] or route['figure']:
        with catalog.db() as c:
            pages={identifier:{route['page']} for identifier in ids} if route['page'] else {}
            if route['figure']:
                rows=c.execute('SELECT paper_id,page FROM scholar_figures WHERE active=1 AND lower(label)=? AND paper_id IN ('+','.join('?' for _ in ids)+')',(route['figure'].lower(),*ids)).fetchall()
                found={}
                for row in rows:found.setdefault(row['paper_id'],set()).add(row['page'])
                pages={key:values & found.get(key,set()) for key,values in pages.items()} if pages else found
            exact=[]
            for identifier,page_set in pages.items():
                for page in sorted(page_set):exact.extend(dict(row) for row in c.execute('SELECT * FROM chunks WHERE doc_id=? AND page=? ORDER BY id',(identifier,page)))
        # Exact constraints never fall back silently to another page/figure.
        terms=set(catalog.tokenize(query));exact.sort(key=lambda item:-len(terms & set(catalog.tokenize(item['text']))))
        rankings={'exact':exact}
    else:
        with write_lock:
            vectors=vector_store().similarity_search(query,k=64,filter={'doc_id':{'$in':ids}})
        rankings['vector']=[{'id':d.id or d.metadata.get('chunk_id'),'doc_id':d.metadata['doc_id'],'page':d.metadata['page'],'section':d.metadata.get('section','general'),'text':d.page_content} for d in vectors]
        expansion=' participants recruitment inclusion exclusion study design' if route['type']=='methods' else ''
        rankings['lexical']=catalog.lexical_search(query+' '+keywords+expansion,ids,64)
    weights={'vector':1.0,'lexical':1.0,'exact':1.0}
    try:
        supplied=json.loads(os.getenv('RAG_FUSION_WEIGHTS','{}'))
        for key in weights:
            if key in supplied:
                value=float(supplied[key])
                if not math.isfinite(value) or not 0<=value<=5:raise ValueError('weights')
                weights[key]=value
    except (ValueError,TypeError):trace['config_warning']='invalid_weights_fallback';weights={'vector':1.,'lexical':1.,'exact':1.}
    if not any(weights.get(key,0)>0 for key in rankings):
        trace['config_warning']='zero_weights_fallback';weights={key:1.0 for key in rankings}
    ranked=fuse(rankings,weights,trace['strategy'])
    if mode in {'neural','compare_neural'}:ranked,trace['reranker']=rerank(query,ranked[:64])
    chosen=diversify(ranked,limit,cover_ids=ids if mode in {'compare','compare_neural'} else ())
    trace.update(weights=weights,input_counts={key:len(value) for key,value in rankings.items()},unique_candidates=len(ranked),selected=[{'doc_id':item['doc_id'],'page':item['page'],'chunk_id':item['id'],'ranks':item['retrieval_ranks'],'score':round(item['fusion_score'],8)} for item in chosen])
    if explain is not None:explain.update(trace)
    return [dict(item,source_id=f'S{i}',filename=names[item['doc_id']]['filename'],version=names[item['doc_id']]['version']) for i,item in enumerate(chosen,1)]
