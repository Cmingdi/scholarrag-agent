"""Restartable local PDF ingestion and document-scoped hybrid retrieval."""
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter
from core import research_store as catalog
from core.vector_database import get_embeddings
from utils.logger import logger, safe_error

executor = None
write_lock = threading.RLock()


@lru_cache(maxsize=1)
def vector_store():
    from langchain_chroma import Chroma
    return Chroma(collection_name='research_v1', persist_directory=str(catalog.DATA_ROOT / 'chroma'),
                  embedding_function=get_embeddings('deepseek'))


def start_worker():
    global executor
    executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='pdf-index')
    with catalog.db() as c:
        rows = c.execute("SELECT id,doc_id FROM jobs WHERE status IN ('queued','processing') ORDER BY created").fetchall()
        c.execute("UPDATE jobs SET status='queued',updated=? WHERE status='processing'", (time.time(),))
    for row in rows:
        executor.submit(index_document, row['id'], row['doc_id'])
    from core.scholar_store import initialize
    from core.scholar_figures import scan_document
    initialize()
    with catalog.db() as c:
        pending_figures = c.execute('''SELECT d.id FROM documents d LEFT JOIN scholar_scans s ON s.paper_id=d.id
            WHERE d.status='ready' AND (s.paper_id IS NULL OR s.status='processing')''').fetchall()
    for item in pending_figures: executor.submit(scan_document, item['id'])
    import os
    if os.getenv('RAG_CROSS_LANGUAGE_MODE','off') in {'multilingual','dual'}:
        with catalog.db() as c:ready=c.execute("SELECT id FROM documents WHERE status='ready'").fetchall()
        for item in ready:executor.submit(index_multilingual,item['id'])


def index_multilingual(doc_id):
    """Optional independent local index; failure never marks old ingestion failed."""
    try:
        from core.cross_language import ensure_index
        doc=catalog.document(doc_id)
        if doc['status']=='ready':ensure_index([doc])
    except Exception as error:
        logger.warning('Optional multilingual indexing pending: document=%s category=%s',doc_id,type(error).__name__)


def stop_worker():
    if executor:
        executor.shutdown(wait=True, cancel_futures=True)


def enqueue(doc_id):
    with catalog.db() as c:
        c.execute('BEGIN IMMEDIATE')
        active = c.execute("SELECT id FROM jobs WHERE doc_id=? AND status IN ('queued','processing')", (doc_id,)).fetchone()
        if active:
            return active['id']
        identifier, now = catalog.uid(), time.time()
        c.execute('INSERT INTO jobs(id,doc_id,status,created,updated) VALUES(?,?,?,?,?)', (identifier, doc_id, 'queued', now, now))
        c.execute("UPDATE documents SET status='queued',error=NULL,updated=? WHERE id=?", (now, doc_id))
    if executor is None:
        raise RuntimeError('Index worker is not running')
    executor.submit(index_document, identifier, doc_id)
    return identifier


def section_hint(text):
    lower = text.lower()
    groups = [('methods', ('participants', 'cohort', 'inclusion', 'exclusion', 'recruited', 'methods', '纳入', '招募', '队列')),
              ('limitations', ('limitation', 'bias', '局限', '偏倚')),
              ('validation', ('external validation', 'cross-validation', '外部验证'))]
    return next((name for name, terms in groups if any(t in lower for t in terms)), 'general')


def update_job(job_id, progress):
    with catalog.db() as c:
        c.execute("UPDATE jobs SET status='processing',progress=?,updated=? WHERE id=?", (progress, time.time(), job_id))


def index_document(job_id, doc_id):
    try:
        info = catalog.document(doc_id)
        if info['status'] == 'deleted':
            raise ValueError('文档已移入回收站')
        with catalog.db() as c:
            c.execute("UPDATE documents SET status='processing',updated=? WHERE id=? AND status!='deleted'", (time.time(), doc_id))
        update_job(job_id, 5)
        from core.pdf_runtime import extract_pages
        splitter = RecursiveCharacterTextSplitter(chunk_size=900, chunk_overlap=120,
                                                  separators=['\n\n', '\n', '。', '. ', ' ', ''])
        items = []
        pages=extract_pages(catalog.pdf_path(doc_id))
        page_count=len(pages)
        for page_number,text in pages:
            for text_chunk in splitter.split_text(text):
                items.append({'id':f'{doc_id}:{len(items)}','doc_id':doc_id,'page':page_number,'text':text_chunk,'section':section_hint(text_chunk)})
                if len(items)>25_000:raise ValueError('文本块过多，请拆分PDF')
        if not items:
            raise ValueError('没有可提取文本；扫描版 PDF 需要先 OCR。此版本不把空索引标为成功。')
        if len(items) > 25_000:
            raise ValueError('文本块过多，请拆分 PDF')
        update_job(job_id, 30)
        with write_lock:
            store = vector_store()
            store.delete(where={'doc_id': doc_id})
            for offset in range(0, len(items), 48):
                if catalog.document(doc_id)['status'] == 'deleted':
                    raise ValueError('文档已移入回收站，入库取消')
                batch = items[offset:offset+48]
                store.add_documents([Document(page_content=item['text'], metadata={
                    'doc_id': doc_id, 'kb_id': info['kb_id'], 'filename': info['filename'],
                    'page': item['page'], 'section': item['section'], 'chunk_id': item['id']}) for item in batch], ids=[item['id'] for item in batch])
                update_job(job_id, 30 + int(60 * (offset + len(batch)) / len(items)))
            if not catalog.replace_chunks(doc_id, items, page_count):
                raise ValueError('文档已移入回收站，入库取消')
        with catalog.db() as c:
            c.execute("UPDATE jobs SET status='ready',progress=100,error=NULL,updated=? WHERE id=?", (time.time(), job_id))
        from core.scholar_figures import scan_document
        scan_document(doc_id)
        import os
        if executor and os.getenv('RAG_CROSS_LANGUAGE_MODE','off') in {'multilingual','dual'}:executor.submit(index_multilingual,doc_id)
        logger.info('Research indexing complete: document=%s chunks=%s', doc_id, len(items))
    except Exception as error:
        message = safe_error(error)[:1500]
        logger.error('Research indexing failed: document=%s error=%s', doc_id, message)
        with catalog.db() as c:
            c.execute("UPDATE jobs SET status='error',error=?,updated=? WHERE id=?", (message, time.time(), job_id))
            c.execute("UPDATE documents SET status='error',error=?,updated=? WHERE id=? AND status!='deleted'", (message, time.time(), doc_id))


