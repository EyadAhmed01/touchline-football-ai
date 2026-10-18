"""Dependency-free logistic shot model with chronological, match-disjoint evaluation."""
import math
from .data import write_json

FEATURE_NAMES = ['bias','distance / 120','goal angle / pi','header']

def features(e):
    x,y = e['location'][:2]
    dx = max(0.01,120-x)
    angle = abs(math.atan2(44-y,dx)-math.atan2(36-y,dx))
    return [1, math.hypot(dx,40-y)/120, angle/math.pi, float(e['body']=='Head')]

def predict(w,x):
    z = max(-30,min(30,sum(a*b for a,b in zip(w,x))))
    return 1/(1+math.exp(-z))

def metrics(ys, ps):
    if not ys: raise ValueError('No test shots')
    n = len(ys)
    auc = None
    positive = [p for y,p in zip(ys,ps) if y]
    negative = [p for y,p in zip(ys,ps) if not y]
    if positive and negative:
        # Mann–Whitney statistic with average ranks for ties, O(n log n).
        ordered = sorted(zip(ps,ys)); rank_sum = 0; i = 0
        while i < n:
            j = i+1
            while j < n and ordered[j][0] == ordered[i][0]: j += 1
            rank_sum += ((i+1+j)/2)*sum(y for _,y in ordered[i:j]); i=j
        auc = (rank_sum-len(positive)*(len(positive)+1)/2)/(len(positive)*len(negative))
    calibration = []
    for lo in [0,.2,.4,.6,.8]:
        pairs = [(y,p) for y,p in zip(ys,ps) if lo<=p<lo+.2 or (lo==.8 and p==1)]
        if pairs: calibration.append({'lower':lo,'count':len(pairs),'predicted':sum(p for y,p in pairs)/len(pairs),'observed':sum(y for y,p in pairs)/len(pairs)})
    return {'shots':n, 'goals':sum(ys),'brier':sum((y-p)**2 for y,p in zip(ys,ps))/n,
        'log_loss':-sum(y*math.log(max(1e-12,p))+(1-y)*math.log(max(1e-12,1-p)) for y,p in zip(ys,ps))/n,
        'roc_auc':auc,'calibration':calibration}

def train(ds, output=None):
    matches = sorted(ds['matches'],key=lambda m:(m['date'],m['id']))
    if len(matches)<4: raise ValueError('At least four matches required for a match-disjoint evaluation')
    split = max(2,int(len(matches)*.75))
    training, test = matches[:split],matches[split:]
    shots = lambda ms: [e for m in ms for e in m['events'] if e['type']=='Shot' and e['location']]
    tr,te = shots(training),shots(test)
    if len(tr)<20 or not te or len({e['goal'] for e in tr})<2: raise ValueError('Insufficient shots or goal classes for training')
    xs,ys = [features(e) for e in tr],[int(e['goal']) for e in tr]
    # Smoothed prevalence, fit only on training data.
    prior = (sum(ys)+1)/(len(ys)+2)
    w=[math.log(prior/(1-prior)),0,0,0]
    for _ in range(1800):
        gradients=[0.0]*4
        for x,y in zip(xs,ys):
            error=predict(w,x)-y
            for j in range(4): gradients[j]+=error*x[j]
        for j in range(4): w[j]-=.4*(gradients[j]/len(xs)+(.002*w[j] if j else 0))
    ty=[int(e['goal']) for e in te]
    model={'schema':1,'dataset':ds['kind'],'revision':ds['revision'],'features':FEATURE_NAMES,'weights':w,
        'method':'L2 logistic regression, fixed 1800 full-batch steps; no test-set tuning',
        'train_matches':[m['id'] for m in training],'test_matches':[m['id'] for m in test],
        'train_shots':len(tr), 'train_goal_rate':prior, 'excluded_missing_locations':sum(e['type']=='Shot' and not e['location'] for m in matches for e in m['events']),
        'evaluation':{'logistic':metrics(ty,[predict(w,features(e)) for e in te]),'constant':metrics(ty,[prior]*len(te))},
        'limitations':['Small chronological holdout; no claim of generalization.','No opponent/league adjustment, confidence intervals or hyperparameter search.','Synthetic evaluation tests mechanics only.' if ds['kind']=='demo' else 'Historical selected matches; obtain more seasons for robust validation.']}
    provider=[e for e in te if e['xg'] is not None]
    if provider: model['evaluation']['synthetic_reference' if ds['kind']=='demo' else 'provider_reference']=metrics([int(e['goal']) for e in provider],[e['xg'] for e in provider])
    if output: write_json(output, model)
    return model
