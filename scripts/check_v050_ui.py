"""Live Streamlit scope-fork/reranker controls with existing synthetic-only viewer."""
import json
import sqlite3
import sys
import time
from pathlib import Path
from uuid import uuid4
import requests
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'client'))


def main():
    demo=json.loads((ROOT/'logs/scholar-live-demo.json').read_text(encoding='utf-8'))
    assert demo['synthetic_only'] and demo['ui_username'].startswith('scholar-ui-')
    database=ROOT/'data/research/catalog.sqlite3';ids=[d['id'] for d in demo['documents']];identifier=uuid4().hex
    with sqlite3.connect(database) as c:
        row=c.execute('SELECT id,username,role FROM users WHERE id=?',(demo['ui_user_id'],)).fetchone()
        assert row==(demo['ui_user_id'],demo['ui_username'],'viewer')
        hashes=[c.execute('SELECT sha256 FROM documents WHERE id=? AND kb_id=?',(key,demo['knowledge_base_id'])).fetchone()[0] for key in ids]
        assert hashes==demo['input_hashes']
        c.execute('UPDATE users SET disabled=0 WHERE id=?',(row[0],))
        c.execute('INSERT INTO conversations VALUES(?,?,?,?,?,?,?)',(identifier,demo['knowledge_base_id'],row[0],json.dumps(sorted(ids)),'agent','v052界面验收（仅合成） '+identifier[:8],time.time()))
        c.execute('INSERT INTO scholar_sessions VALUES(?,?,?,?)',(identifier,json.dumps({'paper_order':ids,'topic':'synthetic methods'}),0,time.time()))
    try:
        response=requests.post('http://127.0.0.1:8000/research/auth/login',json={'username':demo['ui_username'],'password':'Synthetic-Scholar-UI-Only-2026!'},timeout=15);response.raise_for_status()
        app=AppTest.from_file(str(ROOT/'client/app.py'),default_timeout=60)
        app.session_state['research_token']=response.json()['token'];app.session_state['research_kb']=demo['knowledge_base_id']
        app.session_state['research_navigation']='科研Agent';app.session_state['scholar_session_select']=identifier
        app.run();assert not app.exception and not app.error
        # Drive the actual selector; initial navigation can reset widget state.
        app.selectbox(key='scholar_session_select').set_value(identifier).run()
        assert not app.exception and not app.error
        retrieval=next(widget for widget in app.selectbox if widget.label=='检索策略');retrieval.set_value('neural').run()
        assert not app.exception and not app.error
        if app.session_state['scholar_session_select'] != identifier:
            app.selectbox(key='scholar_session_select').set_value(identifier).run()
        assert app.session_state['scholar_session_select'] == identifier
        app.multiselect(key='fork-'+identifier).set_value([ids[2],ids[0]]).run()
        next(button for button in app.button if button.label=='以新范围继续研究').click().run()
        assert not app.exception and not app.error
        new_id=app.session_state['scholar_session_select'];assert new_id!=identifier
        with sqlite3.connect(database) as c:
            state=json.loads(c.execute('SELECT state FROM scholar_sessions WHERE conversation_id=?',(new_id,)).fetchone()[0])
            assert state['paper_order']==[ids[2],ids[0]] and not state.get('last_evidence_ids')
        for page in ('图表库与检索','证据矩阵','科研Agent'):
            app.radio(key='research_navigation').set_value(page).run();assert not app.exception and not app.error
        report={'status':'PASS','local_neural_option_visible':True,'scope_fork_controls':True,'new_scope_order_preserved':True,'no_frontend_exception':True,'paid_model_calls':0}
        (ROOT/'logs/v050-ui.json').write_text(json.dumps(report,indent=2),encoding='utf-8');print(json.dumps(report))
    finally:
        with sqlite3.connect(database) as c:
            c.execute('UPDATE users SET disabled=1 WHERE id=? AND username=? AND role=?',row)
            c.execute('DELETE FROM tokens WHERE user_id=?',(row[0],))

if __name__=='__main__':main()