def retrieve_v040(query, documents, mode='qa', keywords=''):
    """RRF merges vector and FTS rankings. Comparison reserves slots per paper."""
    ids = [d['id'] for d in documents]
    names = {d['id']: d for d in documents}
    candidate = {}
    scores = {}
    methods = mode == 'methods' or any(t in query for t in ('队列', '纳入', '招募', '研究设计'))
    expansion = 'participants cohort recruitment inclusion exclusion study design methods' if methods else ''
    lexical_query = query + ' ' + keywords + ' ' + expansion
    groups = [[identifier] for identifier in ids] if mode == 'compare' else [ids]
    store = vector_store()
    with write_lock:
        for group in groups:
            vectors = store.similarity_search(query, k=16 if mode == 'compare' else 32, filter={'doc_id': {'$in': group}})
            lexical = catalog.lexical_search(lexical_query, group, 32)
            for rank, item in enumerate(lexical):
                candidate[item['id']] = item
                scores[item['id']] = scores.get(item['id'], 0) + 1 / (60 + rank + 1)
            # Chroma Document.id holds the deterministic chunk ID in this integration.
            for rank, doc in enumerate(vectors):
                identifier = doc.id or doc.metadata.get('chunk_id')
                if identifier:
                    candidate.setdefault(identifier, {'id': identifier, 'doc_id': doc.metadata['doc_id'],
                        'page': doc.metadata['page'], 'section': doc.metadata.get('section', 'general'), 'text': doc.page_content})
                    scores[identifier] = scores.get(identifier, 0) + 1 / (60 + rank + 1)
        if methods:
            for identifier, item in candidate.items():
                if item['section'] == 'methods':
                    scores[identifier] *= 1.2
        ranked = sorted(candidate, key=lambda key: scores[key], reverse=True)
        chosen = []
        if mode == 'compare':
            for doc_id in ids:
                chosen.extend([key for key in ranked if candidate[key]['doc_id'] == doc_id][:3])
        else:
            chosen = ranked[:10]
        result = []
        for number, key in enumerate(chosen, 1):
            item = candidate[key]
            result.append({**item, 'source_id': f'S{number}', 'filename': names[item['doc_id']]['filename'],
                           'version': names[item['doc_id']]['version'], 'fusion_score': round(scores[key], 6)})
        return result


def retrieve(query, documents, mode='qa', keywords='',owner_id=''):
    from core.scholar_retrieval import retrieve as routed_retrieve
    from core.cross_language import chinese
    import os
    if chinese(query) and os.getenv('RAG_CROSS_LANGUAGE_MODE','off')!='off' and os.getenv('RAG_CROSS_DEFAULT_RERANK','false')=='true' and mode not in {'neural','compare_neural'}:
        mode='compare_neural' if mode=='compare' else 'neural'
    return routed_retrieve(query, documents, mode, keywords,owner_id=owner_id)


def retrieve_review(topic, documents,owner_id=''):
    """Stratified retrieval across papers AND research dimensions, not one top-k."""
    facets = [
        ('研究目的与发现', 'abstract objective main findings results conclusions'),
        ('研究设计与样本', 'methods participants cohort recruitment inclusion exclusion study design'),
        ('验证与局限', 'validation performance limitations bias generalizability future work'),
    ]
    selected = []
    for document in documents:
        seen = set()
        pools = [(label, retrieve(topic + ' ' + query, [document], 'methods' if '样本' in label else 'qa',owner_id=owner_id))
                 for label, query in facets]
        # Round robin preserves at least one candidate from every available facet.
        for rank in range(10):
            for label, pool in pools:
                if rank < len(pool) and pool[rank]['id'] not in seen and len(seen) < 8:
                    item = dict(pool[rank], review_facet=label)
                    seen.add(item['id'])
                    selected.append(item)
    for number, item in enumerate(selected, 1):
        item['source_id'] = f'S{number}'
    return selected
