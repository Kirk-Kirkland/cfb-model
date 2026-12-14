# After-the-fact sensitivity check only. Not used to pick anything.
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from train import F, split, X_of, y_of
def ydm(rows,mode):
    y=y_of(rows,mode).copy(); s=np.array([f['season'] for f in rows])
    for v in set(s): y[s==v]-=y[s==v].mean()
    return y
tr=split(F,(2021,2022,2023,2024)); te=split(F,(2025,2026))
for a in (3000,10000):
    X=X_of(tr,'open');sc=StandardScaler().fit(X);m=Ridge(alpha=a).fit(sc.transform(X),ydm(tr,'open'))
    t=np.quantile(np.abs(m.predict(sc.transform(X))),0.85);p=m.predict(sc.transform(X_of(te,'open')));y=y_of(te,'open')
    sel=(np.abs(p)>=t)&(y!=0);w=int(((y>0)==(p>0))[sel].sum());l=int(sel.sum())-w
    print('ridge',a,'corr',round(np.corrcoef(p,y)[0,1],3),'bets',f'{w}-{l}',round(100*w/(w+l),1))
