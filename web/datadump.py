"""
Raw data pull for the totals rebuild (Dec 2026). Run from Actions (needs
CFBD_API_KEY); writes one gzipped JSON per season to out/ for the workflow to
upload as an artifact. Nothing is committed: this is raw source data.

Per season: regular-season games, betting lines (open and close, every
provider), advanced team stats per game (garbage time excluded), weather,
team talent, returning production. About 6 CFBD calls per season.
"""
import os, sys, json, gzip
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cfb_engine as E

SEASONS = [2021, 2022, 2023, 2024, 2025, 2026]
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'out')


def safe(path, **q):
    try:
        return E.cfbd(path, **q)
    except Exception as e:
        print(f'  {path} {q}: {e}', file=sys.stderr)
        return None


def main():
    os.makedirs(OUT, exist_ok=True)
    for s in SEASONS:
        d = dict(season=s,
                 games=safe('games', year=s, seasonType='regular'),
                 lines=safe('lines', year=s, seasonType='regular'),
                 adv=safe('stats/game/advanced', year=s, excludeGarbageTime='true'),
                 weather=safe('games/weather', year=s, seasonType='regular'),
                 talent=safe('talent', year=s),
                 returning=safe('player/returning', year=s))
        with gzip.open(os.path.join(OUT, f'raw_{s}.json.gz'), 'wt') as f:
            json.dump(d, f)
        print(s, {k: (len(v) if isinstance(v, list) else v) for k, v in d.items() if k != 'season'})
    print('cfbd calls', E.CALLS[0])


if __name__ == '__main__':
    main()
