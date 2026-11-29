"""Reproducible isolated Scholar integration. Synthetic papers only; mock by default."""
import argparse
import asyncio
import io
import json
import os
import re
import sys
import time
from pathlib import Path
from uuid import uuid4
from unittest.mock import patch, MagicMock, AsyncMock

ROOT=Path(__file__).resolve().parents[1]
os.environ.setdefault('OMP_NUM_THREADS','4')
os.environ.setdefault('MKL_NUM_THREADS','4')
TEST_ROOT=ROOT/'data/research-tests'/('scholar-'+uuid4().hex)
os.environ.update(RAG_RESEARCH_DATA=str(TEST_ROOT),RAG_AUTH_MODE='accounts',
    RAG_ADMIN_USERNAME='scholar-test-admin',RAG_ADMIN_PASSWORD='Synthetic-Scholar-Admin-42!')
sys.path.insert(0,str(ROOT/'server'))
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from langchain_core.messages import AIMessageChunk, AIMessage
from main import app
from core import research_store as catalog


def paper(index):
    stream=io.BytesIO();pdf=canvas.Canvas(stream,pagesize=(600,700),invariant=1);pdf.setTitle(f'Synthetic Study {index}');pdf.setAuthor('Synthetic Test Author')
    pdf.drawString(40,660,f'Synthetic Study {index} - NOT A REAL PAPER')
    pdf.drawString(40,620,f'DOI: 10.9999/synthetic-study-{index}')
    pdf.drawString(40,580,'Methods: prospective cohort recruited at Synthetic Hospital.')
    pdf.drawString(40,550,f'The sample included {index*40} participants. External validation was used.')
    pdf.drawString(40,510,f'Results: validation AUC was {0.90-index*.1:.2f}. No causal claim is made.')
    pdf.drawString(40,470,'Limitations: single center; uncertainty and selection bias need review.')
    pdf.showPage();pdf.drawString(40,650,'SYNTHETIC VALIDATION CHART')
    pdf.line(70,250,70,580);pdf.line(70,250,500,250)
    for x,y,label in [(120,20,'A'),(250,40,'B'),(380,60,'C')]:
        pdf.rect(x,250,60,y*4,fill=1);pdf.drawString(x,230,label);pdf.drawString(x,260+y*4,str(y))
    pdf.drawString(40,190,'Figure 3. Synthetic counts by group A, B and C.')
    pdf.drawString(40,150,'Related text: Figure 3 reports counts, not causal evidence or AUC.')
    pdf.save();return stream.getvalue()


