"""Run Streamlit UI with a real local backend, without a cloud call."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'client'))
from streamlit.testing.v1 import AppTest

app = AppTest.from_file(str(ROOT / 'client' / 'app.py'), default_timeout=60).run()
assert not app.exception, str(app.exception)
provider = next(box for box in app.selectbox if box.key == 'model_provider')
assert 'Deepseek' in provider.options, provider.options
provider.select('Deepseek').run()
assert not app.exception, str(app.exception)
model = next(box for box in app.selectbox if box.key == 'model')
assert 'deepseek-flash' in model.options
model.select('deepseek-flash').run()
assert not app.exception, str(app.exception)
print('PASS: Streamlit renders and retrieves providers/models from the real FastAPI backend.')

from types import SimpleNamespace
from utils.api import upload_and_process_pdfs, get_vectorstore_similarity_search
sample = ROOT / 'data' / 'smoke' / 'synthetic-rag-test.pdf'
upload_and_process_pdfs('Deepseek', [SimpleNamespace(name=sample.name, type='application/pdf', data=sample.read_bytes())])
hits = get_vectorstore_similarity_search('Deepseek', 'Aurora access code')
assert any('ORCHID-7429' in hit['page_content'] for hit in hits)
print('PASS: actual frontend upload and retrieval helpers communicate with the real backend.')
