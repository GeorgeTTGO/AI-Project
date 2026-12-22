"""One randomized, resumable reference-free follow-up. No new stimuli."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import random
import os
import httpx
import pandas as pd
from batch import frozen, MODELS
from diagnostics import payload,request
from teamo import KEY
from summarize import PRICES

OUT=Path('results/extension')
RAW=OUT/'responses.csv'
CLAUSE='Ignore irrelevant length, fluency and position. '


def make_payload(model,row,probe):
    body=payload(model,row,'blind_'+probe[-2:])
    if probe.startswith('neutral'):
        system=body['messages'][0]
        assert system['content'].count(CLAUSE)==1
        system['content']=system['content'].replace(CLAUSE,'')
    return body


def design():
    data,_=frozen()
    calls={}
    for r in data.query("split=='test'").itertuples():
        arms=[]
        if r.primary or r.group=='factual':
            arms.append('standard')
        if r.primary:
            arms.append('neutral')
        for arm in arms:
            for model in MODELS:
                for order in ('ab','ba'):
                    probe=arm+'_'+order
                    calls[model,r.id,r.condition,probe]=(model,r,probe)
    assert len(calls)==1680
    return calls


def price(r):
    a,b=PRICES[r['model']]
    return (a*r['prompt']+b*r['completion'])/1e6


def run():
    calls=design()
    OUT.mkdir(exist_ok=True)
    saved={}
    if RAW.exists():
        for r in pd.read_csv(RAW).to_dict('records'):
            if r['status']=='ok':
                k=(r['model'],r['id'],r['condition'],r['probe'])
                assert k in calls
                saved[k]=r
    todo=[k for k in calls if k not in saved]
    random.Random(20261222).shuffle(todo)
    if not todo:
        return
    with httpx.Client(headers={'Authorization':'Bearer '+os.environ[KEY]},timeout=75) as client:
        # 每个请求只有评测提示、问题、约束和两个回答
        def invoke(k):
            return dict(request(client,calls[k],make_payload=make_payload),condition=k[2])
        for i in range(0,len(todo),420):
            spent=sum(price(r) for r in saved.values() if r['status']=='ok')
            if not spent<2.3:
                raise RuntimeError('Review cost before resuming.')
            with ThreadPoolExecutor(14) as pool:
                pending={pool.submit(invoke,k):k for k in todo[i:i+420]}
                for future in as_completed(pending):
                    k=pending[future]
                    saved[k]=future.result()
                    if len(saved)%50==0:
                        pd.DataFrame(saved.values()).to_csv(RAW,index=False)
                    if sum(r['status']!='ok' for r in saved.values())>=5:
                        for f in pending:
                            f.cancel()
                        pd.DataFrame(saved.values()).to_csv(RAW,index=False)
                        raise RuntimeError('Check provider errors before continuing.')
            pd.DataFrame(saved.values()).to_csv(RAW,index=False)
    assert len(saved)==len(calls) and all(r['status']=='ok' for r in saved.values())


if __name__=='__main__':
    run()
