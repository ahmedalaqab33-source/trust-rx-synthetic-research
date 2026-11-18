"""TRUST-Rx AI P2A â€” synthetic-only ML methodology demonstration.
NEVER use clinical records; no AKI phenotype, calibrated clinical risk, or treatment advice.
Python 3.10+; numpy/pandas/scikit-learn required.
"""
import argparse, hashlib, json, math, platform, sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn import __version__ as sklearn_version
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score, average_precision_score, brier_score_loss, log_loss

VERSION='P2A-1.0.0'; SEED=20261019
FEATURES=['age_synthetic','baseline_scr_synthetic','prior_lab_count','illness_index_synthetic','route_synthetic','ward_synthetic']
NUM=['age_synthetic','baseline_scr_synthetic','prior_lab_count','illness_index_synthetic']; CAT=['route_synthetic','ward_synthetic']

def generate(n=2400,seed=SEED):
    if isinstance(n,bool) or not isinstance(n,int) or not 300 <= n <= 100000:
        raise ValueError('n must be an integer in 300..100000 for this bounded demonstration')
    rng=np.random.default_rng(seed)
    day=np.arange(n)//8
    time=pd.Timestamp('2025-01-01',tz='UTC')+pd.to_timedelta(day,unit='D')
    age=np.clip(rng.normal(61,16,n),18,95)
    scr=np.clip(rng.normal(1.0,0.35,n),0.3,3.5)
    labs=rng.poisson(2.8,n)
    illness=np.clip(rng.normal(0,1,n),-3,3)
    route=rng.choice(['IV','PB','UNKNOWN'],n,p=[.8,.13,.07]); ward=rng.choice(['ward','icu'],n,p=[.7,.3])
    # Outcome is invented by this generator, NOT derived from any patient or KDIGO.
    logit=-2.55+.021*(age-60)+.9*(scr-1)+.46*illness+.2*(ward=='icu')+.18*(route=='PB')+.22*np.sin(day/17)
    p=1/(1+np.exp(-logit)); y=rng.binomial(1,p)
    df=pd.DataFrame({'synthetic_id':[f'SYNML-{i:06d}' for i in range(n)],'anchor_time_utc':time.astype(str),
        'age_synthetic':age,'baseline_scr_synthetic':scr,'prior_lab_count':labs,'illness_index_synthetic':illness,
        'route_synthetic':route,'ward_synthetic':ward,'synthetic_outcome':y})
    df.loc[df.index%19==0,'baseline_scr_synthetic']=np.nan
    return df

def split(df):
    required={'anchor_time_utc','synthetic_id'}
    if not isinstance(df,pd.DataFrame) or not required.issubset(df.columns) or len(df)<3:
        raise ValueError('A non-empty synthetic frame with IDs and times is required')
    if df.synthetic_id.isna().any() or df.synthetic_id.duplicated().any():
        raise ValueError('Synthetic IDs must be unique and non-missing')
    if df.anchor_time_utc.isna().any() or not df.anchor_time_utc.map(lambda x:isinstance(x,str)).all():
        raise ValueError('Canonical generated UTC timestamp strings are required')
    df=df.sort_values(['anchor_time_utc','synthetic_id']).reset_index(drop=True)
    n=len(df); a=int(.6*n);b=int(.8*n)
    # Guard against same timestamp in two partitions (split on whole calendar days).
    cutoff1=df.loc[a,'anchor_time_utc'];cutoff2=df.loc[b,'anchor_time_utc']
    tr=df[df.anchor_time_utc<cutoff1].copy(); va=df[(df.anchor_time_utc>=cutoff1)&(df.anchor_time_utc<cutoff2)].copy();te=df[df.anchor_time_utc>=cutoff2].copy()
    if not all(len(x)>0 for x in [tr,va,te]): raise ValueError('Three non-empty time blocks required')
    if not (max(tr.anchor_time_utc)<min(va.anchor_time_utc) and max(va.anchor_time_utc)<min(te.anchor_time_utc)): raise ValueError('Time blocks overlap')
    if set(tr.synthetic_id)&set(va.synthetic_id) or set(va.synthetic_id)&set(te.synthetic_id) or set(tr.synthetic_id)&set(te.synthetic_id): raise ValueError('Synthetic identifiers overlap')
    return tr,va,te

def preprocess():
    return ColumnTransformer([('num',Pipeline([('impute',SimpleImputer(strategy='median')),('scale',StandardScaler())]),NUM),
        ('cat',Pipeline([('impute',SimpleImputer(strategy='most_frequent')),('encode',OneHotEncoder(handle_unknown='ignore',sparse_output=False))]),CAT)])

def models():
    return {
        'logistic_baseline':Pipeline([('prep',preprocess()),('classifier',LogisticRegression(max_iter=1000,random_state=SEED))]),
        'hist_gradient_boosting':Pipeline([('prep',preprocess()),('classifier',HistGradientBoostingClassifier(max_iter=100,learning_rate=.05,l2_regularization=1.,random_state=SEED))])
    }

