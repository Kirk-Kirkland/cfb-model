"""
College Football Playoff bracket simulator. Market-first, model on paper.

Why it is built this way (see the CFP council notes, 2026-12-14): over 617 FBS
games in 2026 the model's margins missed by 12.09 points against the market
spread's 11.87, a 25% blend gained nothing, and the model picked straight-up
winners 70.8% of the time against 71.5% for the market favorite. So the model's
ratings get NO say in who advances. They are shown beside the market numbers
on paper, nothing more.

How the market numbers are built, all automatic:
  1. Market-implied power ratings: a weighted least-squares fit of every saved
     2026 DraftKings spread (data/history), recent weeks weighted more, plus
     every current bowl and CFP line on ESPN at triple weight. Same idea as the
     model's own rating fit, pointed at market prices instead of play data.
  2. Calibrated to the title-odds market (The Odds API outrights, median
     across books, power de-vigged): ratings are nudged until the bracket math
     reproduces the futures board.
  3. Any CFP game with a real line on ESPN uses that line directly. Any CFP
     game that is final uses the real result.
  4. Win probability = P(margin > 0), margin ~ Normal(line, 15.15). 15.15 is
     the 2026 spread miss on 617 FBS games. Round 1 has home field; the
     quarterfinals on are neutral. Bracket odds are computed exactly.

Outputs:
  docs/cfp.json                       live, rebuilt every run
  data/cfp/<season>_frozen.json       the pre-tournament prediction: the last
                                      run before the first CFP kickoff, never
                                      rewritten after it. That is what gets graded.

Usage: python web/cfp.py [--season 2026]
"""
import os, sys, json, glob, math, argparse, datetime, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SD = 15.15          # 2026 FBS: SD of (actual margin - market margin), n=617
HALF_LIFE = 6.0     # weeks; recent spreads count more
RIDGE = 2.0         # pulls thin-sample teams toward average
CURRENT_W = 3.0   # weight of each current postseason line vs a latest-week spread (1.0)


def season_for_today():
    t = datetime.date.today()
    return t.year if t.month >= 6 else t.year - 1


