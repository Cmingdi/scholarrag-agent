"""Local caption/metadata figure index. It is not a visual embedding index."""
import hashlib
import json
import re
import time
from fastapi import HTTPException
from core import research_store as catalog
from core.pdf_runtime import pdf_task

CAPTION = re.compile(r'^\s*(Figure|Fig\.?|Table|图|表)\s*(\d+[a-z]?)(?![0-9a-z])[\s.:：–-]*(.*)', re.I | re.S)


def area(rect):
    return rect.width * rect.height


def scan_document(doc_id):
    from core.scholar_store import initialize
    initialize()
    doc = catalog.document(doc_id)
    if doc['status'] != 'ready': return {'status': 'not_ready'}
    with catalog.db() as c:
        c.execute('INSERT OR REPLACE INTO scholar_scans VALUES(?,?,?,?,?,?)',
                  (doc_id, doc['sha256'], 'processing', 0, None, time.time()))
    try:
        result = inspect_document(doc_id)
        with catalog.db() as c:
            c.execute("UPDATE scholar_scans SET status='ready',figures=?,updated=? WHERE paper_id=?", (result['figures'], time.time(), doc_id))
        return result
    except Exception as error:
        with catalog.db() as c:
            c.execute("UPDATE scholar_scans SET status='error',error=?,updated=? WHERE paper_id=?", (type(error).__name__, time.time(), doc_id))
        return {'status': 'error', 'error_type': type(error).__name__}


@pdf_task
def inspect_document(doc_id):
    import fitz
    from core.scholar_store import initialize
    initialize()
    doc = catalog.document(doc_id)
    results = []
    with fitz.open(catalog.pdf_path(doc_id)) as pdf:
        page_blocks=[[(number,b) for b in page.get_text('blocks') if b[6]==0] for number,page in enumerate(pdf,1)]
        metadata = {key: value for key, value in {'title': pdf.metadata.get('title'), 'authors': pdf.metadata.get('author')}.items() if value}
        first = '\n'.join(pdf[i].get_text() for i in range(min(2, len(pdf))))
        doi = re.search(r'10\.\d{4,9}/[-._;()/:A-Z0-9]+', first, re.I)
        if doi: metadata['doi'] = doi.group().rstrip('.,;')
        # Year/journal are not guessed from arbitrary bibliography entries.
        with catalog.db() as c:
            c.execute('INSERT OR IGNORE INTO scholar_metadata VALUES(?,?,?,?)',
                (doc_id, json.dumps(metadata, ensure_ascii=False), json.dumps({'method': 'pdf_properties_and_first_pages', 'status': 'needs_review'}), time.time()))
        for number, page in enumerate(pdf, 1):
            blocks = [b for b in page.get_text('blocks') if b[6] == 0]
            for block in blocks:
                text = block[4].strip()
                match = CAPTION.match(text)
                if not match: continue
                kind = 'table' if match.group(1).lower() in {'table', '表'} else 'figure'
                label = ('Table ' if kind == 'table' else 'Figure ') + match.group(2)
                caption_box = fitz.Rect(block[:4])
                candidates = []
                if kind == 'figure':
                    candidates += [fitz.Rect(item['bbox']) for item in page.get_image_info() if area(fitz.Rect(item['bbox'])) > 1500]
                    # Vector plots often contain no embedded raster image.
                    drawings = [item['rect'] for item in page.get_drawings() if area(item['rect']) > 20 and item['rect'].y1 <= caption_box.y0 + 8]
                    if drawings:
                        combined = fitz.Rect(drawings[0])
                        for rectangle in drawings[1:]: combined |= rectangle
                        if area(combined) > 1500: candidates.append(combined)
                else:
                    try: candidates += [fitz.Rect(t.bbox) for t in page.find_tables().tables]
                    except Exception: pass
                valid = [box for box in candidates if box.intersects(page.rect) and box.y1 <= caption_box.y1 + 20]
                box = min(valid, key=lambda box: abs(caption_box.y0 - box.y1)) if valid else page.rect
                status = 'candidate_crop_needs_review' if valid else 'page_fallback_needs_review'
                if valid: box = fitz.Rect(box.x0-30,box.y0-35,box.x1+30,box.y1+45)
                box &= page.rect
                identifier = 'F' + hashlib.sha256((doc['sha256'] + f':{number}:{label}:' + text).encode()).hexdigest()[:24]
                token=match.group(2)
                prefix=r'(?:Table|表)' if kind=='table' else r'(?:Figure|Fig\.?|图)'
                reference=re.compile(prefix+r'\s*'+re.escape(token)+r'(?![0-9a-z])',re.I)
                related = '\n'.join(f'[PDF page {pn}] '+b[4] for entries in page_blocks for pn,b in entries if reference.search(b[4]))[:5000]
                results.append((identifier, doc_id, number, label, kind, text[:6000], related, json.dumps(list(box)),
                                'pymupdf_caption_and_image_or_vector_geometry', status, 1, 1, time.time()))
    with catalog.db() as c:
        c.execute('UPDATE scholar_figures SET active=0 WHERE paper_id=?', (doc_id,))
        for row in results:
            manual=c.execute("SELECT id FROM scholar_figures WHERE paper_id=? AND page=? AND label=? AND caption=? AND method='human_crop' ORDER BY revision DESC LIMIT 1",(doc_id,row[2],row[3],row[5])).fetchone()
            if manual:
                c.execute('UPDATE scholar_figures SET active=1 WHERE id=?',(manual['id'],));continue
            existing = c.execute('SELECT method FROM scholar_figures WHERE id=?', (row[0],)).fetchone()
            if existing and existing['method'] == 'human_crop':
                c.execute('UPDATE scholar_figures SET active=1 WHERE id=?', (row[0],))
            else:
                c.execute('''INSERT INTO scholar_figures VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)
                    ON CONFLICT(id) DO UPDATE SET active=1''', row)
    return {'paper_id': doc_id, 'figures': len(results), 'pages_scanned': len(pdf) if not pdf.is_closed else doc['pages'],
            'method': 'caption/text/metadata index; no image embedding', 'all_crops_require_review': True}


