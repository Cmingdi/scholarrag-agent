"""Live frontend navigation + clarification/cancel. No model invocation."""
import json
import sys
import time
from pathlib import Path
import requests
from streamlit.testing.v1 import AppTest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'client'))


def main():
    demo=json.loads((ROOT/'logs/scholar-live-demo.json').read_text(encoding='utf-8'))
    base='http://127.0.0.1:8000/research'
    login=requests.post(base+'/auth/login',json={'username':demo['ui_username'],'password':'Synthetic-Scholar-UI-Only-2026!'},timeout=15)
    login.raise_for_status();token=login.json()['token'];headers={'Authorization':'Bearer '+token}
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        docs=requests.get(base+f"/knowledge-bases/{demo['knowledge_base_id']}/documents",headers=headers,timeout=15).json()
        if all(d['status']=='ready' for d in docs):break
        time.sleep(.2)
    ids=[d['id'] for d in demo['documents']]
    app=AppTest.from_file(str(ROOT/'client/app.py'),default_timeout=60)
    app.session_state['research_token']=token
    app.session_state['research_kb']=demo['knowledge_base_id']
    app.session_state['research_navigation']='科研Agent'
    app.session_state['scholar_docs']=ids
    try:
        app.run()
        def clean():assert not app.exception and not app.error,([e.value for e in app.exception],[e.value for e in app.error])
        clean();assert len(app.radio(key='research_navigation').options)==10
        assert app.chat_input and not app.chat_input[0].disabled
        for page in ('图表库与检索','证据矩阵','文档库','历史会话','评测与交付','图表解读','综述写作','阅读与问答','科研Agent'):
            app.radio(key='research_navigation').set_value(page).run();clean()
        app.chat_input[0].set_value('它的Figure 3是什么意思？').run();clean()
        active=app.session_state['scholar_active_run']
        deadline=time.monotonic()+30
        while time.monotonic()<deadline:
            time.sleep(.1);app.run();clean()
            if any(t.label=='请明确论文名称或第几篇' for t in app.text_input):break
        assert any(t.label=='请明确论文名称或第几篇' for t in app.text_input)
        app.button(key='cancel-paused-'+active).click().run();clean()
        time.sleep(.1);app.run();clean()
        assert not app.session_state['scholar_active_run']
        report={'status':'PASS','workspaces':10,'live_navigation':True,'durable_clarification_shown':True,
                'cancel_control':True,'no_frontend_exception':True,'model_calls':0,'synthetic_only':True}
        (ROOT/'logs/scholar-ui.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
        print(json.dumps(report,indent=2))
    finally:requests.post(base+'/auth/logout',headers=headers,timeout=10)


if __name__=='__main__':main()
