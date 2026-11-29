"""Additive Scholar schema. Raw evidence, claims and support assessments are distinct."""
import hashlib
import json
import re
import time
from fastapi import HTTPException
from core import research_store as catalog


def initialize():
    with catalog.db() as c:
        c.executescript('''
        CREATE TABLE IF NOT EXISTS scholar_sessions(
          conversation_id TEXT PRIMARY KEY REFERENCES conversations(id), state TEXT NOT NULL DEFAULT '{}',
          deleted INTEGER NOT NULL DEFAULT 0, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_evidence(
          evidence_id TEXT PRIMARY KEY, paper_id TEXT NOT NULL REFERENCES documents(id), page_number INTEGER NOT NULL,
          source_text TEXT NOT NULL, evidence_type TEXT NOT NULL, figure_or_table_id TEXT,
          extraction_method TEXT NOT NULL, content_hash TEXT NOT NULL, document_hash TEXT NOT NULL,
          location_status TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_claims(
          claim_id TEXT PRIMARY KEY, message_id INTEGER REFERENCES messages(id), claim_text TEXT NOT NULL,
          claim_kind TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_claim_links(
          claim_id TEXT NOT NULL REFERENCES scholar_claims(claim_id), evidence_id TEXT NOT NULL REFERENCES scholar_evidence(evidence_id),
          support_status TEXT NOT NULL, reviewer TEXT NOT NULL, reason TEXT NOT NULL, checks TEXT NOT NULL,
          PRIMARY KEY(claim_id,evidence_id));
        CREATE TABLE IF NOT EXISTS scholar_figures(
          id TEXT PRIMARY KEY, paper_id TEXT NOT NULL REFERENCES documents(id), page INTEGER NOT NULL,
          label TEXT NOT NULL, kind TEXT NOT NULL, caption TEXT NOT NULL, related_text TEXT NOT NULL,
          bbox TEXT NOT NULL, method TEXT NOT NULL, status TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
          active INTEGER NOT NULL DEFAULT 1, created REAL NOT NULL);
        CREATE INDEX IF NOT EXISTS scholar_figures_paper ON scholar_figures(paper_id,active);
        CREATE TABLE IF NOT EXISTS scholar_metadata(
          paper_id TEXT PRIMARY KEY REFERENCES documents(id), fields TEXT NOT NULL, provenance TEXT NOT NULL,
          updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_scans(paper_id TEXT PRIMARY KEY, document_hash TEXT NOT NULL,
          status TEXT NOT NULL, figures INTEGER NOT NULL DEFAULT 0, error TEXT, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_observations(id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
          figure_id TEXT NOT NULL REFERENCES scholar_figures(id), answer TEXT NOT NULL, source TEXT NOT NULL,
          model TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_collections(id TEXT PRIMARY KEY, kb_id TEXT NOT NULL,
          owner_id TEXT NOT NULL, name TEXT NOT NULL, scope TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_matrix(
          id TEXT PRIMARY KEY, kb_id TEXT NOT NULL, paper_id TEXT NOT NULL REFERENCES documents(id), owner_id TEXT NOT NULL,
          fields TEXT NOT NULL, evidence_ids TEXT NOT NULL, revision INTEGER NOT NULL DEFAULT 1,
          status TEXT NOT NULL, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_runs(
          id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, kb_id TEXT NOT NULL, conversation_id TEXT,
          request TEXT NOT NULL, status TEXT NOT NULL, result TEXT, error TEXT, cancel INTEGER NOT NULL DEFAULT 0,
          created REAL NOT NULL, updated REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_events(
          id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES scholar_runs(id),
          kind TEXT NOT NULL, payload TEXT NOT NULL, created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_run_messages(run_id TEXT PRIMARY KEY REFERENCES scholar_runs(id),
          message_id INTEGER UNIQUE NOT NULL REFERENCES messages(id));
        CREATE TABLE IF NOT EXISTS scholar_run_visual(run_id TEXT NOT NULL REFERENCES scholar_runs(id),
          figure_id TEXT NOT NULL, result TEXT NOT NULL, PRIMARY KEY(run_id,figure_id));
        CREATE TABLE IF NOT EXISTS scholar_traces(run_id TEXT PRIMARY KEY REFERENCES scholar_runs(id),
          model TEXT NOT NULL,prompt_version TEXT NOT NULL,prompt_hash TEXT NOT NULL,
          inputs TEXT NOT NULL,raw_output TEXT NOT NULL,usage TEXT NOT NULL,created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_assessments(id TEXT PRIMARY KEY,claim_id TEXT NOT NULL,
          owner_id TEXT NOT NULL,model TEXT NOT NULL,raw_output TEXT NOT NULL,format_complete INTEGER NOT NULL,created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_review_history(id TEXT PRIMARY KEY,claim_id TEXT NOT NULL,
          evidence_id TEXT NOT NULL,reviewer TEXT NOT NULL,status TEXT NOT NULL,reason TEXT NOT NULL,created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS scholar_model_usage(id TEXT PRIMARY KEY,owner_id TEXT NOT NULL,
          model TEXT NOT NULL,operation TEXT NOT NULL,usage TEXT NOT NULL,cost_estimate TEXT,created REAL NOT NULL);
        ''')


