"""Independently recalculate the reported ranking metrics from stored IDs."""
import json
import math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'data/evaluation/qasper-bilingual-v1'


def expected(ranked,sets,k):
    relevant=set().union(*map(set,sets));top=ranked[:k]
    hits=[i for i,item in enumerate(top) if item in relevant]
    dcg=sum(1/math.log2(i+2) for i in hits)
    ideal=sum(1/math.log2(i+2) for i in range(min(k,len(relevant))))
    return {'recall':len(set(top)&relevant)/len(relevant),'mrr':1/(hits[0]+1) if hits else 0,
            'ndcg':dcg/ideal,'complete_any_annotation':int(any(set(s)<=set(top) for s in sets)),
            'best_annotation_recall':max(len(set(top)&set(s))/len(set(s)) for s in sets)}


def main():
    cases={c['id']:c for c in json.loads((BASE/'cases.bilingual.json').read_text(encoding='utf-8'))}
    paragraphs={p['id']:p for p in json.loads((BASE/'paragraphs.json').read_text(encoding='utf-8'))};checks=0
    for split in ('dev','test'):
        report=json.loads((BASE/('results-'+split+'.json')).read_text(encoding='utf-8'));rows=report['raw']
        assert len(rows)==360 and len({(r['case_id'],r['language'],r['strategy']) for r in rows})==360
        for row in rows:
            case=cases[row['case_id']];assert case['split']==split
            assert row['query']==case['question_'+row['language']]
            assert row['gold_sets']==[a['paragraph_ids'] for a in case['annotations']]
            assert len(set(row['ranked_paragraphs']))==len(row['ranked_paragraphs'])
            assert all(paragraphs[key]['paper_id']==case['paper_id'] for key in row['ranked_paragraphs'])
            for k in (1,3,5,10):
                values=expected(row['ranked_paragraphs'],row['gold_sets'],k)
                for key,value in values.items():assert abs(value-row['metrics'][str(k)][key])<1e-12
                checks+=1
        for language,modes in report['metrics'].items():
            for mode,ks in modes.items():
                selected=[r for r in rows if r['language']==language and r['strategy']==mode];assert len(selected)==60
                for k,metrics in ks.items():
                    for key,value in metrics.items():assert abs(sum(r['metrics'][k][key] for r in selected)/60-value)<1e-12
    result={'status':'PASS','ranking_rows_verified':720,'per_k_metric_groups_verified':checks,'same_paper_scope_verified':True,'original_queries_and_gold_sets_verified':True,'independent_metric_recalculation':True,'paid_api_calls':0}
    (ROOT/'logs/bilingual-result-verification.json').write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result,indent=2))

if __name__=='__main__':main()