def ncdf(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def fit_ratings(rows):
    """rows: (home, away, neutral, margin_home, weight). Returns ({team: rating}, hfa).
    Ridge least squares on margin = r_home - r_away + hfa * (not neutral)."""
    import numpy as np
    teams = sorted({r[0] for r in rows} | {r[1] for r in rows})
    ix = {t: i for i, t in enumerate(teams)}
    n = len(teams)
    X = np.zeros((len(rows), n + 1))
    y = np.zeros(len(rows))
    w = np.zeros(len(rows))
    for k, (h, a, neu, m, wt) in enumerate(rows):
        X[k, ix[h]] = 1
        X[k, ix[a]] = -1
        X[k, n] = 0 if neu else 1
        y[k] = m
        w[k] = wt
    W = np.sqrt(w)[:, None]
    reg = np.eye(n + 1) * RIDGE
    reg[n, n] = 0.0                        # do not shrink home field
    beta = np.linalg.solve((X * W).T @ (X * W) + reg, (X * W).T @ (y * np.sqrt(w)))
    r = beta[:n] - beta[:n].mean()
    return {t: float(r[ix[t]]) for t in teams}, float(beta[n])


def history_rows(season, key):
    """Saved weekly cards -> fit rows. key='market' uses the DraftKings spread,
    key='model' uses the model's own projected margin."""
    rows, weeks = [], []
    for f in glob.glob(os.path.join(ROOT, 'data', 'history', f'{season}_wk*.json')):
        card = json.load(open(f))
        wk = card['meta']['week']
        for g in card.get('games', []):
            if g.get('fcs'):
                continue
            if key == 'market':
                if g.get('dk_spread') is None:
                    continue
                m = -g['dk_spread']
            else:
                if g.get('model_margin') is None:
                    continue
                m = g['model_margin']
            rows.append([g['home'], g['away'], bool(g.get('neutral')), m, wk])
            weeks.append(wk)
    last = max(weeks) if weeks else 0
    for r in rows:
        r[4] = 0.5 ** ((last - r[4]) / HALF_LIFE)
    return [tuple(r) for r in rows], last


def espn_post(season):
    """Every postseason game on ESPN's scoreboard (bowls and CFP): teams, line, status, score."""
    url = ('https://site.api.espn.com/apis/site/v2/sports/football/college-football/'
           f'scoreboard?seasontype=3&week=1&dates={season}&limit=200')
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            d = json.load(r)
    except Exception as e:
        print(f'  ESPN postseason fetch failed ({e}); using ratings only', file=sys.stderr)
        return []
    out = []
    for e in d.get('events', []):
        c = e['competitions'][0]
        notes = ' '.join(n.get('headline') or '' for n in c.get('notes', []))
        side = {x['homeAway']: x for x in c['competitors']}
        h, a = side.get('home'), side.get('away')
        if not h or not a:
            continue
        o = (c.get('odds') or [{}])[0]
        st = c['status']['type']
        out.append(dict(id=e['id'], date=e['date'], name=notes,
                        cfp='College Football Playoff' in notes,
                        neutral=bool(c.get('neutralSite')),
                        home=h['team'].get('location'), away=a['team'].get('location'),
                        home_full=h['team'].get('displayName'), away_full=a['team'].get('displayName'),
                        spread=o.get('spread'),             # home line, negative = home favored
                        final=st.get('completed', False),
                        home_score=int(h.get('score') or 0), away_score=int(a.get('score') or 0)))
    return out


FUT_URL = ('https://api.the-odds-api.com/v4/sports/americanfootball_ncaaf_championship_winner/odds'
           '?apiKey={key}&regions=us,eu&markets=outrights&oddsFormat=american')


def implied(price):
    return -price / (-price + 100) if price < 0 else 100 / (price + 100)


def power_devig(q):
    """Power method: find k with sum(q_i ** k) = 1. Unlike proportional de-vig
    it takes more of the hold out of longshots, which futures boards overprice
    (favorite-longshot bias)."""
    lo, hi = 1.0, 10.0
    for _ in range(100):
        k = (lo + hi) / 2
        if sum(v ** k for v in q.values()) > 1:
            lo = k
        else:
            hi = k
    return {t: v ** k for t, v in q.items()}


def futures(full_names, path=None):
    """Title odds for the bracket teams: median implied probability across
    books, then power de-vigged. full_names: {team: 'Georgia Bulldogs', ...}.
    Source: The Odds API (env ODDS_API_KEY), or a JSON file of
    {"Georgia": -110, ...} American prices via --futures for testing."""
    if path:
        raw = json.load(open(path))
        q = {t: implied(v) for t, v in raw.items() if t in full_names}
        src = os.path.basename(path)
    else:
        key = os.environ.get('ODDS_API_KEY', '').strip()
        if not key:
            return None, 'no ODDS_API_KEY'
        try:
            with urllib.request.urlopen(FUT_URL.format(key=key), timeout=30) as r:
                d = json.load(r)
        except Exception as e:
            return None, f'odds api futures fetch failed ({e})'
        by = {}
        books = set()
        for ev in d:
            for b in ev.get('bookmakers', []):
                for m in b.get('markets', []):
                    if m.get('key') != 'outrights':
                        continue
                    books.add(b['key'])
                    for o in m.get('outcomes', []):
                        by.setdefault(o['name'], []).append(implied(o['price']))
        inv = {v: k for k, v in full_names.items()}
        q = {}
        for name, ps in by.items():
            t = inv.get(name)
            if t:
                ps = sorted(ps)
                q[t] = ps[len(ps) // 2]
        src = f'The Odds API, median of {len(books)} books'
    if len(q) < len(full_names) - 2:
        return None, f'futures cover only {len(q)} of {len(full_names)} teams'
    for t in full_names:                    # a team missing from the board: tiny
        q.setdefault(t, 0.002)
    return power_devig(q), src


def bracket_probs(B, seed, pw):
    """Exact probabilities, no simulation. pw(t1, t2, neutral) = P(t1 beats t2).
    Returns {team: {'QF','SF','NC','Champ': prob}}."""
    dist = {}
    for g in B['first_round']:
        h, a = seed[g['home']], seed[g['away']]
        p = pw(h, a, False)
        dist[g['slot']] = {h: p, a: 1 - p}
    reach = {t: {'QF': 0.0, 'SF': 0.0, 'NC': 0.0, 'Champ': 0.0} for t in seed.values()}

    def play(d1, d2, rnd_in, rnd_out):
        out = {}
        for t, p in d1.items():
            reach[t][rnd_in] += p
        for t, p in d2.items():
            reach[t][rnd_in] += p
        for t1, p1 in d1.items():
            for t2, p2 in d2.items():
                w = pw(t1, t2, True)
                out[t1] = out.get(t1, 0) + p1 * p2 * w
                out[t2] = out.get(t2, 0) + p1 * p2 * (1 - w)
        return out
    for g in B['quarterfinals']:
        dist[g['slot']] = play({seed[g['bye']]: 1.0}, dist[g['vs']], 'QF', 'SF')
    for g in B['semifinals']:
        dist[g['slot']] = play(dist[g['a']], dist[g['b']], 'SF', 'NC')
    f = B['final']
    champ = play(dist[f['a']], dist[f['b']], 'NC', 'Champ')
    for t, p in champ.items():
        reach[t]['Champ'] = p
    return reach


def find_game(games, t1, t2):
    for g in games:
        if {g['home'], g['away']} == {t1, t2}:
            return g
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--season', type=int, default=season_for_today())
    ap.add_argument('--futures', default=None, help='test only: JSON of American title prices')
    a = ap.parse_args()

    bpath = os.path.join(ROOT, 'data', 'cfp', f'{a.season}_bracket.json')
    if not os.path.exists(bpath):
        print(f'  no bracket file for {a.season}; nothing to do', file=sys.stderr)
        return
    B = json.load(open(bpath))
    seed = {int(k): v for k, v in B['seeds'].items()}
    teams = list(seed.values())
    rseed = {v: k for k, v in seed.items()}

    post = espn_post(a.season)
    games = [g for g in post if g['cfp']]
    mrows, last_wk = history_rows(a.season, 'market')
    # Current postseason lines (bowls and CFP) join the fit at CURRENT_W each.
    # They are today's prices, with opt-outs and injuries in them, and bowls
    # are cross-conference. The regular-season cards start in week 4, after
    # most non-conference games, so without these the fit barely knows how the
    # conferences compare. In the first build, before this was added, Boise
    # State rated ahead of Texas, which the market has at -18.5.
    known = {r[0] for r in mrows} | {r[1] for r in mrows}
    cur = [(g['home'], g['away'], g['neutral'], -g['spread'], CURRENT_W) for g in post
           if g.get('spread') is not None and not g['final']
           and g['home'] in known and g['away'] in known]
    mkt, hfa = fit_ratings(mrows + cur)
    drows, _ = history_rows(a.season, 'model')
    mdl, mhfa = fit_ratings(drows)
    missing = [t for t in teams if t not in mkt]
    if missing:
        raise SystemExit(f'no market rating for {missing}: check team names in the bracket file')
    base = {t: mkt[t] for t in teams}

    def game_line(t1, t2, neutral, r):
        """(P(t1 wins), source, line for t1, final winner, espn game)."""
        g = find_game(games, t1, t2)
        if g and g['final']:
            w_ = g['home'] if g['home_score'] > g['away_score'] else g['away']
            return (1.0 if w_ == t1 else 0.0), 'final', None, w_, g
        if g and g.get('spread') is not None:
            line = -g['spread'] if g['home'] == t1 else g['spread']
            return ncdf(line / SD), 'line', line, None, g
        line = r[t1] - r[t2] + (0 if neutral else hfa)
        return ncdf(line / SD), 'ratings', line, None, g

    # Calibrate to the title-odds market. Season spreads alone put Notre Dame
    # ahead of Georgia; the futures board has Georgia a clear favorite. The
    # council's rule: when the two disagree, trust the market. So each team's
    # rating is nudged until the exact bracket math reproduces the de-vigged
    # title odds. Posted game lines and finals are never changed by this.
    full = {}
    for g in post:
        for side in ('home', 'away'):
            if g[side] in seed.values() and g.get(side + '_full'):
                full[g[side]] = g[side + '_full']
    target, fut_src = futures(full, a.futures)
    r = dict(base)
    if target:
        for _ in range(400):
            pr = bracket_probs(B, seed, lambda x, y, n: game_line(x, y, n, r)[0])
            worst = 0.0
            for t in teams:
                c = max(pr[t]['Champ'], 1e-5)
                step = 2.5 * (math.log(target[t]) - math.log(c))
                r[t] += max(-1.0, min(1.0, step))
                worst = max(worst, abs(target[t] - pr[t]['Champ']))
            if worst < 0.002:
                break
        print(f'  calibrated to futures ({fut_src}), worst miss {worst:.3f}', file=sys.stderr)
    else:
        print(f'  futures not used: {fut_src}', file=sys.stderr)

    pr = bracket_probs(B, seed, lambda x, y, n: game_line(x, y, n, r)[0])
    pr_base = bracket_probs(B, seed, lambda x, y, n: game_line(x, y, n, base)[0])
    table = sorted(({'team': t, 'seed': rseed[t],
                     'rating': round(r[t], 1), 'spread_rating': round(base[t], 1),
                     'model_rating': round(mdl.get(t, 0), 1),
                     'QF': round(pr[t]['QF'], 4), 'SF': round(pr[t]['SF'], 4),
                     'NC': round(pr[t]['NC'], 4), 'Champ': round(pr[t]['Champ'], 4),
                     'futures': round(target[t], 4) if target else None,
                     'champ_spreads_only': round(pr_base[t]['Champ'], 4)} for t in teams),
                   key=lambda x: -x['Champ'])

    # Chalk bracket: the more likely winner in every slot, played forward.
    picks, win = [], {}

    def pick(slot, t1, t2, neutral, rnd):
        p, src, line, final_w, g = game_line(t1, t2, neutral, r)
        ml = mdl.get(t1, 0) - mdl.get(t2, 0) + (0 if neutral else mhfa)
        w_ = final_w or (t1 if p >= 0.5 else t2)
        picks.append(dict(slot=slot, round=rnd, team1=t1, team2=t2, neutral=neutral,
                          p_team1=round(p, 3), source=src,
                          market_line_team1=round(line, 1) if line is not None else None,
                          pick=w_, model_line_team1=round(ml, 1), model_pick=t1 if ml >= 0 else t2,
                          kickoff=g['date'] if g else None, result=final_w))
        win[slot] = w_

    for g in B['first_round']:
        pick(g['slot'], seed[g['home']], seed[g['away']], False, 'First round')
    for g in B['quarterfinals']:
        pick(g['slot'], seed[g['bye']], win[g['vs']], True, f"Quarterfinal ({g['bowl']})")
    for g in B['semifinals']:
        pick(g['slot'], win[g['a']], win[g['b']], True, 'Semifinal')
    f = B['final']
    pick(f['slot'], win[f['a']], win[f['b']], True, 'Championship')

    now = datetime.datetime.now(datetime.timezone.utc)
    out = dict(meta=dict(season=a.season, generated_at=now.isoformat(), sd=SD,
                         hfa_market=round(hfa, 2), ratings_through_week=last_wk,
                         fit_games=len(mrows), current_lines=len(cur),
                         futures_source=fut_src if target else None,
                         futures_note=None if target else fut_src,
                         finals_used=sum(1 for g in games if g['final']),
                         paper=True,
                         note='Market-first. The model\'s own ratings are shown on paper only; '
                              'they do not move any number.'),
               odds=table, chalk=picks)

    # The frozen prediction is the last run before the first CFP kickoff:
    # rewritten by every run until then, never touched after. That is the
    # bracket that gets graded.
    frozen = os.path.join(ROOT, 'data', 'cfp', f'{a.season}_frozen.json')
    kicks = [datetime.datetime.fromisoformat(g['date'].replace('Z', '+00:00')) for g in games if g.get('date')]
    first_kick = min(kicks) if kicks else None
    if first_kick and now < first_kick and not a.futures:
        fz = dict(out)
        fz['meta'] = dict(out['meta'], frozen_at=now.isoformat(), first_kickoff=first_kick.isoformat())
        with open(frozen, 'w') as fh:
            json.dump(fz, fh, indent=2)
        print(f'  pre-tournament prediction saved to {frozen}', file=sys.stderr)

    # Grade the frozen prediction against games already played.
    if os.path.exists(frozen):
        fz = json.load(open(frozen))
        graded = []
        for p in fz.get('chalk', []):
            g = find_game(games, p['team1'], p['team2'])
            if g and g['final']:
                w_ = g['home'] if g['home_score'] > g['away_score'] else g['away']
                pw_ = p['p_team1'] if w_ == p['team1'] else 1 - p['p_team1']
                graded.append(dict(slot=p['slot'], pick=p['pick'], model_pick=p['model_pick'],
                                   winner=w_, p_winner=round(pw_, 3),
                                   log_loss=round(-math.log(max(pw_, 1e-6)), 3)))
        out['frozen_grade'] = dict(
            games=len(graded),
            market_right=sum(1 for x in graded if x['pick'] == x['winner']),
            model_right=sum(1 for x in graded if x['model_pick'] == x['winner']),
            avg_log_loss=round(sum(x['log_loss'] for x in graded) / len(graded), 3) if graded else None,
            detail=graded)

    if not a.futures:
        os.makedirs(os.path.join(ROOT, 'docs'), exist_ok=True)
        with open(os.path.join(ROOT, 'docs', 'cfp.json'), 'w') as fh:
            json.dump(out, fh, indent=2)

    print(f"CFP: ratings from {len(mrows)} spreads through week {last_wk} + {len(cur)} current lines, "
          f"home field {hfa:.2f}, futures: {fut_src if target else 'not used'}")
    for x in table:
        fu = f"{x['futures']:.1%}" if x['futures'] is not None else '  -  '
        print(f"  {x['seed']:>2} {x['team']:<12} QF {x['QF']:.0%}  SF {x['SF']:.0%}  NC {x['NC']:.0%}  "
              f"Champ {x['Champ']:.1%} (futures {fu}, spreads only {x['champ_spreads_only']:.1%})  "
              f"rating {x['rating']:+.1f}  model {x['model_rating']:+.1f}")
    for p in picks:
        print(f"  {p['slot']:<4} {p['team1']} vs {p['team2']}: pick {p['pick']} "
              f"({max(p['p_team1'], 1 - p['p_team1']):.0%}, {p['source']}); model on paper: {p['model_pick']}")


if __name__ == '__main__':
    main()