def find(actor, kb_id, doc_ids, query='', limit=20):
    papers = catalog.resolve_scope(actor, kb_id, doc_ids)
    from core.scholar_retrieval import scoped_query
    papers,route=scoped_query(query,papers)
    if not papers:return []
    translation_note=None
    if not route['figure']:
        import os
        from core.cross_language import chinese,translate,enabled
        if chinese(query) and os.getenv('RAG_CROSS_LANGUAGE_MODE','off')!='off' and enabled('RAG_FIGURE_TRANSLATION_ENABLED'):
            translated=translate(query,actor['id'])
            if translated.get('english'):
                query=query+' '+translated['english'];translation_note=translated['status']
    ids = [d['id'] for d in papers]
    mapping = {d['id']: d for d in papers}
    with catalog.db() as c:
        rows = [dict(r) for r in c.execute('SELECT * FROM scholar_figures WHERE active=1 AND paper_id IN (' + ','.join('?' for _ in ids) + ')', ids)]
    terms = set(catalog.tokenize(query))
    exact = re.search(r'(figure|fig\.?|图|table|表)\s*(\d+[a-z]?)(?![0-9a-z])', query, re.I)
    for row in rows:
        if route['page'] and row['page']!=route['page']:
            row['score']=-1;continue
        bag = set(catalog.tokenize(row['caption'] + ' ' + row['related_text'] + ' ' + row['label'] + ' ' + mapping[row['paper_id']]['filename']))
        row['score'] = len(terms & bag) / max(1, len(terms))
        if exact:
            kind='table' if exact.group(1).lower() in {'table','表'} else 'figure'
            if row['kind']==kind and row['label'].split()[-1].lower()==exact.group(2).lower():row['score']+=2
            else:row['score']=-1
        row['filename'] = mapping[row['paper_id']]['filename']
        row['bbox'] = json.loads(row['bbox'])
        row['retrieval_method'] = 'caption_related_text_metadata_lexical'
        if translation_note:row['retrieval_method']+=';local_translation:'+translation_note
    rows.sort(key=lambda row: (-row['score'], row['paper_id'], row['page']))
    return [r for r in rows if r['score']>=0 and (not query or r['score']>0 or route['page'] is not None)][:limit]


