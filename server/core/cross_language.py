"""Local cross-language components. No network downloads or inference APIs at runtime."""
import gc
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from functools import lru_cache
from langchain_core.embeddings import Embeddings
from config.settings import PROJECT_ROOT
from core import research_store as catalog

MODEL_LOCK=threading.RLock()
INDEX_LOCK=threading.RLock()


def chinese(text):
    # Agent-generated Chinese routing labels are not the user's answer language.
    text=re.split(r'\n(?:明确研究对象|当前研究主题|明确图表编号)',text,maxsplit=1)[0]
    return bool(re.search(r'[\u3400-\u9fff]',text))
def enabled(name,default='true'):return os.getenv(name,default).lower()=='true'
def model_path(name):return PROJECT_ROOT/'data/models'/name


def manifest(name):
    path=model_path(name)/'download-complete.json'
    if not path.is_file():raise FileNotFoundError('Local model not prepared: '+name)
    return json.loads(path.read_text(encoding='utf-8'))


class E5Embeddings(Embeddings):
    """E5 requires distinct English query:/passage: prefixes even for Chinese."""
    def __init__(self):
        from sentence_transformers import SentenceTransformer
        manifest('e5-small')
        self.model=SentenceTransformer(str(model_path('e5-small')),device='cpu',local_files_only=True,trust_remote_code=False,model_kwargs={'use_safetensors':True})
        self.model.max_seq_length=512
        self.dimension=self.model.get_sentence_embedding_dimension()
        if self.dimension!=384:raise ValueError('Unexpected E5 dimension')
    def embed_documents(self,texts):
        with MODEL_LOCK:return self.model.encode(['passage: '+text for text in texts],batch_size=8,normalize_embeddings=True,show_progress_bar=False).tolist()
    def embed_query(self,text):
        with MODEL_LOCK:return self.model.encode(['query: '+text],normalize_embeddings=True,show_progress_bar=False)[0].tolist()


@lru_cache(maxsize=1)
def e5_embeddings():return E5Embeddings()


@lru_cache(maxsize=1)
def translation_model():
    import torch
    from transformers import MarianMTModel,MarianTokenizer
    path=model_path('zh-en-marian');info=manifest('zh-en-marian')
    # Transformers 4.57 + Torch >=2.6 loads official state dict with weights_only.
    if info['weight_file'].endswith('.bin') and tuple(map(int,torch.__version__.split('+')[0].split('.')[:2]))<(2,6):raise RuntimeError('Safe Torch state dict loader required')
    tokenizer=MarianTokenizer.from_pretrained(str(path),local_files_only=True)
    model=MarianMTModel.from_pretrained(str(path),local_files_only=True,trust_remote_code=False,use_safetensors=info['weight_file'].endswith('.safetensors')).to('cpu').eval()
    return tokenizer,model


def release_translation_model():
    translation_model.cache_clear();gc.collect()


def cache_connection():
    catalog.DATA_ROOT.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(catalog.DATA_ROOT/'translation-cache.sqlite3',timeout=30)
    c.execute('''CREATE TABLE IF NOT EXISTS translations(owner TEXT,query_hash TEXT,revision TEXT,
        original TEXT,english TEXT,status TEXT,warnings TEXT,updated REAL,PRIMARY KEY(owner,query_hash,revision))''')
    return c


def correct_translation(owner,original,english):
    if not owner or not english.strip() or chinese(english):raise ValueError('Correction requires an owner and English text')
    revision=manifest('zh-en-marian')['revision'];key=hashlib.sha256(original.encode()).hexdigest()
    with cache_connection() as c:
        c.execute('INSERT OR REPLACE INTO translations VALUES(?,?,?,?,?,?,?,?)',(owner,key,revision,original,english.strip(),'human_user_correction','[]',time.time()))


