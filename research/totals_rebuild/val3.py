import numpy as np, json
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.preprocessing import StandardScaler
from train import F, split, X_of, y_of
def ydm(rows,mode):
    y=y_of(rows,mode).copy(); s=np.array([f['season'] for f in rows])
    for v in set(s): y[s==v]-=y[s==v].mean()
    return y
def fit(kind,p,tr,mode,wx):
    X=X_of(tr,mode,wx); y=ydm(tr,mode)
    if kind=='ridge':
        sc=StandardScaler().fit(X); m=Ridge(alpha=p).fit(sc.transform(X),y)
        return lambda R: m.predict(sc.transform(X_of(R,mode,wx)))
    m=HistGradientBoostingRegressor(max_depth=p[0],learning_rate=0.03,max_iter=p[1],min_samples_leaf=60,l2_regularization=1.0,random_state=0).fit(X,y)
    return lambda R: m.predict(X_of(R,mode,wx))
cfgs=[('ridge',100),('ridge',1000),('ridge',3000),('ridge',10000),('gbm',(2,100)),('gbm',(2,200))]
res={}
for mode in ('open','close'):
  for wx in (False,True):
    for kind,p in cfgs:
        cs=[];W=L=0;txt=[]
        for tr_s,va_s in (((2021,2022),(2023,)),((2021,2022,2023),(2024,))):
            tr,va=split(F,tr_s),split(F,va_s)
            f=fit(kind,p,tr,mode,wx); pv=f(va); ptr=f(tr)
            y=y_of(va,mode); c=np.corrcoef(pv,y)[0,1]; cs.append(c)
            t=np.quantile(np.abs(ptr),0.85)          # threshold from TRAINING predictions
            sel=(np.abs(pv)>=t)&(y!=0); w=int(((y>0)==(pv>0))[sel].sum()); l=int(sel.sum())-w
            W+=w;L+=l; txt.append(f"{va_s[0]} corr {c:+.3f} top15% {w}-{l} ov{(pv[sel]>0).mean():.0%}")
        res[(mode,wx,kind,str(p))]=np.mean(cs)
        print(mode,int(wx),kind,p,'| '.join(txt),f'| both {W}-{L} {100*W/(W+L):.1f}% avg corr {np.mean(cs):+.3f}')
