"""Extract explicit source-linked study descriptors, not model-invented summaries."""
import re
from core.scholar_quality import quantities


def extract(sources):
    facts=[]
    for source in sources:
        if source.get('evidence_type',source.get('modality','text'))!='text':continue
        text=source['text']
        for sentence in re.split(r'(?<=[.!?。])\s+|\n',text):
            types=[]
            if re.search(r'\b(?:prospective|retrospective|randomi[sz]ed|cross-sectional|case-control)\b|前瞻|回顾|随机|横断面',sentence,re.I):types.append('design')
            if re.search(r'\b(?:n\s*=\s*\d+|\d+\s+(?:participants|patients|subjects|samples))\b|\d+\s*(?:名|例|个样本)',sentence,re.I):types.append('sample_size')
            if re.search(r'\b(?:auc|auroc|accuracy|sensitivity|specificity|precision|recall|rmse|hazard ratio|odds ratio)\b',sentence,re.I) and re.search(r'\d',sentence):types.append('metric_value')
            for kind in types:
                facts.append({'kind':kind,'excerpt':sentence[:1000],'evidence_id':source.get('evidence_id'),'paper_id':source['doc_id'],'page':source['page'],
                    'quantities':quantities(sentence),'status':'extracted_requires_human_review'})
    return facts


def compare(facts):
    papers={f['paper_id'] for f in facts};risks=[]
    designs={f['paper_id']:f['excerpt'] for f in facts if f['kind']=='design'}
    if len(papers)>1:
        risks.append({'type':'comparability_not_established','status':'requires_review','reason':'同名指标不代表同一人群、终点、时点或验证设计，禁止直接合并。'})
    if len(set(designs.values()))>1:risks.append({'type':'design_descriptions_differ','status':'requires_review','reason':'研究设计描述不同；不据此自动认定结果冲突。'})
    return {'facts':facts,'comparability':risks,'conflicts':'not_automatically_established','gap_scope':'selected_papers_only'}
