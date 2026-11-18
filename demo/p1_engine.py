"""P1 synthetic-only contract, illustrative rule engine, point-in-time feature builder.
No patient data, validated clinical inference, or prescribing recommendation.
"""
import copy
import json
import hashlib
from datetime import datetime, timezone

SCHEMA_VERSION = 'P1-SYNTHETIC-1.0'
RULE_VERSION = 'P1-DEMO-RULES-1.0'
FEATURE_VERSION = 'P1-POINT-IN-TIME-1.0'

RULES = [
 {'id':'DEMO_ADMIN_UNVERIFIED','severity':'DATA_GAP','description':'Administration verification missing','kind':'missing_admin'},
 {'id':'DEMO_BASELINE_MISSING','severity':'DATA_GAP','description':'Baseline renal measurement missing','kind':'missing_baseline'},
 {'id':'DEMO_ROUTE_AMBIGUOUS','severity':'REVIEW','description':'Route not yet clinically adjudicated','kind':'ambiguous_route'},
 {'id':'DEMO_CHEMISTRY_TREND','severity':'REVIEW','description':'Illustrative creatinine trend requires manual assessment; not AKI classification','kind':'trend'},
]

SYNTHETIC_RECORDS = [
 {'case_id':'SYN-001','anchor_time':'2026-08-10T12:00:00Z','ward':'Synthetic Medical Ward','drug':'Vancomycin + Piperacillin/Tazobactam','route':'IV','admin_verified':False,'observations':[{'time':'2026-08-09T11:00:00Z','kind':'creatinine','value':1.0,'unit':'mg/dL'},{'time':'2026-08-10T09:00:00Z','kind':'creatinine','value':1.2,'unit':'mg/dL'},{'time':'2026-08-11T09:00:00Z','kind':'creatinine','value':2.0,'unit':'mg/dL'}]},
 {'case_id':'SYN-002','anchor_time':'2026-08-12T10:00:00Z','ward':'Synthetic ICU','drug':'Vancomycin + Cefepime','route':'IV','admin_verified':False,'observations':[{'time':'2026-08-11T09:00:00Z','kind':'creatinine','value':0.9,'unit':'mg/dL'}]},
 {'case_id':'SYN-003','anchor_time':'2026-08-12T11:00:00Z','ward':'Synthetic Ward','drug':'Vancomycin ophthalmic','route':'ophthalmic','admin_verified':False,'observations':[]},
 {'case_id':'SYN-004','anchor_time':'2026-08-13T11:00:00Z','ward':'Synthetic Ward','drug':'Vancomycin','route':'PB','admin_verified':False,'observations':[]},
]

def _dt(value):
    if not isinstance(value,str): raise ValueError('timestamp must be ISO string')
    x=datetime.fromisoformat(value.replace('Z','+00:00'))
    if x.tzinfo is None or x.utcoffset() is None: raise ValueError('timestamp must include timezone')
    return x.astimezone(timezone.utc)

def validate(record):
    if not isinstance(record,dict) or record.get('case_id') not in {r['case_id'] for r in SYNTHETIC_RECORDS}:
        raise ValueError('Only bundled synthetic case IDs allowed')
    if record not in SYNTHETIC_RECORDS: raise ValueError('Externally supplied or modified record rejected')
    anchor=_dt(record['anchor_time'])
    for obs in record['observations']:
        _dt(obs['time'])
        if obs['kind']!='creatinine' or obs['unit']!='mg/dL' or type(obs['value']) not in (int,float) or not 0<=obs['value']<=30:
            raise ValueError('Invalid synthetic observation')
    return anchor

def compute(record):
    anchor=validate(record)
    prior=sorted(((_dt(o['time']),o['value']) for o in record['observations'] if _dt(o['time'])<=anchor), key=lambda a:a[0])
    future=sum(_dt(o['time'])>anchor for o in record['observations'])
    last=prior[-1][1] if prior else None
    baseline=prior[0][1] if prior else None
    # Illustrative features only; not a renal baseline for KDIGO and not a prediction model.
    features={'case_id':record['case_id'],'as_of_utc':record['anchor_time'], 'last_prior_scr_mg_dl':last,'first_observed_prior_scr_mg_dl':baseline,'prior_scr_count':len(prior),'route_raw':record['route'],'administration_verified':record['admin_verified'],'feature_version':FEATURE_VERSION}
    alerts=[]
    for rule in RULES:
        k=rule['kind']; triggered= (k=='missing_admin' and not record['admin_verified']) or (k=='missing_baseline' and not prior) or (k=='ambiguous_route' and record['route'].lower() in {'pb','ip','unknown'}) or (k=='trend' and len(prior)>=2 and prior[-1][1]-prior[0][1]>=0.3)
        if triggered: alerts.append({a:rule[a] for a in ('id','severity','description')})
    return {'schema_version':SCHEMA_VERSION,'case_id':record['case_id'],'features':features,'alerts':alerts,'future_observations_ignored':future,'status':'ILLUSTRATIVE_REVIEW_ONLY','not_aki_outcome':True,'not_risk_prediction':True,'not_treatment_advice':True}

def all_results(): return [compute(copy.deepcopy(r)) for r in SYNTHETIC_RECORDS]

def self_test():
    results=all_results()
    assert len(results)==4 and results[0]['future_observations_ignored']==1
    assert results[0]['features']['last_prior_scr_mg_dl']==1.2
    assert 'DEMO_ROUTE_AMBIGUOUS' in [a['id'] for a in results[3]['alerts']]
    assert results[2]['features']['prior_scr_count']==0
    fake=copy.deepcopy(SYNTHETIC_RECORDS[0]);fake['case_id']='REAL-123'
    try: compute(fake)
    except ValueError: pass
    else: raise AssertionError('non-synthetic allowed')
    altered=copy.deepcopy(SYNTHETIC_RECORDS[0]);altered['observations'][0]['value']=3.0
    try: compute(altered)
    except ValueError: pass
    else: raise AssertionError('untrusted modified record allowed')
    print('P1 ENGINE SELF-TEST PASS: bundle-only, temporal leakage guard, missingness, explainable rules')

if __name__=='__main__': self_test()