def translate(query,owner='',cache=True):
    if not chinese(query):return {'original':query,'english':query,'retrieval_query':query,'status':'english_passthrough','cached':False,'warnings':[]}
    if not enabled('RAG_TRANSLATION_ENABLED'):return {'original':query,'english':None,'status':'disabled','warnings':[]}
    key=hashlib.sha256(query.encode()).hexdigest();started=time.perf_counter()
    try:
        revision=manifest('zh-en-marian')['revision']
        if cache:
            with cache_connection() as c:
                row=c.execute('SELECT english,status,warnings FROM translations WHERE owner=? AND query_hash=? AND revision=?',(owner,key,revision)).fetchone()
            if row and row[1]!='failure':return {'original':query,'english':row[0],'retrieval_query':row[0],'status':row[1],'cached':True,'warnings':json.loads(row[2]),'revision':revision,'seconds':time.perf_counter()-started}
        import torch
        with MODEL_LOCK,torch.inference_mode():
            tokenizer,model=translation_model();inputs=tokenizer(query,return_tensors='pt',max_length=512,truncation=True)
            output=model.generate(**inputs,max_new_tokens=160,num_beams=2,do_sample=False)
            english=tokenizer.decode(output[0],skip_special_tokens=True).strip()
        if not english or chinese(english):raise ValueError('Empty/non-English translation')
        # Never silently lose an acronym, filename fragment or literal number.
        protected=list(dict.fromkeys(re.findall(r'[A-Za-z][A-Za-z0-9_+-]*|\d+(?:\.\d+)?%?',query)))
        missing=[term for term in protected if not re.search(r'(?<!\w)'+re.escape(term)+r'(?!\w)',english,re.I)]
        warnings=['原始术语补充：'+', '.join(missing)] if missing else []
        if missing:english+=' [original terms: '+', '.join(missing)+']'
        status='local_marian_unreviewed'
        if cache:
            with cache_connection() as c:c.execute('INSERT OR REPLACE INTO translations VALUES(?,?,?,?,?,?,?,?)',(owner,key,revision,query,english,status,json.dumps(warnings,ensure_ascii=False),time.time()))
        return {'original':query,'english':english,'retrieval_query':english,'status':status,'cached':False,'warnings':warnings,'revision':revision,'seconds':time.perf_counter()-started}
    except Exception as error:
        # Category only: never log query/document/key in an exception.
        if cache and 'revision' in locals():
            with cache_connection() as c:c.execute('INSERT OR REPLACE INTO translations VALUES(?,?,?,?,?,?,?,?)',(owner,key,revision,query,'','failure',json.dumps([type(error).__name__]),time.time()))
        return {'original':query,'english':None,'status':'failure','error_type':type(error).__name__,'warnings':['本地翻译失败，回退原问题或多语言检索。'],'seconds':time.perf_counter()-started}


def fingerprint():
    info=manifest('e5-small')
    return {'repo':info['repo'],'revision':info['revision'],'dimension':384,'query_prefix':'query: ','passage_prefix':'passage: ','normalize':True,'distance':'cosine'}


@lru_cache(maxsize=1)
def multilingual_store():
    from langchain_chroma import Chroma
    root=catalog.DATA_ROOT/'chroma-e5-small-v1';root.mkdir(parents=True,exist_ok=True);path=root/'embedding-fingerprint.json';info=fingerprint()
    if path.exists() and json.loads(path.read_text(encoding='utf-8'))!=info:raise ValueError('E5 index fingerprint mismatch; create a new separate index')
    if not path.exists():path.write_text(json.dumps(info,indent=2),encoding='utf-8')
    return Chroma(collection_name='research_e5_v1',persist_directory=str(root),embedding_function=e5_embeddings(),collection_metadata={'hnsw:space':'cosine'})


