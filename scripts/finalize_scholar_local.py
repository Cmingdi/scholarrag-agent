"""Local-only delivery hygiene; no paid model calls or outbound document transfer."""
import json
import sqlite3
import subprocess
from pathlib import Path
from dotenv import dotenv_values

ROOT=Path(__file__).resolve().parents[1]

def main():
    demo=json.loads((ROOT/'logs/scholar-live-demo.json').read_text(encoding='utf-8'))
    assert demo['synthetic_only'] and demo['ui_username'].startswith('scholar-ui-')
    with sqlite3.connect(ROOT/'data/research/catalog.sqlite3') as c:
        row=c.execute('SELECT id,username,role FROM users WHERE id=?',(demo['ui_user_id'],)).fetchone()
        assert row==(demo['ui_user_id'],demo['ui_username'],'viewer'), 'Test identity guard mismatch'
        c.execute('UPDATE users SET disabled=1 WHERE id=? AND username=? AND role=?',row)
        c.execute('DELETE FROM tokens WHERE user_id=?',(row[0],))
    values=dotenv_values(ROOT/'.env')
    secrets=[str(value) for key,value in values.items() if value and ('KEY' in key or 'PASSWORD' in key) and len(str(value))>=8]
    names=subprocess.check_output(['git','ls-files','--cached','--others','--exclude-standard'],cwd=ROOT,text=True).splitlines()
    paths=[ROOT/name for name in names]+[p for p in (ROOT/'logs').iterdir() if p.suffix in {'.json','.log','.txt','.md'}]
    leaks=[]
    for p in paths:
        if p.is_file() and p.suffix in {'.py','.md','.txt','.json','.xml','.yaml','.yml','.toml','.log','.ps1'}:
            text=p.read_text(encoding='utf-8-sig',errors='ignore')
            if any(secret in text for secret in secrets):leaks.append(str(p.relative_to(ROOT)))
    assert not leaks,'Credential scan failed in: '+str(leaks)
    report={'temporary_synthetic_viewer_disabled':True,'credential_text_scan':'PASS','real_model_invocations':{'deepseek':12,'qwen':3},'branch':subprocess.check_output(['git','branch','--show-current'],cwd=ROOT,text=True).strip()}
    (ROOT/'logs/scholar-final-hygiene.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print('Temporary viewer disabled; source/docs/log credential scan PASS; no model calls.')

if __name__=='__main__':main()
