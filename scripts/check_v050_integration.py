"""New quality/security invariants on isolated synthetic data; all models mocked."""
import asyncio
import json
import sys
import time
from pathlib import Path
from unittest.mock import patch,MagicMock,AsyncMock
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
import check_scholar as fixture
from core import research_store as catalog
from core import scholar_store as store
from core.upload_boundary import UploadBodyLimit
from starlette.formparsers import MultiPartException


async def chunked_limit():
    parts=iter([{'type':'http.request','body':b'123456','more_body':True},{'type':'http.request','body':b'abcdef','more_body':False}])
    async def receive():return next(parts)
    async def send(message):pass
    async def app(scope,receive,send):
        await receive();await receive()
    try:await UploadBodyLimit(app,limit=10)({'type':'http','method':'POST','path':'/research/knowledge-bases/test/documents'},receive,send)
    except MultiPartException:return True
    return False


def main():
    checks={};fake=MagicMock();fake.ainvoke=AsyncMock(return_value=AIMessage(content='合成图表读数不可辨认，不能给出数值。[V1]'))
    with patch('core.scholar_agent.get_llm',return_value=fixture.FakeText()),patch('core.research_vision.ChatOpenAI',return_value=fake):
        with TestClient(fixture.app,base_url='http://127.0.0.1') as client:
            login=client.post('/research/auth/login',json={'username':'scholar-test-admin','password':'Synthetic-Scholar-Admin-42!'}).json()
            h={'Authorization':'Bearer '+login['token']};actor=client.get('/research/auth/me',headers=h).json()
            kb=client.post('/research/knowledge-bases',headers=h,json={'name':'v050 synthetic regressions'}).json()['id']
            path=f'/research/knowledge-bases/{kb}/documents'
            checks['anonymous_rejected_before_multipart_parse']=client.post(path,content=b'not a form').status_code==401
            checks['declared_oversize_rejected_before_parse']=client.post(path,headers={**h,'Content-Length':str(211*1024*1024)},content=b'').status_code==413
            response=client.post(path,headers=h,files=[('files',('bad.pdf',b'NOT PDF','application/pdf')),('files',('wrong.txt',b'%PDF-','text/plain'))])
            checks['invalid_header_and_extension_rejected']=all('error' in row for row in response.json()['documents'])
            upload=client.post(path,headers=h,files=[('files',(f'study-{i}.pdf',fixture.paper(i),'application/pdf')) for i in (1,2,3)]).json()['documents']
            ids=[r['id'] for r in upload];deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                papers=client.get(path,headers=h).json()
                if all(p['status']=='ready' for p in papers):break
                time.sleep(.2)
            assert all(p['status']=='ready' for p in papers)
            for identifier in ids:client.post('/research/scholar/papers/'+identifier+'/scan',headers=h).raise_for_status()
            inspect=client.post('/research/scholar/retrieval/inspect',headers=h,json={'knowledge_base_id':kb,'document_ids':ids,'query':'study-2.pdf 第1页'})
            result=inspect.json();checks['explainable_route_and_exact_scope']=inspect.status_code==200 and result['trace']['route']['type']=='page' and all(s['doc_id']==ids[1] and s['page']==1 for s in result['sources'])
            raw_source=result['sources'][0];source=store.evidence(raw_source)
            located=store.evidence_record(actor,source['evidence_id']);checks['raw_pdf_excerpt_matches']=located['location_status']=='located' and located['excerpt_matches_pdf']
            convo=catalog.save_turn(actor,kb,ids,'agent',None,'方法对照',{'answer':'合成实验方法不同。[S1]','sources':[dict(source,source_id='S1')],'receipt':{}})
            store.update_state(convo,{'paper_order':ids,'topic':'合成方法','current_paper_id':ids[1],'current_figure_label':'Figure 3','last_evidence_ids':[source['evidence_id']]})
            with catalog.db() as c:message_id=c.execute('SELECT max(id) FROM messages WHERE conversation_id=?',(convo,)).fetchone()[0]
            claims=store.claims_for_result({'answer':'合成实验方法不同。[S1]','sources':[dict(source,source_id='S1')]},message_id);claim=claims[0]['claim_id']
            for status in ('无法判断','支持'):
                client.post('/research/scholar/claims/'+claim+'/review',headers=h,json={'evidence_id':source['evidence_id'],'status':status,'reason':'合成测试标注，非专家审核'}).raise_for_status()
            history=client.get('/research/scholar/claims/'+claim+'/review-history',headers=h).json()
            checks['human_review_append_history']=len(history)==2 and history[-1]['status']=='支持'
            with catalog.db() as c:c.execute('UPDATE scholar_evidence SET source_text=? WHERE evidence_id=?',('fabricated fact 999 mg',source['evidence_id']))
            bad=store.evidence_record(actor,source['evidence_id'])
            checks['tampered_excerpt_not_verified']=bad['location_status']=='unverified'
            r=client.post('/research/scholar/claims/'+claim+'/review',headers=h,json={'evidence_id':source['evidence_id'],'status':'支持','reason':'should be blocked'})
            checks['unverified_cannot_be_marked_supported']=r.status_code==409
            with catalog.db() as c:c.execute('UPDATE scholar_evidence SET source_text=? WHERE evidence_id=?',(raw_source['text'],source['evidence_id']))
            client.delete('/research/documents/'+ids[1],headers=h).raise_for_status()
            checks['deleted_evidence_stale']=store.evidence_record(actor,source['evidence_id'])['location_status']=='stale'
            fork=client.post('/research/scholar/sessions/'+convo+'/fork',headers=h,json={'document_ids':[ids[2],ids[0]]});fork.raise_for_status()
            current=store.owned_session(actor,fork.json()['conversation_id'])
            checks['scope_fork_discards_old_evidence_and_order']=current['state']['paper_order']==[ids[2],ids[0]] and not current['state'].get('last_evidence_ids') and not current['state'].get('current_paper_id')
            checks['old_scope_remains_unchanged']=store.owned_session(actor,convo)['state']['paper_order']==ids
            # Re-index explicitly restores the synthetic document; old references must be rechecked.
            client.post('/research/documents/'+ids[1]+'/reindex',headers=h).raise_for_status()
            deadline=time.monotonic()+90
            while time.monotonic()<deadline and catalog.document(ids[1])['status']!='ready':time.sleep(.2)
            checks['reindex_source_revalidated']=store.evidence_record(actor,source['evidence_id'])['location_status']=='located'
            from core.scholar_figures import find
            found=find(actor,kb,[ids[0]],'Figure 3')
            panels=client.get('/research/scholar/figures/'+found[0]['id']+'/panels',headers=h)
            checks['panel_candidates_local_and_provenance']=panels.status_code==200 and 'panel_anchors' in panels.json()
            checks['chunked_transfer_limit']=asyncio.run(chunked_limit())
            # No visual invocation occurs in these API inspections/crops.
            checks['no_visual_or_text_provider_invoked']=not fake.ainvoke.called
    report={'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'paid_api_calls':0,'test_root':str(fixture.TEST_ROOT)}
    (ROOT/'logs/v050-quality-integration.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2));assert all(checks.values())

if __name__=='__main__':main()
