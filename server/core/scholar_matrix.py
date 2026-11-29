"""Editable, source-linked extraction matrix; unknown fields stay unknown."""
import json
import re
import time
import hashlib
from core import research_store as catalog

FIELDS = {
    'research_question': r'objective|aim\b|研究目的|研究问题',
    'design': r'design|prospective|retrospective|randomized|研究设计',
    'sample': r'participants|patients|sample|cohort|样本|队列',
    'data_source': r'dataset|recruited|hospital|clinic|数据集|招募',
    'methods': r'method|regression|model|方法|模型',
    'metrics': r'auc|accuracy|precision|recall|指标|准确',
    'results': r'result|improv|higher|lower|结果|提高|降低',
    'limitations': r'limitation|bias|uncertain|局限|偏倚',
}


def build(actor, kb_id, papers, sources, run_id=None):
    rows = []
    for paper in papers:
        evidence = [s for s in sources if s['doc_id'] == paper['id']]
        with catalog.db() as c: metadata = c.execute('SELECT fields FROM scholar_metadata WHERE paper_id=?', (paper['id'],)).fetchone()
        fields = {name: {'value': value, 'kind': 'metadata_requires_review', 'evidence_ids': []}
                  for name, value in (json.loads(metadata['fields']).items() if metadata else [])}
        for name, pattern in FIELDS.items():
            matches = [s for s in evidence if re.search(pattern, s['text'], re.I)]
            fields[name] = {'value': matches[0]['text'][:900] if matches else None,
                'kind': 'source_excerpt_requires_review' if matches else 'evidence_missing',
                'evidence_ids': [s['evidence_id'] for s in matches[:3]],
                'pages': sorted({s['page'] for s in matches[:3]})}
        from core.scholar_study import extract
        facts=extract(evidence)
        fields['explicit_study_facts']={'value':json.dumps(facts,ensure_ascii=False) if facts else None,
            'kind':'structured_excerpt_requires_review' if facts else 'evidence_missing',
            'evidence_ids':list(dict.fromkeys(f['evidence_id'] for f in facts if f['evidence_id']))}
        identifier = hashlib.sha256((run_id+paper['id']).encode()).hexdigest()[:32] if run_id else catalog.uid()
        with catalog.db() as c:
            c.execute('INSERT OR IGNORE INTO scholar_matrix VALUES(?,?,?,?,?,?,?,?,?)', (identifier, kb_id, paper['id'], actor['id'],
                json.dumps(fields,ensure_ascii=False), json.dumps([s['evidence_id'] for s in evidence]), 1, 'requires_review', time.time()))
        rows.append({'id': identifier, 'paper_id': paper['id'], 'filename': paper['filename'], 'fields': fields})
    return rows
