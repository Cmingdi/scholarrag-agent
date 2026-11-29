"""Isolated acceptance checks. Generates synthetic papers; never reads user PDFs."""
import argparse
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
TEST_ROOT = ROOT / 'data' / 'research-tests' / uuid4().hex
TEST_ROOT.mkdir(parents=True)
os.environ.update(RAG_RESEARCH_DATA=str(TEST_ROOT), RAG_AUTH_MODE='accounts',
                  RAG_ADMIN_USERNAME='test-admin', RAG_ADMIN_PASSWORD='Synthetic-Only-42!Admin')
sys.path.insert(0, str(ROOT / 'server'))
from reportlab.pdfgen import canvas
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from main import app
from core import research_store as catalog


def pdf_bytes(title, lines):
    stream = io.BytesIO()
    c = canvas.Canvas(stream)
    c.drawString(50, 790, title + ' - SYNTHETIC TEST DATA')
    c.drawString(50, 760, 'Abstract: a synthetic study used only to test document isolation and citations.')
    c.showPage()
    c.drawString(50, 790, 'Methods - Participants and recruitment')
    for i, line in enumerate(lines): c.drawString(50, 760-25*i, line)
    c.save()
    return stream.getvalue()


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--real', action='store_true'); parser.add_argument('--real-review', action='store_true'); args = parser.parse_args()
    results = {}
    alpha = pdf_bytes('Study Alpha', ['The primary cohort included 86 participants recruited at Aurora Memory Clinic.',
        'Recruitment took place from 2018 to 2020. People younger than 50 years were excluded.',
        'External validation was performed in a different cohort of 30 participants.'])
    beta = pdf_bytes('Study Beta', ['The primary cohort included 240 participants recruited at Borealis Hospital.',
        'Recruitment took place in 2021. Patients with prior surgery were excluded.',
        'The model was evaluated using five-fold cross-validation without an external cohort.'])
    (TEST_ROOT / 'alpha.pdf').write_bytes(alpha); (TEST_ROOT / 'beta.pdf').write_bytes(beta)
    def mark(name): results[name] = 'PASS'; print('PASS:', name, flush=True)
    with TestClient(app, base_url='http://127.0.0.1', client=('127.0.0.1', 50000)) as client:
        def call(method, path, token=None, expected=200, **kwargs):
            response = client.request(method, '/research' + path, headers={'Authorization': 'Bearer ' + token} if token else {}, **kwargs)
            assert response.status_code == expected, (path, response.status_code, response.text[:1200])
            return response
        def login(user, password):
            return call('POST', '/auth/login', json={'username': user, 'password': password}).json()['token']
        admin = login('test-admin', 'Synthetic-Only-42!Admin')
        passwords = {'writer': 'Synthetic-Writer-123!', 'reader': 'Synthetic-Reader-123!', 'outsider': 'Synthetic-Outsider-123!'}
        user_ids = {}
        for user, password in passwords.items():
            user_ids[user] = call('POST', '/users', admin, json={'username': user, 'password': password, 'role': 'viewer' if user == 'reader' else 'editor'}).json()['id']
        writer, reader, outsider = [login(user, passwords[user]) for user in passwords]
        kb = call('POST', '/knowledge-bases', writer, 201, json={'name': 'Synthetic research acceptance'}).json()['id']
        call('PUT', f'/knowledge-bases/{kb}/members', writer, json={'username': 'reader', 'role': 'viewer'})
        call('GET', f'/knowledge-bases/{kb}/documents', outsider, 403)
        call('POST', '/knowledge-bases', reader, 403, json={'name': 'forbidden'})
        call('POST', f'/knowledge-bases/{kb}/documents', reader, 403, files={'files': ('alpha.pdf', alpha, 'application/pdf')})
        mark('authentication and knowledge-base role isolation')
        uploaded = call('POST', f'/knowledge-bases/{kb}/documents', writer, 202,
            files=[('files', ('alpha.pdf', alpha, 'application/pdf')), ('files', ('beta.pdf', beta, 'application/pdf'))]).json()['documents']
        ids = [item['id'] for item in uploaded]
        def wait_ready(doc_ids):
            deadline = time.monotonic() + 180
            while True:
                docs = call('GET', f'/knowledge-bases/{kb}/documents', writer).json()
                chosen = [d for d in docs if d['id'] in doc_ids]
                assert not any(d['status'] == 'error' for d in chosen), chosen
                if len(chosen) == len(doc_ids) and all(d['status'] == 'ready' for d in chosen): return chosen
                assert time.monotonic() < deadline, chosen
                time.sleep(0.5)
        wait_ready(ids); mark('background ingestion with real local embeddings and page metadata')
        duplicate = call('POST', f'/knowledge-bases/{kb}/documents', writer, 202, files={'files': ('alpha.pdf', alpha, 'application/pdf')}).json()['documents'][0]
        assert duplicate['duplicate'] and duplicate['id'] == ids[0]
        mark('content deduplication')
        payload = {'knowledge_base_id': kb, 'document_ids': [ids[0]], 'message': 'primary cohort recruitment participants', 'mode': 'methods'}
        hits = call('POST', '/search', reader, json=payload).json()
        assert hits and all(h['doc_id'] == ids[0] for h in hits) and any(h['page'] == 2 and '86' in h['text'] for h in hits)
        compare = {**payload, 'document_ids': ids, 'mode': 'compare'}
        both = call('POST', '/search', writer, json=compare).json()
        assert {h['doc_id'] for h in both} == set(ids)
        mark('single-paper filtering and balanced two-paper evidence retrieval')
        call('POST', '/search', writer, 422, json={**payload, 'document_ids': []})
        other_kb = call('POST', '/knowledge-bases', outsider, 201, json={'name': 'Other private base'}).json()['id']
        call('POST', '/search', writer, 403, json={**payload, 'knowledge_base_id': other_kb})
        mark('empty scope and cross-base access fail closed')
        preview = call('GET', f'/documents/{ids[0]}/pages/2', reader)
        assert preview.content.startswith(b'\x89PNG')
        assert call('GET', f'/documents/{ids[0]}/file', reader).content == alpha
        mark('authorized original PDF and page preview')
        helper = call('POST', '/chat', reader, json={**payload, 'message': '我能挑选一篇PDF吗'}).json()
        assert helper['receipt']['intent'] == 'product_help'
        mark('product-operation questions do not enter document retrieval')
        fake = MagicMock()
        fake.ainvoke = AsyncMock(side_effect=[AIMessage(content='{"question":"Alpha 主体队列如何建立？","query":"Alpha primary cohort recruitment inclusion criteria","keywords":"cohort"}'),
                                              AIMessage(content='主体队列招募了 86 人。[S1] ![bad](https://example.invalid/image) 无效标号[S999]')])
        with patch('core.research_chat.get_llm', return_value=fake):
            result = call('POST', '/chat', writer, json=payload).json()
        assert result['receipt']['valid_citations'] > 0 and '[S999]' not in result['answer'] and '![' not in result['answer']
        convo = result['conversation_id']
        fake.ainvoke = AsyncMock(side_effect=[AIMessage(content='{"question":"Alpha 队列的纳入排除条件是什么？","query":"Alpha cohort inclusion exclusion recruitment","keywords":"methods"}'), AIMessage(content='招募条件见所选论文方法片段。[S1]')])
        with patch('core.research_chat.get_llm', return_value=fake):
            follow = call('POST', '/chat', writer, json={**payload, 'message': '具体一点', 'conversation_id': convo}).json()
        sent = json.loads(fake.ainvoke.call_args_list[0].args[0][1][1])
        assert sent['history'] and 'Alpha' in follow['receipt']['question']
        call('POST', '/chat', writer, 409, json={**payload, 'document_ids': ids, 'conversation_id': convo})
        mark('follow-up history, immutable scope, valid citation IDs and external-image suppression (mock LLM)')
        review = {**compare, 'mode': 'review', 'message': '围绕主体队列建立与验证策略，写一篇中文叙述性综述草稿，给出证据矩阵与研究空白。'}
        review_sources = call('POST', '/search', writer, json=review).json()
        assert {s['doc_id'] for s in review_sources} == set(ids)
        assert len({s['source_id'] for s in review_sources}) == len(review_sources)
        assert all(sum(s['doc_id'] == identifier for s in review_sources) <= 8 for identifier in ids)
        assert all(s.get('review_facet') for s in review_sources)
        fake.ainvoke = AsyncMock(side_effect=[AIMessage(content='{"question":"所选论文的队列与验证综述","query":"cohort design validation review","keywords":"methods"}'), AIMessage(content='## 综述草稿\n证据矩阵与综合见[S1]，仅为叙述性综述。')])
        with patch('core.research_chat.get_llm', return_value=fake):
            drafted = call('POST', '/chat', writer, json=review).json()
        assert drafted['receipt']['intent'] == 'review' and drafted['receipt']['valid_citations']
        assert '每篇最多8片段' in drafted['receipt']['strategy']
        assert drafted['receipt']['warnings'], 'Uncited papers must be flagged'
        mark('review stratified retrieval, unique citations, saved draft and missing-paper warning (mock LLM)')
        if args.real_review:
            real_review = call('POST', '/chat', writer, json=review).json()
            assert real_review['receipt']['intent'] == 'review'
            assert {s['doc_id'] for s in real_review['sources'] if s['cited']} == set(ids), real_review['answer']
            assert '86' in real_review['answer'] and '240' in real_review['answer']
            assert '综述' in real_review['answer'] and '系统综述' in real_review['answer']
            (TEST_ROOT / 'real-review.json').write_text(json.dumps(real_review, ensure_ascii=False, indent=2), encoding='utf-8')
            mark('REAL DeepSeek evidence-matrix narrative review covers both synthetic papers')
        vision = {'document_id': ids[0], 'page': 2, 'question': '描述此合成页面可见内容并标明局限', 'consent': False}
        call('POST', '/vision/analyze', reader, 422, json=vision)
        call('POST', '/vision/analyze', outsider, 403, json={**vision, 'consent': True})
        with patch.dict(os.environ, {'DASHSCOPE_API_KEY': ''}):
            assert not call('GET', '/vision/capability', reader).json()['configured']
            call('POST', '/vision/analyze', reader, 503, json={**vision, 'consent': True})
        mock_vision = MagicMock()
        mock_vision.ainvoke = AsyncMock(return_value=AIMessage(content='该合成页面包含招募与验证信息，未显示统计图。[V1]'))
        with patch.dict(os.environ, {'DASHSCOPE_API_KEY': 'synthetic-not-a-real-key', 'DASHSCOPE_BASE_URL': 'https://dashscope.aliyuncs.com/compatible-mode/v1'}), patch('core.research_vision.ChatOpenAI', return_value=mock_vision):
            observed = call('POST', '/vision/analyze', reader, json={**vision, 'consent': True}).json()
            call('POST', '/vision/analyze', reader, 422, json={**vision, 'page': 999, 'consent': True})
        image = mock_vision.ainvoke.call_args.args[0][1].content[1]['image_url']['url']
        import base64
        assert base64.b64decode(image.split(',', 1)[1]).startswith(b'\x89PNG')
        assert observed['sources'][0]['modality'] == 'image' and observed['receipt']['intent'] == 'vision'
        restored = call('GET', f"/conversations/{observed['conversation_id']}/messages", reader).json()
        assert restored[-1]['receipt']['intent'] == 'vision'
        with patch.dict(os.environ, {'DASHSCOPE_BASE_URL': 'https://example.invalid/compatible-mode/v1'}):
            call('GET', '/vision/capability', reader, 503)
        mark('vision consent, missing-key guard, ACL, page rendering, citation/history and endpoint allowlist (MOCK, no Qwen API call)')
        if args.real:
            real = call('POST', '/chat', writer, json={**compare, 'message': '比较这两篇合成论文的主体队列人数、招募地点以及外部验证。用中文回答。'}).json()
            assert '86' in real['answer'] and '240' in real['answer'] and re.search('[\u4e00-\u9fff]', real['answer']), real['answer']
            assert {s['doc_id'] for s in real['sources'] if s['cited']} == set(ids), real
            (TEST_ROOT / 'real-comparison.json').write_text(json.dumps(real, ensure_ascii=False, indent=2), encoding='utf-8')
            mark('REAL DeepSeek Chinese two-paper comparison with citations from both papers')
            real_follow = call('POST', '/chat', writer, json={**compare, 'message': '具体一点，分别说明排除条件', 'conversation_id': real['conversation_id']}).json()
            assert real_follow['receipt']['valid_citations'] > 0 and '排除' in real_follow['answer']
            mark('REAL DeepSeek follow-up retains comparison context')
        call('DELETE', f'/documents/{ids[0]}', writer)
        call('POST', '/search', writer, 409, json=payload)
        call('GET', f'/documents/{ids[0]}/file', reader, 410)
        old = call('GET', f'/conversations/{convo}/messages', writer).json()
        assert all('隐藏' in turn['answer'] for turn in old)
        call('POST', f'/documents/{ids[0]}/reindex', writer, 202)
        wait_ready([ids[0]])
        mark('soft delete excludes retrieval, hides stale answers, and restores idempotently')
        newer = pdf_bytes('Study Alpha Revised', ['The revised primary cohort included 100 participants at Aurora Memory Clinic.'])
        new_id = call('POST', f'/knowledge-bases/{kb}/documents', writer, 202, files={'files': ('alpha.pdf', newer, 'application/pdf')}).json()['documents'][0]['id']
        wait_ready([new_id])
        assert catalog.document(ids[0])['status'] == 'superseded' and catalog.document(new_id)['version'] == 2
        call('POST', '/search', writer, 409, json=payload)
        mark('same-name version replacement excludes the superseded version')
        call('DELETE', f'/knowledge-bases/{kb}/members/{user_ids["reader"]}', writer)
        call('GET', f'/documents/{ids[1]}/file', reader, 403)
        call('POST', f'/users/{user_ids["reader"]}/disable', admin)
        call('GET', '/auth/me', reader, 401)
        assert client.post('/chat', json={}).status_code == 410
        mark('permission revocation, account disable, and legacy-endpoint closure')
        for _ in range(6): call('POST', '/auth/login', expected=401, json={'username': 'outsider', 'password': 'wrong'})
        call('POST', '/auth/login', expected=429, json={'username': 'outsider', 'password': 'wrong'})
        mark('persistent login attempt rate limit')
        audit = call('GET', f'/knowledge-bases/{kb}/audit', writer).text
        assert 'Synthetic-Writer' not in audit and 'primary cohort included' not in audit and writer not in audit
        mark('audit excludes credentials and paper body')
    output = {'test_root': str(TEST_ROOT), 'real_api_requested': args.real, 'real_review_requested': args.real_review, 'results': results}
    (ROOT / 'logs' / 'research-acceptance.json').write_text(json.dumps(output, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(output, ensure_ascii=False, indent=2), flush=True)


if __name__ == '__main__': main()
