"""
Leak-free feature table for the totals rebuild.

Rule: every feature for a game in week w of season s uses only games from
weeks < w of season s (plus the full prior season and preseason data). Same-week
Thursday/Friday games are excluded even though they kick off first:
conservative, never leaky.

Lines: median across providers, opening and closing separately.
Target: actual total - line (open and close versions).
"""
import gzip, json, sys, statistics as st, collections
import numpy as np

RAW = '/home/claude/raw/raw_{}.json.gz'
SEASONS = [2021, 2022, 2023, 2024, 2025, 2026]
P4 = {'SEC', 'Big Ten', 'Big 12', 'ACC', 'Pac-12'}   # Pac-12 counted P4 through 2023 only (below)


def load(s):
    return json.load(gzip.open(RAW.format(s), 'rt'))


def med(v):
    v = [x for x in v if x is not None]
    return float(st.median(v)) if v else None


def lines_by_game(L):
    out = {}
    for g in L or []:
        ls = g.get('lines') or []
        out[g['id']] = dict(
            close=med([l.get('overUnder') for l in ls]),
            open=med([l.get('overUnderOpen') for l in ls]),
            spread_close=med([l.get('spread') for l in ls]),
            spread_open=med([l.get('spreadOpen') for l in ls]),
            n_books=len(ls))
    return out


def ridge_prior(rows, teams, prior, lam, hfa_free=True):
    """Fit y = mu + a[team] - d[opp] + h*home for 'off/def' style ratings.
    rows: (off_team, def_team, is_home_for_off, neutral, y, w).
    Ridge toward prior {team: (a0, d0)}. Returns (mu, h, a, d)."""
    ix = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    k = 2 * n + 2
    X = np.zeros((len(rows), k)); y = np.zeros(len(rows)); w = np.zeros(len(rows))
    for r, (o, d, home, neu, val, wt) in enumerate(rows):
        X[r, 0] = 1
        X[r, 1] = 0 if neu else (1 if home else -1)
        X[r, 2 + ix[o]] = 1
        X[r, 2 + n + ix[d]] = -1
        y[r] = val; w[r] = wt
    b0 = np.zeros(k)
    for t, (a0, d0) in prior.items():
        if t in ix:
            b0[2 + ix[t]] = a0; b0[2 + n + ix[t]] = d0
    R = np.eye(k) * lam; R[0, 0] = 1e-6; R[1, 1] = 1e-6
    if len(rows):
        b0[0] = np.average(y, weights=w)
    W = w[:, None]
    A = X.T @ (X * W) + R
    bvec = X.T @ (w * y) + R @ b0
    b = np.linalg.solve(A, bvec)
    a = {t: b[2 + ix[t]] for t in teams}; d = {t: b[2 + n + ix[t]] for t in teams}
    return b[0], b[1], a, d


METRICS = ['pts', 'ppa', 'sr', 'expl', 'plays']   # per-team-game offense values


def team_game_rows(games, adv, fbs):
    """One row per team-game (team on offense): week, team, opp, home, neutral, metrics."""
    av = {(a['gameId'], a['team']): a for a in adv or []}
    out = []
    for g in games:
        if g.get('homePoints') is None or g.get('awayPoints') is None:
            continue
        if g['homeTeam'] not in fbs and g['awayTeam'] not in fbs:
            continue
        for side, opp, pts, home in (('homeTeam', 'awayTeam', 'homePoints', True), ('awayTeam', 'homeTeam', 'awayPoints', False)):
            t, o = g[side], g[opp]
            a = av.get((g['id'], t))
            off = (a or {}).get('offense') or {}
            out.append(dict(week=g['week'], team=t, opp=o, home=home, neutral=bool(g.get('neutralSite')),
                            pts=g[pts], ppa=off.get('ppa'), sr=off.get('successRate'),
                            expl=off.get('explosiveness'), plays=off.get('plays'),
                            drives=off.get('drives')))
    return out


def fbs_set(games):
    s = set()
    for g in games:
        if g.get('homeClassification') == 'fbs': s.add(g['homeTeam'])
        if g.get('awayClassification') == 'fbs': s.add(g['awayTeam'])
    return s