def owned_session(actor, identifier, allow_deleted=False):
    with catalog.db() as c:
        row = c.execute('''SELECT x.*,s.state,coalesce(s.deleted,0) AS deleted FROM conversations x
            LEFT JOIN scholar_sessions s ON x.id=s.conversation_id WHERE x.id=? AND x.owner_id=?''',
            (identifier, actor['id'])).fetchone()
    if not row or (row['deleted'] and not allow_deleted):
        raise HTTPException(404, '会话不存在或已归档')
    catalog.require_base(actor, row['kb_id'])
    item = dict(row)
    item['state'] = json.loads(item['state'] or '{}')
    item['scope'] = json.loads(item['scope'])
    return item


def update_state(identifier, state):
    with catalog.db() as c:
        c.execute('''INSERT INTO scholar_sessions(conversation_id,state,updated) VALUES(?,?,?)
            ON CONFLICT(conversation_id) DO UPDATE SET state=excluded.state,updated=excluded.updated''',
            (identifier, json.dumps(state, ensure_ascii=False), time.time()))


def evidence(source):
    doc = catalog.document(source['doc_id'])
    text = source['text']
    kind = source.get('modality', 'text')
    figure = source.get('figure_id')
    digest = hashlib.sha256((doc['sha256'] + ':' + str(source['page']) + ':' + kind + ':' + str(figure) + ':' + text).encode()).hexdigest()
    identifier = 'E' + digest[:24]
    status = 'located'
    if not 1 <= source['page'] <= doc['pages'] or doc['status'] != 'ready':
        status = 'stale'
    elif kind == 'text':
        chunks = catalog.get_chunks([source.get('id', '')])
        chunk = chunks.get(source.get('id'))
        if not chunk or chunk['doc_id'] != doc['id'] or chunk['text'] != text or chunk['page'] != source['page']:
            status = 'unverified'
    with catalog.db() as c:
        c.execute('INSERT OR IGNORE INTO scholar_evidence VALUES(?,?,?,?,?,?,?,?,?,?,?)',
            (identifier, doc['id'], source['page'], text, kind, figure,
             source.get('extraction_method', 'pymupdf_text' if kind == 'text' else 'page_render'),
             hashlib.sha256(text.encode()).hexdigest(), doc['sha256'], status, time.time()))
    return {**source, 'evidence_id': identifier, 'paper_id': doc['id'], 'page_number': source['page'],
            'evidence_type': kind, 'figure_or_table_id': figure, 'location_status': status}


