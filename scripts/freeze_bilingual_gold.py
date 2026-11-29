"""Freeze source annotations, AI translations and retrieval settings before ranking."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/evaluation/qasper-bilingual-v1'
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    target=BASE/'freeze.json'
    if target.exists():raise SystemExit('Already frozen. Do not rewrite a benchmark after observing its results.')
    translation_path=ROOT/'evaluation/qasper_zh_translations_v1.json'
    translations=json.loads(translation_path.read_text(encoding='utf-8'));source=BASE/'cases.source.json'
    assert translations['source_cases_sha256']==sha(source)
    cases=json.loads(source.read_text(encoding='utf-8'));assert len(cases)==len(translations['translations'])==120
    papers=json.loads((BASE/'papers.json').read_text(encoding='utf-8'))
    assert len({p['id'] for p in papers})==40
    assert not ({p['content_sha256'] for p in papers if p['split']=='dev'} & {p['content_sha256'] for p in papers if p['split']=='test'})
    for case,text in zip(cases,translations['translations']):
        assert text and any('\u4e00'<=c<='\u9fff' for c in text)
        case.update(question_zh=text,translation_status=translations['status'],translation_creator=translations['creator'])
    (BASE/'cases.bilingual.json').write_text(json.dumps(cases,ensure_ascii=False,indent=2),encoding='utf-8')
    config={'dataset_version':'qasper-bilingual-v1','papers':40,'base_questions':120,'query_variants':240,
        'splits':{'dev':60,'test':60},'scope':'known-paper retrieval; same paper paragraphs for both languages',
        'gold':'original human evidence paragraphs, alternative annotation sets retained',
        'chinese_status':translations['status'],'pdf_page_gold':False,'chunk_size':900,'chunk_overlap':120,
        'vector_candidates':64,'lexical_candidates':64,'neural_candidates':64,'rrf_k':60,'weights':{'vector':1.0,'lexical':1.0},
        'rank_unit':'original paragraph ID; duplicate paragraph hits collapsed before K','ks':[1,3,5,10],
        'strategies':['vector','hybrid','hybrid_neural'],'neural_model':'cross-encoder/ms-marco-MiniLM-L6-v2',
        'embedding_model':'sentence-transformers/all-MiniLM-L12-v2','methods_expansion':'same v050 deterministic query classifier',
        'no_weight_or_prompt_tuning':True,'paid_api_calls':0}
    files=['cases.source.json','cases.bilingual.json','papers.json','paragraphs.json','selection.json']
    config['hashes']={name:sha(BASE/name) for name in files}
    config['implementation_hashes']={name:sha(ROOT/name) for name in ('server/core/scholar_retrieval.py','server/core/scholar_eval.py','scripts/evaluate_bilingual_gold.py')}
    config['translation_file_sha256']=sha(translation_path)
    config['model_manifests']={name:json.loads((ROOT/'data/models'/name/'download-complete.json').read_text(encoding='utf-8')) for name in ('all-MiniLM-L12-v2','ms-marco-MiniLM-L6-v2')}
    target.write_text(json.dumps(config,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(config,ensure_ascii=False,indent=2))

if __name__=='__main__':main()