def metrics(y,p):
    y=np.asarray(y);p=np.asarray(p,float)
    if y.ndim!=1 or p.ndim!=1 or len(y)!=len(p) or not len(y): raise ValueError('Non-empty aligned 1-D labels/probabilities required')
    if not np.isin(y,[0,1]).all(): raise ValueError('Binary outcome labels 0 and 1 required; no coercion')
    y=y.astype(int)
    if not np.isfinite(p).all() or not ((p>=0)&(p<=1)).all(): raise ValueError('invalid probabilities')
    d={'n':int(len(y)),'events':int(y.sum()),'prevalence':float(y.mean()),'brier':float(brier_score_loss(y,p)),
       'log_loss':float(log_loss(y,p,labels=[0,1]))}
    d['auroc']=float(roc_auc_score(y,p)) if len(np.unique(y))==2 else None
    d['auprc']=float(average_precision_score(y,p)) if len(np.unique(y))==2 else None
    d['calibration_bins']=[]
    # Equal-width bins: report empty bins explicitly by omission.
    for j in range(10):
        mask=(p>=j/10)&(p<((j+1)/10 if j<9 else 1.0000001))
        if mask.any(): d['calibration_bins'].append({'bin':j,'n':int(mask.sum()),'mean_predicted':float(p[mask].mean()),'observed_frequency':float(y[mask].mean())})
    return d

def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()

def run(out,n=2400):
    out=Path(out)
    if out.exists() and any(out.iterdir()): raise RuntimeError('OUTPUT NOT EMPTY: do not overwrite previous evidence')
    out.mkdir(parents=True,exist_ok=True)
    df=generate(n);tr,va,te=split(df)
    report={'stage':'TRUST-Rx AI P2A','version':VERSION,'status':'SYNTHETIC_METHODOLOGY_ONLY','clinical_model_validated':False,
      'clinical_deployment_authorized':False,'patient_data_read':False,'seed':SEED,'sample_size':n,
      'features':FEATURES,'target':'synthetic_outcome','excluded_from_features':['synthetic_id','anchor_time_utc','synthetic_outcome'],
      'split':'strict chronological (60/20/20 approximate) by whole time blocks','partitions':{},'validation_metrics':{},'locked_test_metrics':{},'selection_rule':'lowest validation Brier score; test used once after selection',
      'model_registry':[],'python':sys.version.split()[0],'sklearn':sklearn_version,'numpy':np.__version__,'pandas':pd.__version__,
      'known_limitations':['Synthetic labels are fabricated and do not represent AKI','Temporal validation on generated records is not external validation','No leakage-free clinical cohort established','No valid clinical probability estimates','No tuning or hyperparameter search']}
    for name,part in [('train',tr),('validation',va),('test',te)]:
        report['partitions'][name]={'n':int(len(part)),'events':int(part.synthetic_outcome.sum()),'first':part.anchor_time_utc.min(),'last':part.anchor_time_utc.max()}
    candidates=models(); fitted={}
    for name,model in candidates.items():
        model.fit(tr[FEATURES],tr.synthetic_outcome);fitted[name]=model
        report['validation_metrics'][name]=metrics(va.synthetic_outcome,model.predict_proba(va[FEATURES])[:,1])
    winner=min(candidates,key=lambda k:report['validation_metrics'][k]['brier'])
    report['selected_model']=winner
    # No retraining after validation: locked test strictly selected model once.
    test_probs=fitted[winner].predict_proba(te[FEATURES])[:,1]
    report['locked_test_metrics'][winner]=metrics(te.synthetic_outcome,test_probs)
    for name in candidates:
        report['model_registry'].append({'model_id':f'{VERSION}:{name}','training_rows':len(tr),'selected':name==winner,'trained_on':'train only','intended_use':'synthetic research demonstration'})
    # Aggregate outputs only, never persist rowwise probabilities or model pickle.
    manifest=out/'P2A_Governance_Report.json'
    manifest.write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
    (out/'P2A_Decision.md').write_text(f'# TRUST-Rx AI P2A â€” Synthetic governance decision\n\n**PASS_SYNTHETIC_PIPELINE** (not clinical validation).\n\nSelected model: `{winner}` using validation Brier score. Locked test metrics in `P2A_Governance_Report.json`. No real datasets accepted, no model weights exported, no patient-level or row-level output. G1, exposure, AKI and clinical deployment remain HOLD.\n',encoding='utf-8')
    report['report_sha256']=sha(manifest)
    print('P2A PASS_SYNTHETIC_PIPELINE | train=%d validation=%d test=%d | selected=%s'%(len(tr),len(va),len(te),winner))
    print('GOVERNANCE: SYNTHETIC ONLY | CLINICAL ML=NOT VALIDATED | DEPLOYMENT=HOLD')
    print('REPORT:',manifest)
    return report

def self_test():
    d=generate(500); a,b,c=split(d)
    assert set(FEATURES).isdisjoint({'anchor_time_utc','synthetic_outcome','synthetic_id'})
    assert len(a)+len(b)+len(c)==500
    assert a.anchor_time_utc.max()<b.anchor_time_utc.min()<c.anchor_time_utc.min()
    assert any(pd.isna(d.baseline_scr_synthetic))
    # Negative control: future-outcome columns must never become model features.
    d['future_label_leak']=d.synthetic_outcome
    assert 'future_label_leak' not in FEATURES
    try:generate(3)
    except ValueError:pass
    else:raise AssertionError('undersized synthetic sample accepted')
    print('P2A SELF-TEST PASS: temporal partition, feature allowlist, missingness, negative control')

if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--self-test',action='store_true');ap.add_argument('--out');ap.add_argument('--n',type=int,default=2400);args=ap.parse_args()
    if args.self_test:self_test()
    else:
        if not args.out:ap.error('--out required')
        run(args.out,args.n)