def build():
    data = {s: load(s) for s in SEASONS}
    prior_final = {}           # season -> {metric: {team: (a, d)}}
    feats = []
    for s in SEASONS:
        D = data[s]
        games = [g for g in D['games'] if g.get('seasonType') == 'regular']
        fbs = fbs_set(games)
        tg = team_game_rows(games, D['adv'], fbs)
        L = lines_by_game(D['lines'])
        indoor = {w['id']: bool(w.get('gameIndoors')) for w in (D['weather'] or [])}
        wind = {w['id']: w.get('windSpeed') for w in (D['weather'] or [])}
        temp = {w['id']: w.get('temperature') for w in (D['weather'] or [])}
        tal = {t['team']: t['talent'] for t in (D['talent'] or [])}
        ret = {t['team']: t.get('percentPPA') for t in (D['returning'] or [])}
        conf = {}
        for g in games:
            conf[g['homeTeam']] = g.get('homeConference'); conf[g['awayTeam']] = g.get('awayConference')
        p4 = set(P4) if s <= 2023 else set(P4) - {'Pac-12'}
        teams = sorted({r['team'] for r in tg} | {r['opp'] for r in tg})
        # Prior: last season's final ratings regressed halfway to average.
        pr = {m: {t: (0.5 * a, 0.5 * d) for t, (a, d) in prior_final.get(s - 1, {}).get(m, {}).items()}
              for m in METRICS}
        # Season-to-date O/U residual per team: (week, team, actual - close)
        ou = collections.defaultdict(list)
        for g in games:
            l = L.get(g['id'])
            if l and l['close'] is not None and g.get('homePoints') is not None:
                r = g['homePoints'] + g['awayPoints'] - l['close']
                ou[g['homeTeam']].append((g['week'], r)); ou[g['awayTeam']].append((g['week'], r))
        weeks = sorted({g['week'] for g in games})
        lam = {'pts': 8.0, 'ppa': 8.0, 'sr': 8.0, 'expl': 8.0, 'plays': 8.0}
        for w in weeks + [max(weeks) + 1]:
            past = [r for r in tg if r['week'] < w]
            rat = {}
            for m in METRICS:
                rows = [(r['team'], r['opp'], r['home'], r['neutral'], r[m], 1.0) for r in past if r[m] is not None]
                rat[m] = ridge_prior(rows, teams, pr[m], lam[m]) if rows else (None, 0.0, {}, {})
            gp = collections.Counter(r['team'] for r in past)
            if w == max(weeks) + 1:
                prior_final[s] = {m: {t: (rat[m][2].get(t, 0.0), rat[m][3].get(t, 0.0)) for t in teams} for m in METRICS}
                break
            for g in games:
                if g['week'] != w or g.get('homePoints') is None:
                    continue
                h, a = g['homeTeam'], g['awayTeam']
                if h not in fbs or a not in fbs:
                    continue
                l = L.get(g['id'])
                if not l or l['close'] is None:
                    continue
                neu = bool(g.get('neutralSite'))
                f = dict(season=s, week=w, id=g['id'], home=h, away=a, neutral=neu,
                         conf_game=bool(g.get('conferenceGame')),
                         p4_home=conf.get(h) in p4, p4_away=conf.get(a) in p4,
                         actual=g['homePoints'] + g['awayPoints'],
                         margin=g['homePoints'] - g['awayPoints'],
                         close=l['close'], open=l['open'], spread_close=l['spread_close'],
                         spread_open=l['spread_open'], n_books=l['n_books'],
                         indoor=indoor.get(g['id'], False),
                         wind_obs=wind.get(g['id']), temp_obs=temp.get(g['id']),
                         gp_home=gp.get(h, 0), gp_away=gp.get(a, 0),
                         talent_sum=(tal.get(h, 0) or 0) + (tal.get(a, 0) or 0),
                         ret_sum=(ret.get(h) or 0) + (ret.get(a) or 0))
                for m in METRICS:
                    mu, hf, A, Dd = rat[m]
                    if mu is None:
                        f[f'{m}_h'] = f[f'{m}_a'] = None; continue
                    sgn = 0 if neu else 1
                    f[f'{m}_h'] = mu + A.get(h, 0) - Dd.get(a, 0) + sgn * hf     # home offense vs away D
                    f[f'{m}_a'] = mu + A.get(a, 0) - Dd.get(h, 0) - sgn * hf
                f['proj_pts'] = (f['pts_h'] or 0) + (f['pts_a'] or 0)
                th = [r for (wk, r) in ou[h] if wk < w]; ta = [r for (wk, r) in ou[a] if wk < w]
                f['trend'] = (st.mean(th) + st.mean(ta)) / 2 if th and ta else 0.0
                f['trend_n'] = min(len(th), len(ta))
                feats.append(f)
        print(s, 'rows', sum(1 for x in feats if x['season'] == s), file=sys.stderr)
    return feats


if __name__ == '__main__':
    F = build()
    json.dump(F, open('/home/claude/work/rebuild/features.json', 'w'))
    print(len(F))
