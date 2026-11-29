"""Actual local E5/MT retrieval with mocked generation; never calls a paid API."""
import json
import os
import sys
import time
from pathlib import Path
from unittest.mock import patch
from fastapi.testclient import TestClient

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT/'scripts'))
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',RAG_CROSS_LANGUAGE_MODE='multilingual',RAG_CROSS_DEFAULT_RERANK='false')
import check_scholar as fixture
from core import scholar_store as evidence_store


def main():
    import torch
    torch.set_num_threads(4)
    checks={};captured=[]
    class FakeText(fixture.FakeText):
        async def astream(self,messages):
            captured.append(messages)
            async for piece in super().astream(messages):yield piece
    with patch('core.scholar_agent.get_llm',return_value=FakeText()),patch('core.llm_chain_factory.get_llm',return_value=FakeText()),patch('core.research_vision.ChatOpenAI',side_effect=AssertionError('No paid visual invocation allowed')):
        with TestClient(fixture.app,base_url='http://127.0.0.1') as client:
            token=client.post('/research/auth/login',json={'username':'scholar-test-admin','password':'Synthetic-Scholar-Admin-42!'}).json()['token'];h={'Authorization':'Bearer '+token}
            actor=client.get('/research/auth/me',headers=h).json();kb=client.post('/research/knowledge-bases',headers=h,json={'name':'v052 synthetic local-only acceptance'}).json()['id']
            path=f'/research/knowledge-bases/{kb}/documents'
            docs=client.post(path,headers=h,files=[('files',(f'study-{i}.pdf',fixture.paper(i),'application/pdf')) for i in (1,2,3)]).json()['documents'];ids=[d['id'] for d in docs]
            deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                if all(d['status']=='ready' for d in client.get(path,headers=h).json()):break
                time.sleep(.2)
            def inspect(query,scope):
                result=client.post('/research/scholar/retrieval/inspect',headers=h,json={'knowledge_base_id':kb,'document_ids':scope,'query':query});result.raise_for_status();return result.json()
            e5=inspect('这项研究的队列纳入了多少参与者？',[ids[0]])
            checks['real_e5_index_and_scope']=bool(e5['sources']) and all(s['doc_id']==ids[0] for s in e5['sources']) and e5['trace'].get('cross_language')=='multilingual'
            checks['real_e5_prefix_dimension']=e5['trace']['index']['fingerprint']['dimension']==384 and e5['trace']['index']['fingerprint']['query_prefix']=='query: '
            e5_ids={s['id']:evidence_store.evidence(s)['evidence_id'] for s in e5['sources']}
            checks['real_source_pdf_excerpts_verified']=all(evidence_store.evidence_record(actor,key).get('excerpt_matches_pdf') for key in e5_ids.values())
            with patch.dict(os.environ,{'RAG_CROSS_LANGUAGE_MODE':'off'}):baseline=inspect('这项研究的队列纳入了多少参与者？',[ids[0]])
            common=set(e5_ids)&{s['id'] for s in baseline['sources']}
            checks['evidence_identity_unchanged']=bool(common) and all(evidence_store.evidence(s)['evidence_id']==e5_ids[s['id']] for s in baseline['sources'] if s['id'] in common)
            with patch.dict(os.environ,{'RAG_CROSS_LANGUAGE_MODE':'translation','RAG_CROSS_DEFAULT_RERANK':'true','RAG_RERANKER_PATH':str(ROOT/'data/models/ms-marco-MiniLM-L6-v2')}):
                translated=inspect('这项研究的验证结果是什么？',[ids[1]])
                checks['real_mt_retrieval_and_english_rerank']=translated['trace']['translation'].get('english') is not None and translated['trace']['reranker']['status']=='applied' and all(s['doc_id']==ids[1] for s in translated['sources'])
            first=inspect('Which dataset and cohort were used?',[ids[0]])
            with patch.dict(os.environ,{'RAG_CROSS_LANGUAGE_MODE':'off'}):old_english=inspect('Which dataset and cohort were used?',[ids[0]])
            checks['english_route_unchanged']=[s['id'] for s in first['sources']]==[s['id'] for s in old_english['sources']] and 'cross_language' not in first['trace']
            corrected='OWNER-ONLY-CORRECTION training dataset'
            client.post('/research/scholar/translation/correct',headers=h,json={'query':'这个测试用了什么数据？','english':corrected}).raise_for_status()
            preview=client.post('/research/scholar/translation/preview',headers=h,json={'query':'这个测试用了什么数据？'}).json()
            checks['personal_correction_cache']=preview['english']==corrected and preview['cached']
            with patch.dict(os.environ,{'RAG_TRANSLATION_ENABLED':'false'}):
                checks['translation_disable']=client.post('/research/scholar/translation/preview',headers=h,json={'query':'这个测试用了什么数据？'}).json()['status']=='disabled'
            with patch('core.cross_language.multilingual_store',side_effect=FileNotFoundError('synthetic missing model')):
                fallback=inspect('研究用了多少参与者？',[ids[0]])
                checks['safe_missing_model_fallback']=bool(fallback['sources']) and fallback['trace']['cross_language_fallback']['status']=='original_retrieval'
            def run(question,session=None):
                response=client.post('/research/scholar/runs',headers=h,json={'knowledge_base_id':kb,'document_ids':ids,'message':question,'conversation_id':session});response.raise_for_status()
                run_id=response.json()['run_id'];deadline=time.monotonic()+150
                while time.monotonic()<deadline:
                    state=client.get('/research/scholar/runs/'+run_id,headers=h).json()
                    if state['status'] not in {'queued','running'}:return state
                    time.sleep(.1)
                raise AssertionError('Local agent test timed out')
            first_turn=run('第一篇的研究队列是怎样建立的？');assert first_turn['status']=='completed',first_turn
            convo=first_turn['conversation_id'];follow=run('它有多少参与者？',convo);assert follow['status']=='completed',follow
            checks['multiturn_scope_and_original_english_evidence']=all(s['doc_id']==ids[0] for s in follow['result']['sources']) and any('participants' in s['text'] for s in follow['result']['sources'])
            checks['answer_language_instruction_and_original_question']=any('英文问题用英文' in str(messages[0]) for messages in captured) and any(json.loads(messages[-1][1])['question'].startswith('它有多少') for messages in captured)
            vision=run('第一篇的Figure 3说明什么？',convo)
            checks['visual_consent_preserved']=vision['status']=='awaiting_confirmation' and vision['result']['type']=='vision_consent'
            client.post('/research/scholar/runs/'+vision['id']+'/cancel',headers=h).raise_for_status()
            from core.scholar_figures import find
            figures=find(actor,kb,[ids[0]],'合成计数图')
            checks['chinese_figure_caption_local_translation']=bool(figures) and all(f['paper_id']==ids[0] for f in figures) and 'local_translation' in figures[0]['retrieval_method']
            foreign=client.post('/research/knowledge-bases',headers=h,json={'name':'separate synthetic scope'}).json()['id']
            wrong=client.post('/research/scholar/retrieval/inspect',headers=h,json={'knowledge_base_id':foreign,'document_ids':ids,'query':'研究结果'})
            checks['cross_library_scope_rejected']=wrong.status_code==409
            checks['unauthenticated_translation_rejected']=client.post('/research/scholar/translation/preview',json={'query':'数据？'}).status_code==401
    report={'status':'PASS' if all(checks.values()) else 'FAIL','checks':checks,'paid_api_calls':0,'generation':'MOCK only','embedding_and_MT':'real local CPU','test_root':str(fixture.TEST_ROOT)}
    (ROOT/'logs/v052-integration.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(report,ensure_ascii=False,indent=2));assert all(checks.values())

if __name__=='__main__':main()
