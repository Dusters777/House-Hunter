"""Which ZIP codes tend to rise faster than the rest over the next 3 years?

The rule: homes are already rising (here, nearby and across the county) + still cheaper than nearby areas + good rent for the price.
It beat the machine-learning models we tried, and it's simple enough to explain. To test it fairly, each past year is ranked
using only figures known at that date, then compared with what home values did over the following 3 years."""
import numpy as np, pandas as pd, warnings
from scipy.spatial import cKDTree
warnings.filterwarnings("ignore", category=RuntimeWarning)
H, R_EARTH = 36, 3959.0                                                    # months ahead; miles
xyz = lambda lat, lon: np.c_[np.cos(np.radians(lat)) * np.cos(np.radians(lon)), np.cos(np.radians(lat)) * np.sin(np.radians(lon)), np.sin(np.radians(lat))]
chord = lambda miles: 2 * np.sin(miles / R_EARTH / 2)
def neighbors(lat, lon, k=25, miles=30):
    """The 25 nearest ZIP codes within 30 miles. Returns their positions, and a mask of the ones to ignore."""
    ok = np.isfinite(lat) & np.isfinite(lon); idx = np.flatnonzero(ok); d, i = cKDTree(xyz(lat[ok], lon[ok])).query(xyz(np.where(ok, lat, 0), np.where(ok, lon, 0)), k=k + 1); i = idx[i]; return i, (d > chord(miles)) | ~ok[:, None] | (i == np.arange(len(lat))[:, None])
def group_mean(x, g, n): ok = np.isfinite(x) & (g >= 0); c = np.bincount(g[ok], minlength=n); m = np.where(c > 0, np.bincount(g[ok], x[ok], n) / np.maximum(c, 1), np.nan); return np.where(g >= 0, m[np.maximum(g, 0)], np.nan)
R = lambda v: pd.Series(np.asarray(v, float)).rank(pct=True)
class Rule:
    def __init__(s, values, months, county, near, rents, rent_months):
        s.L, s.months, (s.cg, s.cn), (s.ni, s.nb) = np.log(values), pd.to_datetime(months), pd.factorize(county), near; s.Q, s.rm = np.log(rents), pd.to_datetime(rent_months)
    def near(s, x): return np.nanmean(np.where(s.nb, np.nan, x[s.ni]), 1)
    def score(s, j):
        p = s.L[:, j]; up = p - s.L[:, j - 12]; own = R(up); trend = (own + R(s.near(up)).fillna(own) + R(group_mean(up, s.cg, len(s.cn))).fillna(own)) / 3
        r = np.flatnonzero(s.rm == s.months[j]); rent = R(s.Q[:, r[0]] - p) if len(r) else pd.Series(np.full(len(p), np.nan))
        return np.where(np.isfinite(own), trend - .35 * R(p - s.near(p)).fillna(.5) + .35 * rent.fillna(.5), np.nan)
    def outcome(s, j): y = (s.L[:, j + H] - s.L[:, j]) / (H / 12); return 100 * (np.exp(y) - np.exp(np.nanmedian(y)))      # % a year above or below the typical ZIP
def test(rule, state, first=2010):
    last = len(rule.months) - 1; years, pool = [], []
    for j in range(last % 12, last - H + 1, 12):
        if j < 24 or rule.months[j].year < first: continue
        p, y = rule.score(j), rule.outcome(j); ok = np.isfinite(p) & np.isfinite(y); p, y, st = p[ok], y[ok], state[ok]; q = R(p).to_numpy(); top, bot = y[q > .8], y[q <= .2]
        inside = [(pd.Series(p[st == s]).corr(pd.Series(y[st == s]), method="spearman"), (st == s).sum()) for s in np.unique(st) if (st == s).sum() >= 60]
        years.append({"from": str(rule.months[j].date())[:7], "to": str(rule.months[j + H].date())[:7], "rank": round(float(pd.Series(p).corr(pd.Series(y), method="spearman")), 3), "in_state": round(float(np.average([a for a, _ in inside], weights=[b for _, b in inside])), 3), "top": round(float(top.mean()), 2), "bottom": round(float(bot.mean()), 2), "beat": round(float(100 * (top > 0).mean()), 1), "zips": int(ok.sum())}); pool.append(pd.DataFrame({"d": np.minimum((q * 10).astype(int), 9), "y": y}))
    pool = pd.concat(pool); bands = [[round(float(np.percentile(g.y, x)), 1) for x in (10, 50, 90)] + [round(float(100 * (g.y > 0).mean()))] for _, g in pool.groupby("d")]
    avg = {k: round(float(np.mean([r[k] for r in years])), 3) for k in ("rank", "in_state", "top", "bottom", "beat")}
    return {"years": years, "average": avg, "bands": bands}
