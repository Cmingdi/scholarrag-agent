"""Fetch only named public CC-BY publisher papers. No API keys or user data sent."""
import hashlib
import json
import time
import xml.etree.ElementTree as ET
from pathlib import Path
import requests

ROOT=Path(__file__).resolve().parents[1]
DEST=ROOT/'data/evaluation/v050-public'
# Split frozen before retrieval changes are measured; final test rankings withheld.
PAPERS=[('1003285','dev'),('1004961','dev'),('1007007','test'),('1008549','test')]


def main():
    DEST.mkdir(parents=True,exist_ok=True);manifest=[]
    session=requests.Session();session.headers['User-Agent']='ScholarRAG-local-research-evaluation/0.5 (public open-access downloads)'
    for suffix,split in PAPERS:
        doi='10.1371/journal.pcbi.'+suffix;entry={'doi':doi,'split':split,'publisher':'PLOS Computational Biology','human_gold_status':'pending_human_review'}
        try:
            url='https://journals.plos.org/ploscompbiol/article/file'
            xml=session.get(url,params={'id':doi,'type':'manuscript'},timeout=60);xml.raise_for_status()
            if len(xml.content)>15_000_000:raise ValueError('XML limit')
            tree=ET.fromstring(xml.content)
            license_node=tree.find('.//license')
            license_text=' '.join(license_node.itertext()) if license_node is not None else ''
            hrefs=[value for el in license_node.iter() for key,value in el.attrib.items() if key.endswith('href')] if license_node is not None else []
            if not ('Creative Commons Attribution' in license_text or any('creativecommons.org/licenses/by/' in h for h in hrefs)):raise ValueError('Explicit CC-BY license not confirmed')
            pdf=session.get(url,params={'id':doi,'type':'printable'},timeout=60);pdf.raise_for_status()
            if not pdf.content.startswith(b'%PDF-') or len(pdf.content)>30_000_000:raise ValueError('PDF invalid or over size limit')
            stem='pcbi.'+suffix;(DEST/(stem+'.xml')).write_bytes(xml.content);(DEST/(stem+'.pdf')).write_bytes(pdf.content)
            title=' '.join(tree.find('.//article-title').itertext())
            entry.update(status='downloaded',title=title,article_type=tree.attrib.get('article-type'),
                source_url='https://journals.plos.org/ploscompbiol/article?id='+doi,xml_url=url+'?id='+doi+'&type=manuscript',pdf_url=url+'?id='+doi+'&type=printable',
                license_text=license_text.strip(),license_links=hrefs,pdf_sha256=hashlib.sha256(pdf.content).hexdigest(),pdf=stem+'.pdf',xml=stem+'.xml',downloaded_at=time.time())
        except Exception as error:entry.update(status='unavailable',error_type=type(error).__name__)
        manifest.append(entry)
    (DEST/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding='utf-8')
    summary={'papers_downloaded':sum(e['status']=='downloaded' for e in manifest),'manifest':str(DEST/'manifest.json'),'paid_model_calls':0,'human_gold_questions':0,'final_test_evaluated':False}
    (ROOT/'logs/v050-public-download.json').write_text(json.dumps(summary,indent=2),encoding='utf-8');print(json.dumps(summary))

if __name__=='__main__':main()
