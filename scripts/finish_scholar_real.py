"""Continue the interrupted REAL acceptance on the SAME synthetic corpus and budget."""
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
progress=json.loads((ROOT/'logs/scholar-real-progress.json').read_text())
TEST_ROOT=Path(progress['test_root']).resolve()
assert TEST_ROOT.is_relative_to((ROOT/'data/research-tests').resolve())
os.environ.update(RAG_RESEARCH_DATA=str(TEST_ROOT),RAG_AUTH_MODE='accounts',RAG_ADMIN_USERNAME='scholar-test-admin',RAG_ADMIN_PASSWORD='Synthetic-Scholar-Admin-42!')
sys.path.insert(0,str(ROOT/'server'))
from fastapi.testclient import TestClient
from main import app
from core import research_store as catalog
from core.llm_chain_factory import get_llm as original


def main():
    ledger=ROOT/'logs/scholar-approved-api-budget.json'
    budget=json.loads(ledger.read_text());results={};warnings=[]
    def counted(*args,**kwargs):
        if budget['deepseek']>=12:raise RuntimeError('Approved DeepSeek budget exhausted')
        budget['deepseek']+=1;ledger.write_text(json.dumps(budget),encoding='utf-8')
        return original(*args,**kwargs)
    with patch('core.scholar_agent.get_llm',side_effect=counted),patch('core.llm_chain_factory.get_llm',side_effect=counted):
        with TestClient(app,base_url='http://127.0.0.1',client=('127.0.0.1',50005),raise_server_exceptions=False) as client:
            def call(method,path,expected=200,headers=None,**kwargs):
                r=client.request(method,'/research'+path,headers=h if headers is None else headers,**kwargs)
                assert r.status_code==expected,(path,r.status_code,r.text[:300]);return r
            h={}
            token=call('POST','/auth/login',json={'username':'scholar-test-admin','password':'Synthetic-Scholar-Admin-42!'}).json()['token'];h={'Authorization':'Bearer '+token}
            with catalog.db() as c:
                row=c.execute("SELECT * FROM conversations WHERE mode='agent' ORDER BY created LIMIT 1").fetchone()
                convo,kb=row['id'],row['kb_id'];ids=json.loads(row['scope'])
                first=dict(c.execute("SELECT * FROM scholar_runs WHERE conversation_id=? AND status='completed' ORDER BY created LIMIT 1",(convo,)).fetchone())
                doc3=c.execute("SELECT id FROM documents WHERE filename='study-3.pdf'").fetchone()['id']
                observed=c.execute('SELECT count(*) FROM scholar_observations').fetchone()[0]
            assert observed==3
            first_result=json.loads(first['result']);claim=first_result['claims'][0]
            assessed=call('POST','/scholar/claims/'+claim['claim_id']+'/assess').json()
            results['real_semantic_assessment_json_mapped']=assessed['assessment_format_complete']
            if not assessed['assessment_format_complete']:warnings.append('Semantic assessment could not map every returned evidence ID; unresolved links remain unable-to-judge.')
            link=assessed['links'][0]
            call('POST','/scholar/claims/'+claim['claim_id']+'/review',json={'evidence_id':link['evidence_id'],'status':'无法判断','reason':'合成验收用户标注，只验证审核来源类型'})
            assert call('GET','/scholar/claims/'+claim['claim_id']).json()['links'][0]['reviewer'].startswith('human_user:')
            results['human_review_distinct_from_model']=True
            call('POST','/users',json={'username':'scholar-outsider','password':'Synthetic-Outsider-Only-42!','role':'viewer'})
            other=call('POST','/auth/login',json={'username':'scholar-outsider','password':'Synthetic-Outsider-Only-42!'}).json()['token']
            oh={'Authorization':'Bearer '+other}
            call('GET','/scholar/runs/'+first['id'],404,headers=oh)
            call('GET','/scholar/sessions/'+convo,404,headers=oh)
            call('GET','/scholar/evidence/'+first_result['sources'][0]['evidence_id'],403,headers=oh)
            results['cross_user_isolation']=True
            def wait(identifier):
                deadline=time.monotonic()+280
                while time.monotonic()<deadline:
                    value=call('GET','/scholar/runs/'+identifier).json()
                    if value['status'] not in {'queued','running'}:
                        (TEST_ROOT/f'run-{identifier}.json').write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
                        assert value['status'] not in {'failed','cancelled'},value.get('error')
                        return value
                    time.sleep(.1)
                raise AssertionError('Run timeout')
            regenerated=call('POST','/scholar/sessions/'+convo+'/regenerate',202).json()['run_id']
            value=wait(regenerated)
            if value['status']=='awaiting_confirmation':
                call('POST',f'/scholar/runs/{regenerated}/resume',202,json={'consent':False});value=wait(regenerated)
            assert value['status']=='completed'
            results['real_regeneration_and_updated_fusion']=True
            refused=call('POST','/scholar/runs',202,json={'knowledge_base_id':kb,'document_ids':ids,
                'message':'这些合成材料足以证明所有真实人群中存在因果效果吗？只按证据回答。'}).json()['run_id']
            answer=wait(refused)['result']['answer']
            assert re.search('无法|不能|不足|不支持|没有|未提供|不适用|不应',answer)
            results['real_insufficiency_refusal_lexical_check']=True
            pending=call('POST','/scholar/runs',202,json={'knowledge_base_id':kb,'document_ids':[doc3],'message':'解释Figure 3，先核对图','task':'vision'}).json()['run_id']
            assert wait(pending)['status']=='awaiting_confirmation'
            for format in ('md','json','csv','docx'):
                data=call('GET',f'/scholar/sessions/{convo}/export?format={format}').content
                assert data
                if format=='docx':
                    from docx import Document
                    assert Document(io.BytesIO(data)).paragraphs
                (TEST_ROOT/f'final-export.{format}').write_bytes(data)
            results['four_exports_on_real_outputs']=True
        with TestClient(app,base_url='http://127.0.0.1',client=('127.0.0.1',50006),raise_server_exceptions=False) as reopened:
            client=reopened
            assert call('GET',f'/scholar/runs/{pending}').json()['status']=='awaiting_confirmation'
            assert call('GET',f'/scholar/sessions/{convo}').json()['title']=='持续科研任务：合成验收'
            call('POST',f'/scholar/runs/{pending}/resume',202,json={'consent':False})
            assert wait(pending)['status']=='completed'
            results['real_checkpoint_restored_after_application_restart']=True
    report={'status':'PASS' if all(results.values()) else 'PARTIAL','mode':'REAL APIs on synthetic papers only',
        'test_root':str(TEST_ROOT),'conversation_id':convo,'results':results,'approved_invocations':budget,
        'initial_evidence':'logs/scholar-real.log and synthetic run JSONs; initial assertion failure retained',
        'completion_evidence':'logs/scholar-real-completion.log','warnings':warnings,
        'prior_real_passed':['three-paper research QA','clarification resume','paper ordinal followups','automatic Figure 3 confirmation and Qwen analysis',
            'cross-paper matrix','three-paper text/visual narrative review','Markdown/JSON/CSV/Word export'],
        'visual_numeric_check':'all 3 confirmed synthetic observations contain 20/40/60; this is a label-presence check, not human visual accuracy'}
    (ROOT/'logs/scholar-real.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(report,ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
