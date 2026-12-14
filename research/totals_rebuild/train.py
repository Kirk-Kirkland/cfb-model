"""
Totals rebuild: train 2021-23, tune on 2024. The 2025-26 test is NOT run here.

Target: actual - line. Two versions:
  open : bet at the opening line; features may not use anything after the open
  close: bet at the closing line; may use the close and the open->close move
Weeks 3+ only (decided before looking).
"""
import json, sys, math
import numpy as np
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.preprocessing import StandardScaler

F = json.load(open('/home/claude/work/rebuild/features.json'))
F = [f for f in F if f['week'] >= 3 and f['open'] is not None]

BASE = ['week', 'neutral', 'indoor', 'conf_game', 'p4_home', 'p4_away', 'talent_sum', 'ret_sum',
        'trend', 'trend_n']
RAT = ['pts_h', 'pts_a', 'ppa_h', 'ppa_a', 'sr_h', 'sr_a', 'expl_h', 'expl_a', 'plays_h', 'plays_a']


def X_of(rows, mode, weather=False):
    out = []
    for f in rows:
        line = f[mode]
        spr = f['spread_' + mode] if f['spread_' + mode] is not None else f['spread_close'] or 0
        v = [line, abs(spr), f['proj_pts'] - line, (f['pts_h'] or 0) - (f['pts_a'] or 0)]
        v += [float(f[k] or 0) for k in BASE]
        v += [float(f[k] or 0) for k in RAT]
        v += [min(f['gp_home'], f['gp_away'])]
        if mode == 'close':
            v += [f['close'] - f['open']]
        if weather:
            v += [0 if f['indoor'] else (f['wind_obs'] or 0), 0 if f['indoor'] else (f['temp_obs'] or 70)]
        out.append(v)
    return np.array(out, float)


def y_of(rows, mode):
    return np.array([f['actual'] - f[mode] for f in rows], float)


def evaluate(pred, rows, mode, ths=(1, 2, 3, 4, 5)):
    y = y_of(rows, mode)
    mae_line = np.mean(np.abs(y))
    mae_mod = np.mean(np.abs(y - pred))
    slope = np.polyfit(pred, y, 1)[0] if np.std(pred) > 0 else 0.0
    corr = np.corrcoef(pred, y)[0, 1] if np.std(pred) > 0 else 0.0
    res = dict(n=len(y), mae_line=round(mae_line, 3), mae_model=round(mae_mod, 3),
               slope=round(slope, 3), corr=round(corr, 3), bets={})
    for t in ths:
        sel = np.abs(pred) >= t
        push = y == 0
        win = ((y > 0) == (pred > 0)) & sel & ~push
        loss = ((y > 0) != (pred > 0)) & sel & ~push
        w, l = int(win.sum()), int(loss.sum())
        res['bets'][t] = (w, l, round(100 * w / (w + l), 1) if w + l else None,
                          round(w * 0.9091 - l, 1))
    return res


def split(rows, seasons):
    return [f for f in rows if f['season'] in seasons]


TRAIN, VAL = (2021, 2022, 2023), (2024,)


def fit_predict(kind, param, tr, va, mode, weather=False):
    Xtr, Xva = X_of(tr, mode, weather), X_of(va, mode, weather)
    ytr = y_of(tr, mode)
    if kind == 'ridge':
        sc = StandardScaler().fit(Xtr)
        m = Ridge(alpha=param).fit(sc.transform(Xtr), ytr)
        return m.predict(sc.transform(Xva)), m, sc
    m = HistGradientBoostingRegressor(max_depth=param[0], learning_rate=0.03, max_iter=param[1],
                                      min_samples_leaf=60, l2_regularization=1.0, random_state=0).fit(Xtr, ytr)
    return m.predict(Xva), m, None


if __name__ == '__main__':
    tr, va = split(F, TRAIN), split(F, VAL)
    print('train', len(tr), 'val', len(va))
    for mode in ('open', 'close'):
        for weather in (False, True):
            for kind, params in (('ridge', (10, 100, 1000, 5000)), ('gbm', ((2, 100), (2, 300), (3, 200)))):
                for p in params:
                    pred, _, _ = fit_predict(kind, p, tr, va, mode, weather)
                    r = evaluate(pred, va, mode)
                    print(f"{mode:5} wx={int(weather)} {kind:5} {str(p):9} mae line {r['mae_line']} model {r['mae_model']} "
                          f"slope {r['slope']:+.2f} corr {r['corr']:+.3f} bets " +
                          ' '.join(f"{t}:{b[0]}-{b[1]}" for t, b in r['bets'].items()))