def ensure_index(documents):
    """Resume by per-chunk content hash; old English index is never modified."""
    from langchain_core.documents import Document
    with INDEX_LOCK:
        store=multilingual_store();written=0
        for doc in documents:
            with catalog.db() as c:chunks=[dict(row) for row in c.execute('SELECT * FROM chunks WHERE doc_id=? ORDER BY id',(doc['id'],))]
            current=store.get(where={'doc_id':doc['id']},include=['metadatas']);previous={key:meta.get('content_hash') for key,meta in zip(current['ids'],current['metadatas'])}
            changed=[dict(item,content_hash=hashlib.sha256(item['text'].encode()).hexdigest()) for item in chunks if previous.get(item['id'])!=hashlib.sha256(item['text'].encode()).hexdigest()]
            for offset in range(0,len(changed),16):
                batch=changed[offset:offset+16]
                store.add_documents([Document(page_content=item['text'],metadata={'doc_id':doc['id'],'kb_id':doc['kb_id'],'page':item['page'],'chunk_id':item['id'],'content_hash':item['content_hash']}) for item in batch],ids=[item['id'] for item in batch]);written+=len(batch)
            stale=set(previous)-{item['id'] for item in chunks}
            if stale:store.delete(ids=list(stale))
        return {'updated_chunks':written,'fingerprint':fingerprint()}


def retrieve_cross(query,documents,mode,owner,limit,trace):
    from core.research_index import vector_store,write_lock
    from core.scholar_retrieval import fuse,diversify,rerank
    option=os.getenv('RAG_CROSS_LANGUAGE_MODE','off');rankings={};translation=None
    trace.update(cross_language=option,original_query=query)
    if option in {'multilingual','dual'} and enabled('RAG_MULTILINGUAL_ENABLED'):
        trace['index']=ensure_index(documents)
        result=multilingual_store().similarity_search(query,k=64,filter={'doc_id':{'$in':[d['id'] for d in documents]}})
        ids=[d.id or d.metadata['chunk_id'] for d in result];active=catalog.get_chunks(ids)
        rankings['multilingual']=[active[key] for key in ids if key in active]
    if option in {'translation','dual'} and enabled('RAG_TRANSLATED_ROUTE_ENABLED'):
        translation=translate(query,owner)
        trace['translation']=translation
        if translation.get('english'):
            english=translation['retrieval_query']
            with write_lock:result=vector_store().similarity_search(english,k=64,filter={'doc_id':{'$in':[d['id'] for d in documents]}})
            ids=[d.id or d.metadata['chunk_id'] for d in result];active=catalog.get_chunks(ids)
            rankings['translated_vector']=[active[key] for key in ids if key in active]
            rankings['translated_lexical']=catalog.lexical_search(english,[d['id'] for d in documents],64)
    if not any(rankings.values()):raise RuntimeError('No cross-language candidates; use original retrieval fallback')
    weights={'multilingual':1.,'translated_vector':1.,'translated_lexical':1.}
    try:
        supplied=json.loads(os.getenv('RAG_CROSS_WEIGHTS','{}'))
        for name in weights:
            if name in supplied:
                value=float(supplied[name])
                if not 0<=value<=5:raise ValueError('Invalid weight')
                weights[name]=value
    except (ValueError,TypeError):trace['weight_warning']='invalid_cross_weights';weights={key:1. for key in rankings}
    if not any(weights.get(key,0)>0 for key in rankings):weights={key:1. for key in rankings}
    ranked=fuse(rankings,weights)
    # A Chinese original query is never silently passed to the English reranker.
    if mode in {'neural','compare_neural'}:
        if translation is None:translation=translate(query,owner);trace['translation']=translation
        if translation.get('english'):ranked,trace['reranker']=rerank(translation['retrieval_query'],ranked[:64])
        else:trace['reranker']={'status':'skipped_translation_failed','neural':False}
    selected=diversify(ranked,limit,cover_ids=[d['id'] for d in documents] if mode in {'compare','compare_neural'} else ())
    trace.update(weights=weights,input_counts={key:len(value) for key,value in rankings.items()},unique_candidates=len(ranked),selected=[{'chunk_id':s['id'],'doc_id':s['doc_id'],'page':s['page'],'ranks':s['retrieval_ranks'],'score':s['fusion_score']} for s in selected])
    names={d['id']:d for d in documents}
    return [dict(item,source_id=f'S{i}',filename=names[item['doc_id']]['filename'],version=names[item['doc_id']]['version']) for i,item in enumerate(selected,1)]