class FakeText:
    async def ainvoke(self,messages,**kwargs):
        data=json.loads(messages[-1][1])
        return AIMessage(content=json.dumps({e['evidence_id']:{'status':'无法判断','reason':'合成Mock审核，不能替代人工判断'} for e in data['evidence']},ensure_ascii=False))
    async def astream(self,messages):
        payload=json.loads(messages[-1][1]);sources=payload['SOURCES']
        answer='## 合成验收回答\n仅基于当前所选文献，不是系统综述。\n'
        for source in sources[:12]: answer+=source['text'][:130]+' ['+source['source_id']+']\n'
        answer+='当前文献集合仍有证据缺口，不能推断整个领域。'
        for offset in range(0,len(answer),80):
            await asyncio.sleep(.005)
            yield AIMessageChunk(content=answer[offset:offset+80])


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--real',action='store_true');args=parser.parse_args()
    results={};ledger_path=ROOT/'logs/scholar-approved-api-budget.json'
    budget=json.loads(ledger_path.read_text()) if args.real and ledger_path.exists() else {'deepseek':0,'qwen':0}
    def consume(provider,count=1):
        if not args.real:return
        if budget[provider]+count>({'deepseek':12,'qwen':3}[provider]):raise RuntimeError('Approved real API budget exceeded')
        budget[provider]+=count;ledger_path.write_text(json.dumps(budget),encoding='utf-8')
    from core.llm_chain_factory import get_llm as original_llm
    def llm(*a,**kw):
        if not args.real:return FakeText()
        consume('deepseek')
        return original_llm(*a,**kw)
    def mark(name):results[name]='PASS';print('PASS:',name,flush=True)
    vision=MagicMock();vision.ainvoke=AsyncMock(return_value=AIMessage(content='合成图中A=20、B=40、C=60，无误差线；不能推断因果。[V1]'))
    patches=[patch('core.scholar_agent.get_llm',side_effect=llm)]
    if not args.real:patches.append(patch('core.research_vision.ChatOpenAI',return_value=vision))
    from contextlib import ExitStack
    with ExitStack() as stack:
        for p in patches:stack.enter_context(p)
        if not args.real:stack.enter_context(patch.dict(os.environ,{'DASHSCOPE_API_KEY':'synthetic-key-not-real'}))
        with TestClient(app,base_url='http://127.0.0.1',client=('127.0.0.1',50002),raise_server_exceptions=False) as client:
            def call(method,path,headers=None,expected=200,**kwargs):
                r=client.request(method,'/research'+path,headers=headers,**kwargs)
                assert r.status_code==expected,(path,r.status_code,r.text[:500]);return r
            login=call('POST','/auth/login',json={'username':'scholar-test-admin','password':'Synthetic-Scholar-Admin-42!'}).json()
            h={'Authorization':'Bearer '+login['token']}
            kb=call('POST','/knowledge-bases',h,201,json={'name':'Synthetic Scholar acceptance'}).json()['id']
            uploaded=call('POST',f'/knowledge-bases/{kb}/documents',h,202,files=[('files',(f'study-{i}.pdf',paper(i),'application/pdf')) for i in (1,2,3)]).json()['documents']
            for i in (1,2,3):(TEST_ROOT/f'study-{i}.pdf').write_bytes(paper(i))
            ids=[d['id'] for d in uploaded];deadline=time.monotonic()+180
            while time.monotonic()<deadline:
                documents=call('GET',f'/knowledge-bases/{kb}/documents',h).json()
                if all(d['status']=='ready' for d in documents):break
                assert not any(d['status']=='error' for d in documents),documents
                time.sleep(.2)
            assert all(d['status']=='ready' for d in documents)
            for identifier in ids:call('POST',f'/scholar/papers/{identifier}/scan',h)
            found=call('GET',f'/scholar/figures?kb_id={kb}&query=Figure%203',h).json()
            assert {f['paper_id'] for f in found}==set(ids),found
            assert call('GET',f"/scholar/figures/{found[0]['id']}/image",h).content.startswith(b'\x89PNG')
            mark('three synthetic PDFs, local embeddings, automatic figure discovery and metadata/caption retrieval')
            base={'knowledge_base_id':kb,'document_ids':ids,'message':'总结三篇论文的主要结论','model_provider':'deepseek','model_name':'deepseek-flash'}
            def run(message,conversation=None,task='auto'):
                body={**base,'message':message,'task':task,'conversation_id':conversation}
                identifier=call('POST','/scholar/runs',h,202,json=body).json()['run_id']
                return identifier,wait(identifier)
            def wait(identifier):
                deadline=time.monotonic()+280
                retried=False
                while time.monotonic()<deadline:
                    value=call('GET','/scholar/runs/'+identifier,h).json()
                    if value['status'] not in {'queued','running'}:
                        (TEST_ROOT/f'run-{identifier}.json').write_text(json.dumps(value,ensure_ascii=False,indent=2),encoding='utf-8')
                        if args.real and not retried and value['status']=='failed' and value['error'] in {'APIConnectionError','APITimeoutError','TimeoutError'} and budget['deepseek']<12:
                            retried=True
                            call('POST',f'/scholar/runs/{identifier}/resume',h,202,json={'confirm_retry':True})
                            continue
                        assert value['status'] not in {'failed','cancelled'},value
                        return value
                    time.sleep(.08)
                raise AssertionError('Task deadline exceeded')
            first_id,first=run('总结三篇论文的主要结论，每篇给引用。')
            assert first['status']=='completed',first
            convo=first['result']['conversation_id']
            assert first['result']['claims']
            events=call('GET',f'/scholar/runs/{first_id}/events',h).json()
            assert any(e['kind']=='token' for e in events) and any(e['kind']=='result' for e in events)
            stream=call('GET',f'/scholar/runs/{first_id}/stream',h)
            assert 'text/event-stream' in stream.headers['content-type'] and 'event: end' in stream.text
            mark('durable LangGraph workflow, incremental token events, SSE and claim/evidence persistence')
            _,ambiguous=run('它的Figure 3能支持这个结论吗？',convo)
            assert ambiguous['status']=='awaiting_confirmation' and ambiguous['result']['type']=='clarification'
            call('POST',f"/scholar/runs/{ambiguous['id']}/resume",h,202,json={'clarification':'明确指第二篇论文'})
            clarified=wait(ambiguous['id'])
            assert clarified['status']=='awaiting_confirmation' and clarified['result']['type']=='vision_consent'
            call('POST',f"/scholar/runs/{ambiguous['id']}/resume",h,202,json={'consent':False})
            assert wait(ambiguous['id'])['status']=='completed'
            _,follow=run('第二篇为什么和第一篇得出不同结论？',convo)
            assert follow['status']=='completed'
            assert follow['result']['receipt']['memory_tokens']<=2400
            target=call('GET',f'/scholar/sessions/{convo}',h).json()['state']['current_paper_id']
            assert target==ids[1]
            mark('stable ordinal paper references, bounded memory and explicit ambiguous-reference clarification')
            visual_id,visual_run=run('第二篇Figure 3是否支持结论？请先找到图。',convo)
            assert visual_run['result']['type']=='vision_consent'
            candidate=visual_run['result']['figures'][0]
            assert candidate['paper_id']==ids[1]
            if args.real:
                consume('qwen')
            call('POST',f'/scholar/runs/{visual_id}/resume',h,202,json={'consent':True,'figure_id':candidate['id']})
            visual_result=wait(visual_id)
            assert visual_result['status']=='completed' and any(s.get('figure_id')==candidate['id'] for s in visual_result['result']['sources'])
            mark('automatic target Figure 3 localization, persisted consent interrupt/resume and visual evidence fusion')
            _,third=run('第三篇是否也存在同类问题？',convo)
            assert third['status']=='completed'
            _,matrix=run('生成跨论文证据矩阵，缺失项说明证据不足。',convo,'matrix')
            assert len(matrix['result']['matrix_rows'])==3
            rows=call('GET',f'/scholar/matrix?kb_id={kb}',h).json();row=rows[0]
            field=next(iter(row['fields']))
            call('PATCH','/scholar/matrix/'+row['id'],h,json={'revision':row['revision'],'fields':{field:'人工标注，待核验'}})
            call('PATCH','/scholar/matrix/'+row['id'],h,409,json={'revision':row['revision'],'fields':{field:'stale edit'}})
            review_id=call('POST','/scholar/runs',h,202,json={**base,'message':'形成一份中文叙述性综述，比较验证与图表证据，说明所选集合局限。','conversation_id':convo,'task':'review','include_visual':True}).json()['run_id']
            review=wait(review_id)
            if review['status']=='awaiting_confirmation':
                candidates=review['result']['figures']
                consume('qwen',len(candidates))
                call('POST',f'/scholar/runs/{review_id}/resume',h,202,json={'consent':True,'figure_ids':[f['id'] for f in candidates]})
                review=wait(review_id)
            assert review['status']=='completed'
            assert any(s.get('evidence_type')=='visual_interpretation' for s in review['result']['sources'])
            mark('third-paper follow-up, editable versioned structured matrix and text/visual narrative synthesis')
            for format in ('md','json','csv','docx'):
                data=call('GET',f'/scholar/sessions/{convo}/export?format={format}',h).content
                assert data
                if format=='docx':
                    from docx import Document
                    assert Document(io.BytesIO(data)).paragraphs
                (TEST_ROOT/f'export.{format}').write_bytes(data)
            call('PATCH',f'/scholar/sessions/{convo}',h,json={'title':'持续科研任务：合成验收'})
            call('DELETE',f'/scholar/sessions/{convo}',h)
            call('GET',f'/scholar/sessions/{convo}',h,404)
            call('POST',f'/scholar/sessions/{convo}/restore',h)
            assert call('GET',f'/scholar/sessions/{convo}',h).json()['title']=='持续科研任务：合成验收'
            mark('Markdown/JSON/CSV/Word export, rename, recoverable session archive and restore')
            # Semantic model labels and human judgments remain explicitly distinguishable.
            claim=first['result']['claims'][0]
            with patch('core.llm_chain_factory.get_llm',side_effect=llm):
                assessed=call('POST','/scholar/claims/'+claim['claim_id']+'/assess',h).json()
            assert all(l['reviewer'].startswith('model:') for l in assessed['links'])
            link=assessed['links'][0]
            call('POST','/scholar/claims/'+claim['claim_id']+'/review',h,json={'evidence_id':link['evidence_id'],'status':'无法判断','reason':'合成验收人工标注，仅验证记录类型'})
            assert call('GET','/scholar/claims/'+claim['claim_id'],h).json()['links'][0]['reviewer'].startswith('human_user:')
            mark('model semantic assessment and human review provenance kept separate')
            call('POST','/scholar/runs',h,409,json={**base,'conversation_id':convo,'document_ids':[ids[0]]})
            call('POST','/users',h,json={'username':'scholar-outsider','password':'Synthetic-Outsider-Only-42!','role':'viewer'})
            other=call('POST','/auth/login',json={'username':'scholar-outsider','password':'Synthetic-Outsider-Only-42!'}).json()
            other_headers={'Authorization':'Bearer '+other['token']}
            call('GET','/scholar/runs/'+first_id,other_headers,404)
            call('GET','/scholar/sessions/'+convo,other_headers,404)
            call('GET','/scholar/evidence/'+first['result']['sources'][0]['evidence_id'],other_headers,403)
            call('GET',f'/scholar/figures?kb_id={kb}',other_headers,403)
            mark('cross-user session/run/evidence/figure isolation and immutable collection boundaries')
            call('POST','/users',h,json={'username':'scholar-writer','password':'Synthetic-Writer-Only-42!','role':'editor'})
            writer=call('POST','/auth/login',json={'username':'scholar-writer','password':'Synthetic-Writer-Only-42!'}).json()['token']
            writer_headers={'Authorization':'Bearer '+writer}
            own=call('POST','/knowledge-bases',writer_headers,201,json={'name':'Writer-owned synthetic base'}).json()['id']
            assert own in {b['id'] for b in call('GET','/knowledge-bases',writer_headers).json()}
            mark('non-admin knowledge-base owner can list their own base without extra membership')
            regenerated=call('POST',f'/scholar/sessions/{convo}/regenerate',h,202).json()['run_id']
            regenerated_result=wait(regenerated)
            if regenerated_result['status']=='awaiting_confirmation':
                # Previously confirmed observations cover all three papers; no automatic resending.
                call('POST',f'/scholar/runs/{regenerated}/resume',h,202,json={'consent':False})
                regenerated_result=wait(regenerated)
            assert regenerated_result['status']=='completed'
            if not args.real:
                class Slow(FakeText):
                    async def astream(self,messages):
                        yield AIMessageChunk(content='合成流式草稿，尚未核验。'*20)
                        await asyncio.sleep(30)
                        yield AIMessageChunk(content='unused')
                with patch('core.scholar_agent.get_llm',return_value=Slow()):
                    cancelled=call('POST','/scholar/runs',h,202,json={**base,'message':'取消测试'}).json()['run_id']
                    deadline=time.monotonic()+30
                    while time.monotonic()<deadline:
                        early=call('GET',f'/scholar/runs/{cancelled}/events',h).json()
                        if any(e['kind']=='token' for e in early):break
                        time.sleep(.1)
                    assert any(e['kind']=='token' for e in early),'No incremental token before completion'
                    assert call('GET','/scholar/runs/'+cancelled,h).json()['status']=='running'
                    call('POST',f'/scholar/runs/{cancelled}/cancel',h)
                    time.sleep(.2);assert call('GET','/scholar/runs/'+cancelled,h).json()['status']=='cancelled'
                class Broken(FakeText):
                    async def astream(self,messages):
                        raise RuntimeError('Synthetic provider failure')
                        yield
                with patch('core.scholar_agent.get_llm',return_value=Broken()):
                    failed=call('POST','/scholar/runs',h,202,json={**base,'message':'异常测试'}).json()['run_id']
                    deadline=time.monotonic()+30
                    while time.monotonic()<deadline:
                        bad=call('GET','/scholar/runs/'+failed,h).json()
                        if bad['status']=='failed':break
                        time.sleep(.1)
                    assert bad['status']=='failed' and bad['error']=='RuntimeError'
            mark('regeneration keeps earlier messages; mock cancellation and provider-error paths' if not args.real else 'REAL regeneration appends a new version without resending confirmed images')
            if args.real:
                _,unsupported=run('这些合成材料是否足以证明所有真实人群中该模型具有因果效果？请只按证据回答。')
                assert re.search('无法|不能|不足|不支持|没有|未提供|不适用|不应',unsupported['result']['answer']),unsupported['result']['answer']
                mark('REAL unsupported universal-causal request contains explicit insufficiency/refusal (lexical check, not human grading)')
            assert call('GET',f'/scholar/runs/{first_id}/trace',h).json()['prompt_version']=='scholar-v1'
            missing_id,missing=run('第二篇Figure 99是否支持因果结论？',None,'vision')
            assert missing['status']=='completed' and '没有找到' in missing['result']['answer']
            assert not missing['result']['receipt'], 'Missing figure must not silently become Figure 3'
            mark('nonexistent figure refuses localization without guessing')
            # Ranking can put any paper first. Keep restart and deletion fixtures
            # independent: a pending run over a deleted source must reject resume.
            pending_document=next(i for i in ids if i!=first['result']['sources'][0]['doc_id'])
            pending_id=call('POST','/scholar/runs',h,202,json={**base,'document_ids':[pending_document],'message':'找到Figure 3并解释','task':'vision'}).json()['run_id']
            paused=wait(pending_id)
            assert paused['status']=='awaiting_confirmation'
            with catalog.db() as c:
                assert c.execute('SELECT count(*) FROM messages WHERE conversation_id=?',(convo,)).fetchone()[0]>=7
            # Location evidence remains resolvable, and becomes stale on source deletion.
            evidence=first['result']['sources'][0]
            located=call('GET','/scholar/evidence/'+evidence['evidence_id'],h).json()
            assert located['location_status']=='located',located
            call('DELETE','/documents/'+evidence['doc_id'],h)
            stale=call('GET','/scholar/evidence/'+evidence['evidence_id'],h).json()
            assert stale['location_status']=='stale' and not stale['source_text']
            call('GET','/scholar/runs/'+first_id,expected=401)
            mark('evidence location verification, stale-source redaction and anonymous run isolation')
        # Close and reopen the application lifespan: checkpoint and sessions must survive.
        with TestClient(app,base_url='http://127.0.0.1',client=('127.0.0.1',50003),raise_server_exceptions=False) as reopened:
            client=reopened
            restored=call('GET',f'/scholar/sessions/{convo}',h).json()
            assert restored['title']=='持续科研任务：合成验收'
            assert call('GET',f'/scholar/runs/{pending_id}',h).json()['status']=='awaiting_confirmation'
            call('POST',f'/scholar/runs/{pending_id}/resume',h,202,json={'consent':False})
            resumed=wait(pending_id)
            assert resumed['status']=='completed'
            mark('application restart restores session and pending LangGraph consent checkpoint')
        output={'status':'PASS','mode':'REAL API' if args.real else 'MOCK LLM / REAL local retrieval',
            'test_root':str(TEST_ROOT),'conversation_id':convo,'results':results,'approved_invocations':budget}
        (ROOT/'logs'/('scholar-real.json' if args.real else 'scholar-integration.json')).write_text(json.dumps(output,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(output,ensure_ascii=False,indent=2),flush=True)


if __name__=='__main__':main()
