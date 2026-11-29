"""Pure reproducible metric functions; no synthetic scores or LLM-as-human labels."""
import math
import json
import os


def retrieval_metrics(ranked, relevant, k):
    ranked=list(dict.fromkeys(ranked))[:k]
    relevance={key:float(value) for key,value in relevant.items()} if isinstance(relevant,dict) else {key:1.0 for key in relevant}
    positive={key for key,value in relevance.items() if value>0}
    if not positive:return {'recall':None,'mrr':None,'ndcg':None,'reason':'no positive ground truth'}
    recall=len(set(ranked)&positive)/len(positive)
    mrr=next((1/(i+1) for i,key in enumerate(ranked) if key in positive),0)
    dcg=sum((2**relevance.get(key,0)-1)/math.log2(i+2) for i,key in enumerate(ranked))
    ideal=sum((2**grade-1)/math.log2(i+2) for i,grade in enumerate(sorted(relevance.values(),reverse=True)[:k]))
    return {'recall':recall,'mrr':mrr,'ndcg':dcg/ideal if ideal else None}


def percentile(values,p):
    if not values:return None
    items=sorted(values);position=(len(items)-1)*p
    lower=int(position);upper=min(lower+1,len(items)-1)
    return items[lower]+(items[upper]-items[lower])*(position-lower)


def location_accuracy(records):
    return sum(r['expected']==r['actual'] for r in records)/len(records) if records else None


def numeric_accuracy(expected,actual,tolerance=0):
    if not expected:return None
    return sum(key in actual and abs(actual[key]-value)<=tolerance for key,value in expected.items())/len(expected)


def configured_cost(model,usage,estimated=False):
    """Operator-configured estimate only. Never infer price or claim a provider bill."""
    try:
        price=json.loads(os.getenv('MODEL_PRICES_JSON','{}')).get(model)
        if not price:return None
        values=[float(price[name]) for name in ('input_per_million','output_per_million')]
        if any(not math.isfinite(v) or v<0 for v in values):return None
        incoming=usage.get('input_tokens',usage.get('input_estimated',0))
        outgoing=usage.get('output_tokens',usage.get('output_estimated',0))
        return {'amount':round((incoming*values[0]+outgoing*values[1])/1_000_000,8),
                'currency':str(price.get('currency','unspecified'))[:10],'estimated_tokens':estimated,
                'basis':'operator_configured_prices; cache discounts excluded; not actual invoice'}
    except (ValueError,TypeError,KeyError,AttributeError):return None
