"""Real Qwen-VL call using only a generated synthetic chart in an isolated catalog."""
import hashlib
import io
import json
import os
import sys
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
TEST_ROOT = ROOT / 'data' / 'research-tests' / ('vision-' + uuid4().hex)
os.environ.update(RAG_RESEARCH_DATA=str(TEST_ROOT), RAG_AUTH_MODE='accounts',
                  RAG_ADMIN_USERNAME='vision-test-admin', RAG_ADMIN_PASSWORD='Synthetic-Vision-Admin-42!')
sys.path.insert(0, str(ROOT / 'server'))
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from main import app
from core import research_store as catalog
from core.research_chat import content_text


def main():
    stream = io.BytesIO()
    chart = canvas.Canvas(stream, pagesize=(600, 600))
    chart.drawString(50, 560, 'SYNTHETIC CHART ONLY - NOT A REAL STUDY')
    chart.drawString(50, 530, 'Figure 1: Sample counts by group')
    chart.line(80, 100, 80, 450); chart.line(80, 100, 540, 100)
    chart.drawString(20, 470, 'Count')
    for x, value, label in [(150, 20, 'A'), (280, 40, 'B'), (410, 60, 'C')]:
        chart.setFillColorRGB(.14, .34, .85)
        chart.rect(x, 100, 65, value * 5, fill=1)
        chart.setFillColorRGB(0, 0, 0)
        chart.drawString(x + 20, 80, label)
        chart.drawString(x + 20, 110 + value * 5, str(value))
    chart.drawString(120, 35, 'No error bars or statistical test are provided.')
    chart.save()
    content = stream.getvalue()
    result_path = ROOT / 'logs' / 'research-v3-vision-real.json'
    with TestClient(app, base_url='http://127.0.0.1', client=('127.0.0.1', 50001), raise_server_exceptions=False) as client:
        response = client.post('/research/auth/login', json={'username': 'vision-test-admin', 'password': 'Synthetic-Vision-Admin-42!'})
        response.raise_for_status()
        headers = {'Authorization': 'Bearer ' + response.json()['token']}
        actor = client.get('/research/auth/me', headers=headers).json()
        kb = catalog.create_base(actor, 'Synthetic chart vision test')
        doc, _ = catalog.reserve_document(kb, 'synthetic-chart.pdf', hashlib.sha256(content).hexdigest(), content)
        with catalog.db() as c:
            c.execute("UPDATE documents SET status='ready',pages=1 WHERE id=?", (doc['id'],))
        def capture(message):
            text = content_text(message)
            (TEST_ROOT / 'synthetic-model-answer.txt').write_text(text, encoding='utf-8')
            return text
        with patch('core.research_vision.content_text', side_effect=capture):
            response = client.post('/research/vision/analyze', headers=headers,
                json={'document_id': doc['id'], 'page': 1, 'question': '请用中文读图，列出A/B/C三组数值，说明哪组最高，是否有误差线和显著性检验。每项事实标注[V1]。', 'consent': True})
        if response.status_code != 200:
            result_path.write_text(json.dumps({'status': 'FAILED', 'http_status': response.status_code,
                'note': 'Inspect safe local backend error category; no key or request image logged.', 'test_root': str(TEST_ROOT)}, ensure_ascii=False, indent=2), encoding='utf-8')
            raise RuntimeError(f'Qwen-VL real synthetic call failed: HTTP {response.status_code}')
        result = response.json()
        result_path.write_text(json.dumps({'status': 'RECEIVED', 'test_root': str(TEST_ROOT), 'result': result}, ensure_ascii=False, indent=2), encoding='utf-8')
        assert all(str(value) in result['answer'] for value in (20, 40, 60)), 'Synthetic chart values not correctly read'
        assert result['receipt']['valid_citations'] == 1 and '[V1]' in result['answer']
        result_path.write_text(json.dumps({'status': 'PASS', 'test_root': str(TEST_ROOT), 'result': result}, ensure_ascii=False, indent=2), encoding='utf-8')
        print('PASS: REAL Qwen-VL synthetic chart reads 20/40/60 with page citation; no user PDF sent.')


if __name__ == '__main__':
    main()