def evidence_record(actor, identifier):
    with catalog.db() as c:
        row = c.execute('SELECT * FROM scholar_evidence WHERE evidence_id=?', (identifier,)).fetchone()
    if not row:
        raise HTTPException(404, '证据不存在')
    item = dict(row)
    doc = catalog.document(item['paper_id'])
    catalog.require_base(actor, doc['kb_id'])
    item['location_status'] = 'stale' if doc['status'] != 'ready' or doc['sha256'] != item['document_hash'] else item['location_status']
    if item.get('figure_or_table_id'):
        with catalog.db() as c:
            active = c.execute('SELECT active FROM scholar_figures WHERE id=?', (item['figure_or_table_id'],)).fetchone()
        if not active or not active['active']: item['location_status'] = 'stale'
    if item['location_status']!='stale' and hashlib.sha256(item['source_text'].encode()).hexdigest()!=item['content_hash']:item['location_status']='unverified'
    if item['location_status']=='located' and item['evidence_type']=='text':
        from core.scholar_quality import excerpt_check
        try:matches=excerpt_check(catalog.pdf_path(doc['id']),item['page_number'],item['source_text'])
        except Exception:matches=False
        item['excerpt_matches_pdf']=matches
        if not matches:item['location_status']='unverified'
    if item['location_status'] == 'stale':
        item['source_text'] = ''; item['note'] = '来源已删除、替换或图表重新裁剪，证据已失效'
    return item


def claims_for_result(result, message_id):
    """Deterministic source/number checks are NOT semantic entailment certification."""
    sources = {s['source_id']: s for s in result['sources']}
    claims = []
    from core.scholar_quality import claim_segments
    for sentence in claim_segments(result['answer']):
        cited = [sources[i] for i in re.findall(r'\[([SV]\d+)\]', sentence) if i in sources]
        if not cited or len(sentence.strip()) < 6:
            continue
        identifier = hashlib.sha256((str(message_id)+':'+sentence).encode()).hexdigest()[:32]
        numbers = set(re.findall(r'(?<![A-Za-z])\d+(?:\.\d+)?%?', re.sub(r'\[[SV]\d+\]', '', sentence)))
        missing = sorted(n for n in numbers if not any(n in s['text'] for s in cited if s['evidence_type'] == 'text'))
        causal = bool(re.search('导致|因而证明|因果|causes?', sentence, re.I))
        kind = 'model_synthesis_requires_review'
        with catalog.db() as c:
            c.execute('INSERT OR IGNORE INTO scholar_claims VALUES(?,?,?,?,?)', (identifier, message_id, sentence.strip(), kind, time.time()))
            for source in cited:
                from core.scholar_quality import numeric_check
                checks = {'source_location': source['location_status'], 'numbers_not_found_in_text': missing,
                          'numeric_units':numeric_check(sentence,'\n'.join(s['text'] for s in cited if s['evidence_type']=='text')),
                          'causal_language_needs_review': causal}
                state = '证据不足' if source['location_status'] != 'located' else '无法判断'
                reason = '程序只校验定位与字面数值；语义支持程度尚未审核。数值提示可能包含年份、序号或视觉读数，不是确定错误。'
                c.execute('INSERT OR IGNORE INTO scholar_claim_links VALUES(?,?,?,?,?,?)',
                          (identifier, source['evidence_id'], state, 'program_location_only', reason, json.dumps(checks, ensure_ascii=False)))
        claims.append({'claim_id': identifier, 'text': sentence.strip(), 'status': '无法判断',
                       'evidence_ids': [s['evidence_id'] for s in cited], 'number_warnings': missing, 'causal_warning': causal})
    return claims


def token_count(text):
    import tiktoken
    return len(tiktoken.get_encoding('cl100k_base').encode(text))


def record_usage(actor,model,operation,usage):
    from core.scholar_eval import configured_cost
    value=usage or {'unknown':True}
    cost=configured_cost(model,value,not bool(usage)) if usage else None
    with catalog.db() as c:
        c.execute('INSERT INTO scholar_model_usage VALUES(?,?,?,?,?,?,?)',(catalog.uid(),actor['id'],model,operation,json.dumps(value),json.dumps(cost),time.time()))


