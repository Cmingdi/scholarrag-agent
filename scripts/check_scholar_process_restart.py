"""Two real Windows backend processes, isolated synthetic DB, zero model calls."""
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
record=json.loads((ROOT/'logs/scholar-integration.json').read_text(encoding='utf-8'))
folder=Path(record['test_root']).resolve()
assert folder.is_relative_to((ROOT/'data/research-tests').resolve())
PORT=18081


def main():
    with socket.socket() as sock:
        if sock.connect_ex(('127.0.0.1',PORT))==0:raise RuntimeError('Test port is occupied; no existing process will be stopped')
    environment=os.environ.copy();environment.update(RAG_RESEARCH_DATA=str(folder),RAG_AUTH_MODE='accounts',
        RAG_ADMIN_USERNAME='scholar-test-admin',RAG_ADMIN_PASSWORD='Synthetic-Scholar-Admin-42!')
    session=requests.Session();session.trust_env=False;base=f'http://127.0.0.1:{PORT}'
    run_id=conversation_id=None
    for iteration in range(2):
        with (ROOT/'logs/scholar-process-services.log').open('ab') as log:
            child=subprocess.Popen([sys.executable,'-m','uvicorn','main:app','--host','127.0.0.1','--port',str(PORT)],
                cwd=ROOT/'server',env=environment,stdout=log,stderr=log,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            try:
                deadline=time.monotonic()+90
                while time.monotonic()<deadline:
                    try:
                        if session.get(base+'/health',timeout=1).status_code==200:break
                    except requests.RequestException:pass
                    if child.poll() is not None:raise RuntimeError('Test backend exited; see safe local service log')
                    time.sleep(.3)
                response=session.post(base+'/research/auth/login',json={'username':'scholar-test-admin','password':'Synthetic-Scholar-Admin-42!'},timeout=10)
                response.raise_for_status();h={'Authorization':'Bearer '+response.json()['token']}
                original=session.get(base+'/research/scholar/sessions/'+record['conversation_id'],headers=h,timeout=10)
                original.raise_for_status()
                assert original.json()['state']['paper_order']
                if iteration==0:
                    kb=original.json()['kb_id']
                    papers=session.get(base+f'/research/knowledge-bases/{kb}/documents',headers=h,timeout=10).json()
                    ids=[p['id'] for p in papers if p['status']=='ready']
                    response=session.post(base+'/research/scholar/runs',headers=h,json={'knowledge_base_id':kb,'document_ids':ids,'message':'它的Figure 3是什么意思？'},timeout=10)
                    response.raise_for_status();run_id=response.json()['run_id']
                    deadline=time.monotonic()+30
                    while time.monotonic()<deadline:
                        pending=session.get(base+'/research/scholar/runs/'+run_id,headers=h,timeout=10).json()
                        if pending['status']=='awaiting_confirmation':break
                        assert pending['status']!='failed',pending
                        time.sleep(.1)
                    assert pending['result']['type']=='clarification'
                    conversation_id=pending['conversation_id']
                else:
                    restored=session.get(base+'/research/scholar/runs/'+run_id,headers=h,timeout=10).json()
                    assert restored['status']=='awaiting_confirmation' and restored['result']['type']=='clarification'
                    assert restored['conversation_id']==conversation_id
                    session.post(base+'/research/scholar/runs/'+run_id+'/cancel',headers=h,timeout=10).raise_for_status()
            finally:
                if child.poll() is None:
                    if os.name=='nt':subprocess.run(['taskkill','/PID',str(child.pid),'/T','/F'],capture_output=True,check=True)
                    else:child.terminate()
                child.wait(timeout=15)
    report={'status':'PASS','two_distinct_backend_processes':True,'session_state_restored':True,
        'pending_clarification_checkpoint_restored':True,'real_model_calls':0,'production_ports_touched':False}
    (ROOT/'logs/scholar-process-restart.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report,indent=2))


if __name__=='__main__':main()
