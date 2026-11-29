"""Conservative deterministic checks. Never certifies semantic support."""
import re
import unicodedata
from functools import lru_cache
from pathlib import Path
from core.pdf_runtime import pdf_task

UNITS={'ms':('time',.001),'s':('time',1),'seconds':('time',1),'min':('time',60),'h':('time',3600),
       'mg':('mass',.001),'g':('mass',1),'kg':('mass',1000),'mm':('length',.001),'cm':('length',.01),'m':('length',1),
       '%':('percentage',1),'μm':('length',.000001),'µm':('length',.000001),'ml':('volume',.001),'l':('volume',1),
       'mv':('voltage',.001),'v':('voltage',1),'mah':('charge',1),'ah':('charge',1000)}
QUANTITY=re.compile(r'(?<![\w.])(-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\s*('+ '|'.join(sorted(map(re.escape,UNITS),key=len,reverse=True))+r')(?![a-zA-Z])',re.I)


def normalize(text):
    # Preserve case: mM and mm, or gene/protein identifiers, are not equivalent.
    return re.sub(r'\s+','',unicodedata.normalize('NFKC',text).replace('\u00ad',''))


@lru_cache(maxsize=64)
@pdf_task
def page_text(path,mtime,size,page):
    import fitz
    with fitz.open(path) as pdf:
        if not 1<=page<=len(pdf):return ''
        return pdf[page-1].get_text('text',sort=True)


def excerpt_check(path,page,text):
    path=Path(path);stat=path.stat()
    raw=page_text(str(path),stat.st_mtime_ns,stat.st_size,page)
    return bool(normalize(text)) and normalize(text) in normalize(raw)


def quantities(text):
    result=[]
    for match in QUANTITY.finditer(text):
        unit=match.group(2).lower();dimension,factor=UNITS[unit]
        result.append({'raw':match.group(),'value':float(match.group(1))*factor,'dimension':dimension,'unit':unit})
    return result


def numeric_check(claim,evidence):
    claim=re.sub(r'\[[SV]\d+\]','',claim);reference=quantities(evidence);warnings=[]
    for item in quantities(claim):
        if not any(item['dimension']==other['dimension'] and abs(item['value']-other['value'])<=max(1e-9,abs(item['value'])*1e-6) for other in reference):
            warnings.append({'quantity':item['raw'],'status':'not_found_same_dimension','note':'需人工核对；未证明错误或支持'})
    nums=lambda text:set(re.findall(r'(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?(?![\w.])',text))
    return {'quantity_warnings':warnings,'literal_numbers_missing':sorted(nums(claim)-nums(evidence)),
            'semantic_support':'not_assessed','checks_are_heuristics':True}


def unsupported_sentences(answer,allowed):
    warnings=[]
    for line in re.split(r'(?<=[。！？])|\n',answer):
        text=line.strip()
        if len(text)<16 or text.startswith('#') or set(text)<=set('| :-'):continue
        refs=set(re.findall(r'\[([SV]\d+)\]',text))
        if not refs & allowed:warnings.append({'text':text[:500],'status':'uncited_requires_review'})
    return warnings


def claim_segments(answer):
    # Citations often follow the full stop; attach them to that claim rather
    # than treating the short citation token as a new sentence and losing it.
    answer=re.sub(r'([。！？.!?])(\s*(?:\[[SV]\d+\][ \t]*)+)',lambda m:m.group(2).strip()+m.group(1),answer)
    return re.split(r'(?<=[。！？\n])|(?<=[.!?])\s+(?=[A-Z])',answer)


def structured_visual(text):
    """Parse explicit JSON only; free prose is never fabricated into structured facts."""
    import json
    raw=re.sub(r'^```(?:json)?\s*|\s*```$','',text.strip())
    try:value=json.loads(raw)
    except ValueError:return {'status':'unstructured','facts':None,'note':'模型未返回合法结构，原文保留且待核对'}
    if not isinstance(value,dict):return {'status':'invalid','facts':None}
    required={'chart_type','variables','readings','trends','uncertainties','answer'}
    if not required<=value.keys() or not isinstance(value['readings'],list):return {'status':'incomplete','facts':None}
    for item in value['readings']:
        if not isinstance(item,dict) or item.get('reading_type') not in {'direct','estimated','unreadable'}:return {'status':'invalid_reading','facts':None}
        if item['reading_type']=='unreadable' and item.get('value') is not None:return {'status':'unsafe_unreadable_value','facts':None}
    return {'status':'model_structured_unreviewed','facts':value,'note':'格式校验不是视觉准确性审核'}
