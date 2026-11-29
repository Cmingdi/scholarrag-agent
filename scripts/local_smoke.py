"""Live HTTP checks. Only a generated, non-user PDF is sent to localhost."""
import argparse
import json
import time
from pathlib import Path

import requests
from pypdf import PdfReader
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8000'


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--real', action='store_true', help='Call DeepSeek using only synthetic test context')
    args = parser.parse_args()
    deadline = time.monotonic() + 120
    while True:
        try:
            if requests.get(BASE + '/health', timeout=3).status_code == 200:
                break
        except requests.RequestException:
            pass
        if time.monotonic() > deadline:
            raise RuntimeError('Backend was not ready within 120 seconds; inspect logs/services.stderr.log')
        time.sleep(1)
    folder = ROOT / 'data' / 'smoke'
    folder.mkdir(parents=True, exist_ok=True)
    pdf = folder / 'synthetic-rag-test.pdf'
    c = canvas.Canvas(str(pdf))
    c.drawString(60, 790, 'Synthetic RAG Deployment Test - No User Data')
    c.drawString(60, 760, 'The Aurora laboratory access code is ORCHID-7429.')
    c.drawString(60, 730, 'The laboratory opens at 09:30 on Monday.')
    c.save()
    assert 'ORCHID-7429' in PdfReader(pdf).pages[0].extract_text()
    import fitz
    with fitz.open(pdf) as document:
        document[0].get_pixmap().save(str(folder / 'synthetic-rag-test.png'))
    results = {}
    for route in ('/health', '/docs', '/openapi.json', '/llm', '/llm/deepseek'):
        response = requests.get(BASE + route, timeout=30)
        assert response.status_code == 200, route
        results[route] = response.status_code
    response = requests.get('http://127.0.0.1:8501/_stcore/health', timeout=30)
    assert response.status_code == 200
    results['streamlit_health'] = response.text
    def post(route, **kwargs):
        response = requests.post(BASE + route, timeout=300, **kwargs)
        response.raise_for_status()
        data = response.json()
        assert data['status'] == 'success', data.get('message')
        return data['data']
    with pdf.open('rb') as stream:
        results['upload'] = post('/upload_and_process_pdfs',
                                 files={'files': ('synthetic-rag-test.pdf', stream, 'application/pdf')},
                                 data={'model_provider': 'deepseek'})
    count = requests.get(BASE + '/vector_store/count/deepseek', timeout=30).json()
    assert count['status'] == 'success' and count['data'] > 0
    results['chunk_count'] = count['data']
    hits = post('/vector_store/search', json={'model_provider': 'deepseek', 'query': 'Aurora access code'})
    assert any('ORCHID-7429' in hit['page_content'] for hit in hits)
    results['retrieval'] = 'PASS: ORCHID-7429 found with real local HuggingFace embeddings'
    bad = requests.post(BASE + '/upload_and_process_pdfs',
                        files={'files': ('bad.txt', b'not a pdf', 'text/plain')},
                        data={'model_provider': 'deepseek'}, timeout=30).json()
    assert bad['status'] == 'error'
    results['invalid_upload'] = 'PASS'
    if args.real:
        answer = post('/chat', json={'model_provider': 'deepseek', 'model_name': 'deepseek-flash',
                                     'message': 'What is the Aurora laboratory access code? Answer only the code.'})
        assert 'ORCHID-7429' in answer, 'Real response did not contain expected fact'
        results['real_deepseek'] = {'status': 'PASS', 'answer': answer}
    else:
        results['real_deepseek'] = 'NOT RUN: requires configured API key; rerun with --real'
    target = ROOT / 'logs' / ('smoke-real.json' if args.real else 'smoke-local.json')
    target.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding='utf-8')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
