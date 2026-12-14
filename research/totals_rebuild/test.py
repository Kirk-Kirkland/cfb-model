import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from train import F, split, X_of, y_of
from val3 import ydm
mode='open'
tr=split(F,(2021,2022,2023,2024))
m=HistGradientBoostingRegressor(max_depth=2,learning_rate=0.03,max_iter=100,min_samples_leaf=60,l2_regularization=1.0,random_state=0).fit(X_of(tr,mode),ydm(tr,mode))
t=np.quantile(np.abs(m.predict(X_of(tr,mode))),0.85)
print('threshold',round(t,2))
allp=[];ally=[]
for s in (2025,2026):
    R=split(F,(s,)); p=m.predict(X_of(R,mode)); y=y_of(R,mode); allp+=list(p); ally+=list(y)
    yc=np.array([f['actual']-f['close'] for f in R]); mv=np.array([f['close']-f['open'] for f in R])
    sel=(np.abs(p)>=t)
    def rec(yy,mask):
        m_=mask&(yy!=0); w=int(((yy>0)==(p>0))[m_].sum()); l=int(m_.sum())-w; return w,l
    wo,lo=rec(y,sel); wc,lc=rec(yc,sel)
    toward=np.sign(mv[sel])==np.sign(p[sel]); away=np.sign(mv[sel])==-np.sign(p[sel])
    clv=float(np.mean(mv[sel]*np.sign(p[sel])))
    sl=np.polyfit(p,y,1)[0]
    print(s,'games',len(R),'corr',round(np.corrcoef(p,y)[0,1],3),'slope',round(sl,2),
          'mae line',round(np.mean(np.abs(y)),2),'mae model',round(np.mean(np.abs(y-p)),2),
          '| bets',int(sel.sum()),'at open',f'{wo}-{lo}',f'{100*wo/(wo+lo):.1f}%','at close',f'{wc}-{lc}',
          '| line moved toward',int(toward.sum()),'away',int(away.sum()),'avg CLV pts',round(clv,2),'overs',int((p[sel]>0).sum()))
p=np.array(allp);y=np.array(ally)
A=np.vstack([p,np.ones_like(p)]).T; b,res,_,_=np.linalg.lstsq(A,y,rcond=None)
r=y-A@b; se=np.sqrt((r@r/(len(y)-2))/np.sum((p-p.mean())**2))
print('pooled slope',round(b[0],2),'se',round(se,2),'corr',round(np.corrcoef(p,y)[0,1],3))