def authorized(actor, identifier):
    with catalog.db() as c:
        row = c.execute('SELECT * FROM scholar_figures WHERE id=? AND active=1', (identifier,)).fetchone()
    if not row: raise HTTPException(404, '图表不存在或已重新提取')
    item = dict(row)
    doc = catalog.document(item['paper_id'])
    catalog.resolve_scope(actor, doc['kb_id'], [doc['id']])
    item['bbox'] = json.loads(item['bbox'])
    return item, doc


@pdf_task
def preview(actor, identifier):
    import fitz
    item, doc = authorized(actor, identifier)
    with fitz.open(catalog.pdf_path(doc['id'])) as pdf:
        page = pdf[item['page']-1]
        clip = fitz.Rect(item['bbox']) & page.rect
        return page.get_pixmap(matrix=fitz.Matrix(min(2, 1800 / max(clip.width, clip.height, 1)), min(2, 1800 / max(clip.width, clip.height, 1))), clip=clip, alpha=False).tobytes('png')


@pdf_task
def correct_crop(actor, identifier, bbox):
    import fitz
    import math
    if not all(math.isfinite(value) for value in bbox):raise HTTPException(422,'裁剪坐标必须为有限数值')
    item, doc = authorized(actor, identifier)
    catalog.require_base(actor, doc['kb_id'], write=True)
    with fitz.open(catalog.pdf_path(doc['id'])) as pdf:
        requested = fitz.Rect(bbox)
        page = pdf[item['page']-1]
        if requested.is_empty or not page.rect.contains(requested) or area(requested) < 100:
            raise HTTPException(422, '裁剪坐标必须位于页面内且面积足够')
    # New identity preserves old citation immutability; old evidence becomes stale.
    new_id = 'F' + catalog.uid()[:24]
    with catalog.db() as c:
        c.execute('UPDATE scholar_figures SET active=0 WHERE id=?', (identifier,))
        c.execute('INSERT INTO scholar_figures VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',
            (new_id, doc['id'], item['page'], item['label'], item['kind'], item['caption'], item['related_text'],
             json.dumps(bbox), 'human_crop', 'human_crop_confirmed', item['revision']+1, 1, time.time()))
    catalog.audit(actor, 'correct_figure_crop', doc['kb_id'], new_id)
    return {'figure_id': new_id, 'previous_figure_id': identifier}


@pdf_task
def panel_candidates(actor,identifier):
    """Suggest embedded-image regions and explicit panel-label anchors; no pixel inference."""
    import fitz
    item,doc=authorized(actor,identifier)
    with fitz.open(catalog.pdf_path(doc['id'])) as pdf:
        page=pdf[item['page']-1];parent=fitz.Rect(item['bbox']);regions=[];anchors=[]
        for image in page.get_image_info():
            box=fitz.Rect(image['bbox']) & parent
            if area(box)>1000 and area(box)<area(parent)*.95:regions.append({'bbox':list(box),'method':'embedded_image_intersection','status':'candidate_requires_review'})
        for block in page.get_text('blocks'):
            if block[6]!=0 or not fitz.Rect(block[:4]).intersects(parent):continue
            text=block[4].strip()
            if re.fullmatch(r'\(?[a-hA-H]\)?[.:]?',text):anchors.append({'label':text,'bbox':list(block[:4]),'status':'label_anchor_only_not_a_crop'})
    return {'figure_id':identifier,'regions':regions[:20],'panel_anchors':anchors[:30],
        'note':'仅嵌入图片候选与文字子图标签。矢量多子图不保证分离，请人工裁剪；未调用视觉模型。'}
