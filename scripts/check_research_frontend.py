"""Live-backend UI acceptance; never sends PDFs or credentials to a third party."""
import json
import sys
from pathlib import Path

import requests
from dotenv import dotenv_values
from streamlit.testing.v1 import AppTest

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root / 'client'))
demo = json.loads((root / 'logs/research-demo.json').read_text(encoding='utf-8'))
app = AppTest.from_file(str(root / 'client/app.py'), default_timeout=60)
mode = requests.get('http://127.0.0.1:8000/research/auth/mode', timeout=10).json()['mode']
token = None
if mode == 'accounts':
    app.run()
    assert not app.exception and len(app.text_input) == 2 and not app.chat_input
    config = dotenv_values(root / '.env')
    login = requests.post('http://127.0.0.1:8000/research/auth/login',
        json={'username': config['RAG_ADMIN_USERNAME'], 'password': config['RAG_ADMIN_PASSWORD']}, timeout=15)
    login.raise_for_status()
    token = login.json()['token']
    app.session_state['research_token'] = token
try:
    app.session_state['research_kb'] = demo['knowledge_base_id']
    app.session_state['research_navigation'] = '阅读与问答'
    app.run()
    assert not app.exception and not app.error, [e.value for e in app.error]
    assert not app.tabs, 'Only active workspace should render; no ambiguous tabbed forms'
    assert len(app.radio(key='research_navigation').options) == 10
    app.radio(key='research_scope_kind').set_value('指定论文').run()
    ids = [d['id'] for d in demo['documents']]
    app.multiselect(key='research_selected_docs').set_value([ids[0]]).run()
    app.selectbox(key='research_mode').set_value('methods').run()
    assert not app.exception and not app.error and not app.chat_input[0].disabled
    app.multiselect(key='research_selected_docs').set_value(ids).run()
    app.selectbox(key='research_mode').set_value('compare').run()
    assert not app.chat_input[0].disabled
    app.multiselect(key='research_selected_docs').set_value([ids[0]]).run()
    assert app.chat_input[0].disabled and app.warning
    app.radio(key='research_navigation').set_value('综述写作').run()
    assert not app.exception and not app.error and not app.chat_input[0].disabled
    assert any('综述主题' in q.placeholder for q in app.chat_input)
    app.radio(key='research_navigation').set_value('文档库').run()
    assert not app.chat_input and app.get('file_uploader')
    app.radio(key='research_navigation').set_value('图表解读').run()
    assert not app.exception and not app.error
    assert app.number_input(key='research_vision_page').value == 1
    assert app.text_area and app.checkbox
    app.radio(key='research_navigation').set_value('历史会话').run()
    assert not app.exception and not app.error and not app.chat_input
    print('PASS: login, ten explicit workspaces, single/compare scope guards, review composer, upload-only library, vision consent/page picker, history navigation')
finally:
    if token:
        requests.post('http://127.0.0.1:8000/research/auth/logout', headers={'Authorization': 'Bearer '+token}, timeout=10)