def bounded_memory(actor, conversation_id, budget=2400):
    if not conversation_id:
        return [], {}, 0
    session = owned_session(actor, conversation_id)
    with catalog.db() as c:
        rows = c.execute('SELECT question,answer,evidence FROM messages WHERE conversation_id=? ORDER BY id DESC', (conversation_id,)).fetchall()
    selected, used = [], 0
    for row in rows:
        turn = dict(row)
        references = json.loads(turn.pop('evidence'))
        # Stale papers must never be reintroduced as factual context.
        if any(catalog.document(s['doc_id'])['status'] != 'ready' for s in references): continue
        available = max(0, budget - used)
        if available < 80: break
        encoding = __import__('tiktoken').get_encoding('cl100k_base')
        question = turn['question']; answer = turn['answer']
        encoded = encoding.encode(answer)
        answer = encoding.decode(encoded[:max(0, available - token_count(question) - 20)])
        turn.update(answer=answer)
        cost = token_count(json.dumps(turn, ensure_ascii=False))
        if used + cost > budget: break
        selected.append(turn); used += cost
    return list(reversed(selected)), session['state'], used


def resolve_reference(question, papers, state):
    order = state.get('paper_order') or [p['id'] for p in papers]
    available = {p['id']: p for p in papers}
    # Explicit corrections take precedence over the negated earlier referent.
    corrected=re.split(r'不是.*?[，,；;]\s*(?:而?是|应该是)|(?:改为|更正为|我指的是)',question,maxsplit=1)[-1]
    corrected=re.split(r'\b(?:I mean|correct that to)\b',corrected,maxsplit=1,flags=re.I)[-1]
    match = re.search(r'第([一二三四五六七八九十]|\d+)篇', corrected)
    english_match=re.search(r'\b(first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|\d+(?:st|nd|rd|th)?)\s+(?:paper|article|study)\b',corrected,re.I)
    target = None
    names=[p['id'] for p in papers if p['filename'].casefold() in corrected.casefold()]
    if len(names)==1:target=names[0]
    figure_reference=re.search(r'刚才那张图|那张图|\b(?:that|this|previous) (?:figure|table)\b',question,re.I)
    if not target and not match and not english_match and figure_reference and len(set(state.get('last_figure_ids',[])))>1:
        return None,'上一轮涉及多张图，请明确论文和Figure/Table编号，不能仅说“那张图”。'
    if match and not target:
        value = match.group(1)
        index = int(value) if value.isdigit() else '一二三四五六七八九十'.index(value) + 1
        if index > len(order) or order[index-1] not in available:
            return None, '当前会话的论文顺序中没有这篇，请明确文件名。'
        target = order[index-1]
    elif english_match and not target:
        value=english_match.group(1).lower();number=re.match(r'\d+',value)
        index=int(number.group()) if number else ['first','second','third','fourth','fifth','sixth','seventh','eighth','ninth','tenth'].index(value)+1
        if index>len(order) or index<1 or order[index-1] not in available:return None,'The requested paper is outside this session. Please specify its filename.'
        target=order[index-1]
    elif not target and re.search(r'(?<!其)它|该论文|这篇|该研究|这项研究|刚才那张图|那张图|\b(?:its|it|this paper|that study|that figure|this figure|previous figure|that table)\b', question,re.I):
        target = state.get('current_paper_id')
        if not target or target not in available:
            return None, '“它/这篇/刚才那张图”指哪篇论文？请给出文件名或“第几篇”。'
    if target:
        question += '\n明确研究对象：' + available[target]['filename'] + '，paper_id=' + target
    last_figure=state.get('current_figure_label') if figure_reference and not re.search(r'(?:Figure|Table|图|表)\s*\d',question,re.I) else None
    if last_figure:question+='\n明确图表编号：'+last_figure
    return {'question': question, 'target_paper_id': target, 'paper_order': order,'figure_label':last_figure}, None
