"""Builds the site's data files from free public sources. Run weekly by GitHub (see .github/workflows/update.yml)."""
import json, os, sys, hashlib
from pathlib import Path
import numpy as np, pandas as pd
from scipy.spatial import cKDTree
import sources as S, forecast as F
OUT = Path(__file__).resolve().parent.parent / "docs" / "data"; PACKED = os.environ.get("PACKED"); META = json.load(open(f"{PACKED}/meta.json")) if PACKED else None
KEEP = Path(__file__).resolve().parent / "keep"; KEPT = {"market", "jobs", "hazard", "schools", "colleges", "places", "business", "population", "population_old", "mortgage"}
def load(name):
    """Fetches a table. If a source is down, uses the copy saved the last time it worked, so one outage can't blank out part of the site."""
    if PACKED:
        f = Path(PACKED) / f"{name}.parquet"
        if not f.exists(): S.status[name] = {"ok": False, "why": "not in the saved copy"}; return None
        d = pd.read_parquet(f); d.attrs.update(META["attrs"].get(name, {})); S.ACSY.update(META["acs"]); d.columns = [int(c) if name == "zhvi_beds" else c for c in d.columns]; return d
    d = getattr(S, name)(); f = KEEP / f"{name}.parquet"
    if name not in KEPT: return d
    KEEP.mkdir(exist_ok=True); note = KEEP / "notes.json"; N = json.load(open(note)) if note.exists() else {}
    if d is None:
        if not f.exists(): return None
        print(f"    using the copy of {name} saved on {N.get(name, {}).get('saved')}"); d = pd.read_parquet(f); d.attrs.update(N.get(name, {}).get("attrs", {})); return d
    at = {k: v for k, v in d.attrs.items() if isinstance(v, (str, int, float))}; c = d.copy(); c.attrs = {}
    for k in c.columns:
        if c[k].dtype == object: c[k] = c[k].astype(str)
    if name == "business": c = c[c.naics.isin(sum(AMEN.values(), []))][["zip", "naics", "est"]]
    if name == "jobs": c = c[["month3_emplvl", "oty_month3_emplvl_pct_chg", "oty_avg_wkly_wage_pct_chg", "avg_wkly_wage"]]
    mark = hashlib.md5(pd.util.hash_pandas_object(c).to_numpy().tobytes()).hexdigest()
    if N.get(name, {}).get("mark") != mark: c.to_parquet(f, compression="zstd"); N[name] = {"mark": mark, "saved": str(pd.Timestamp.now().date()), "attrs": at}; note.write_text(json.dumps(N, indent=1))
    return d
pct = lambda x: (100 * F.R(x)).to_numpy()
def ols(X, y, w=None):                                                     # least squares; returns the fitted values for every row and how well it does on rows it hasn't seen
    ok = np.isfinite(y) & np.isfinite(X).all(1); A = np.c_[np.ones(len(X)), X]; w = np.ones(len(y)) if w is None else w; fit = lambda m: np.linalg.lstsq(A[m] * w[m, None], y[m] * w[m], rcond=None)[0]; fold = np.random.default_rng(1).integers(0, 5, len(y)); held = np.full(len(y), np.nan)
    for k in range(5): b = fit(ok & (fold != k)); m = ok & (fold == k); held[m] = A[m] @ b
    return A @ fit(ok), held, ok
fill = lambda x, *alts: next_fill(np.array(x, float), alts)
def next_fill(x, alts):
    for a in alts: x = np.where(np.isfinite(x), x, a)
    return x
# Connecticut swapped its counties for planning regions in federal data; each old county is matched to the region covering most of it.
CT = {"09001": "09190", "09003": "09110", "09005": "09160", "09007": "09130", "09009": "09170", "09011": "09180", "09013": "09110", "09015": "09150"}
# States where a new buyer's property tax is well above what current owners pay. AZ to SC: 50-State Property Tax Comparison Study, taxes paid in 2025 (newly bought against long-owned homes). TX: renting out a home loses the homestead exemption.
RESET = {"FL": 2.0, "CA": 1.7, "SC": 2.2, "MI": 1.6, "AZ": 1.55, "NM": 1.4, "OK": 1.4, "AR": 1.4, "TX": 1.25}
INS = [(0, 100), (100, 300), (300, 500), (500, 800), (800, 1000), (1000, 1500), (1500, 2000), (2000, 2500), (2500, 3000), (3000, 3500), (3500, 4000), (4000, 6000)]
def insurance(a):                                                          # median yearly premium of owners with a mortgage who report at least $300 (lenders require cover)
    n = np.column_stack([a[f"B25141_E{i:03d}"].fillna(0).to_numpy(float) for i in range(5, 15)]); b = INS[2:]; c = n.cumsum(1); t = c[:, -1]; half = t / 2; k = (c >= half[:, None]).argmax(1); prev = np.where(k > 0, c[np.arange(len(k)), np.maximum(k - 1, 0)], 0); lo, hi = np.array([x[0] for x in b])[k], np.array([x[1] for x in b])[k]; share = (half - prev) / np.maximum(n[np.arange(len(k)), k], 1); return np.where(t >= 40, lo + share * (hi - lo), np.nan)
AMEN = {"grocery": ["445110"], "food": ["722511", "722513"]}                # the Census file leaves out places with only one or two of something, so it's used just for common ones

def main():
    z = load("zhvi_zip"); rent = load("zori_zip"); assert z is not None and rent is not None, "No home values or rents: keeping the last good data"
    M0 = z.attrs.get("months"); z = z.drop_duplicates("RegionName").reset_index(drop=True); M = M0 or [c for c in z.columns if str(c)[:2] == "20"]; RM = rent.attrs.get("months") or [c for c in rent.columns if str(c)[:2] == "20"]
    zipc, st = z.RegionName, z.State.to_numpy(); V = z[M].to_numpy(float); v = V[:, -1]; Q = rent.set_index("RegionName").reindex(zipc)[RM].to_numpy(float).copy(); q99 = np.nanpercentile(Q[:, -1], 99.8); Q[Q > q99 * 1.5] = np.nan
    cz = load("zhvi_county"); key = dict(zip(cz.RegionName + "|" + cz.State, cz.fips)); fips = (z.CountyName.fillna("") + "|" + z.State).map(key).replace(CT)
    g = load("zcta"); lat, lon, land = (zipc.map(g[c]).to_numpy(float) for c in ("INTPTLAT", "INTPTLONG", "ALAND_SQMI")); near = F.neighbors(lat, lon); nmean = lambda x: np.nanmean(np.where(near[1], np.nan, x[near[0]]), 1)
    a = load("acs"); A = lambda level, code: a.loc[a.index.str.startswith(level)].set_axis(a.index[a.index.str.startswith(level)].str[-code:]); az, ac, as_ = A("860Z2", 5), A("0500000US", 5), A("0400000US", 2); us = a.loc["0100000US"]
    zc = lambda c: az[c].reindex(zipc).to_numpy(float); cc = lambda c: next_fill(ac[c].reindex(fips).to_numpy(float), [as_[c].reindex([S_FIPS.get(s, "") for s in st]).to_numpy(float)]); pop = zc("B01003_E001"); inc = fill(zc("B19013_E001"), cc("B19013_E001")); built = fill(zc("B25035_E001"), cc("B25035_E001")); rooms = fill(zc("B25018_E001"), cc("B25018_E001"), 5.5)
    # ---- rent: Zillow's figure where there is one, otherwise worked out from Census rent, home values, income and nearby Zillow rents
    z_rent = Q[:, -1]; c_rent = fill(zc("B25064_E001"), cc("B25064_E001")); lz = np.log(z_rent); cg, cn = pd.factorize(fips); nr = fill(nmean(lz), F.group_mean(lz, cg, len(cn)), F.group_mean(lz, *(lambda f: (f[0], len(f[1])))(pd.factorize(z.State))), np.nanmedian(lz)); X = np.c_[np.log(c_rent), np.log(v), np.log(inc), nr, rooms]; est, held, _ = ols(X, lz); err = np.abs(np.exp(held - lz) - 1); rent_err = round(float(100 * np.nanmedian(err)), 1); odd = np.abs(lz - est) > .4; r = np.where(np.isfinite(z_rent) & ~odd, z_rent, np.exp(est)); r_src = (np.isfinite(z_rent) & ~odd).astype(int); print("  unusual Zillow rents replaced by the estimate:", int((odd & np.isfinite(lz)).sum()))      # resort towns and tiny markets can have rents that don't fit a normal home
    # ---- by bedrooms: values from Zillow, rents from the Census pattern for that area
    vb = load("zhvi_beds"); VB = np.column_stack([vb[b].reindex(zipc).to_numpy(float) for b in (1, 2, 3, 4, 5)]); rel = VB / v[:, None]; nat = np.nanmedian(rel, 0); VB = np.where(np.isfinite(VB), VB, v[:, None] * nat)
    us_r = np.array([us[f"B25031_E{i:03d}"] for i in (3, 4, 5, 6, 7)]) / us["B25031_E001"]; raw = np.column_stack([zc(f"B25031_E{i:03d}") for i in (3, 4, 5, 6, 7)]) / zc("B25031_E001")[:, None]; raw = np.where(np.isfinite(raw), np.clip(raw, .5 * us_r, 1.7 * us_r), us_r); RB = r[:, None] * np.maximum.accumulate(.5 * raw + .5 * us_r, 1)
    # ---- yearly costs
    own_tax = fill(zc("B25103_E001") / zc("B25077_E001"), cc("B25103_E001") / cc("B25077_E001")); own_tax = np.clip(np.where(own_tax > .04, cc("B25103_E001") / cc("B25077_E001"), own_tax), .001, .045); tax = own_tax * np.array([RESET.get(s, 1.0) for s in st])
    ins = fill(pd.Series(insurance(az), az.index).reindex(zipc).to_numpy(), pd.Series(insurance(ac), ac.index).reindex(fips).to_numpy(), pd.Series(insurance(as_), as_.index).reindex([S_FIPS.get(s, "") for s in st]).to_numpy(), 1400)
    v3, r3 = VB[:, 2], RB[:, 2]; vac_ = np.clip(np.nan_to_num(zc("B25004_E002") / (zc("B25004_E002") + zc("B25004_E003") + zc("B25003_E003")), nan=.07), .07, .15); net = r3 * 12 * (1 - vac_) * .92 - v3 * tax - ins - np.maximum(v3 * .01, 1760);      # upkeep: 1% of the price, but never under $1.10 a square foot, since cheap houses need roofs too
    yld = 100 * net / (v3 * 1.03)
    # ---- price against what the area's rents, incomes, homes and neighbors suggest
    dens = np.log(np.maximum(pop, 1) / np.maximum(land, .05)); XF = np.c_[np.log(c_rent), np.log(inc), fill(nmean(np.log(v)), F.group_mean(np.log(v), cg, len(cn))), rooms, np.clip((built - 1980) / 20, -2, 2), dens]; fair, fheld, ok = ols(XF, np.log(v), np.sqrt(np.clip(pop, 200, 30000))); gap = 100 * (v / np.exp(fair) - 1); r2 = 1 - np.nanvar(np.log(v) - fheld) / np.nanvar(np.log(v)[ok])
    # ---- people and jobs (county)
    p1 = load("population"); Y = p1.attrs.get("year") or max(int(c[-4:]) for c in p1.columns if c.startswith("POPESTIMATE")); pe = lambda y: p1[f"POPESTIMATE{y}"]; grow1 = 100 * (pe(Y) / pe(Y - 1) - 1); grow5 = 100 * ((pe(Y) / pe(Y - 5)) ** .2 - 1) if f"POPESTIMATE{Y-5}" in p1 else 100 * ((pe(Y) / pe(2020)) ** (1 / (Y - 2020)) - 1); moves = 1000 * p1[f"DOMESTICMIG{Y}"] / pe(Y - 1)
    j = load("jobs"); jg = j["oty_month3_emplvl_pct_chg"].where(j.month3_emplvl > 0) if j is not None else pd.Series(dtype=float); wg = j["oty_avg_wkly_wage_pct_chg"].where(j.month3_emplvl > 0) if j is not None else pd.Series(dtype=float); C = lambda s_: s_.reindex(fips).to_numpy(float)
    growth = np.nanmean(np.column_stack([pct(C(grow1)), pct(C(grow5)), pct(C(moves)), pct(C(jg)), .5 * pct(C(wg)) + 25]), 1)
    # ---- room to bargain (metro)
    mk = load("market"); bargain = days = cuts = np.full(len(z), np.nan)
    if mk is not None:
        k = {}
        for n in mk.index: t, s_ = n.rsplit(", ", 1) if ", " in n else (n, ""); k[(t.split("-")[0].strip().lower(), s_.split("-")[0])] = n
        mm = z.Metro.map(lambda n: k.get((n.rsplit(", ", 1)[0].split("-")[0].strip().lower(), n.rsplit(", ", 1)[1].split("-")[0])) if isinstance(n, str) and ", " in n else None); W = lambda c: mk[c].reindex(mm).to_numpy(float) if c in mk else np.full(len(z), np.nan); days, cuts, heat = W("days"), 100 * W("cuts"), W("heat"); more = W("stock") / W("stock_ly") - 1; bargain = np.nanmean(np.column_stack([pct(days), pct(cuts), pct(-heat), pct(more)]), 1); print("  metro match", int(mm.notna().sum()), "of", int(z.Metro.notna().sum()))
    # ---- risk: yearly expected damage to buildings (FEMA), and how far prices fell from a peak since 2000
    rvac = zc("B25004_E002") / (zc("B25004_E002") + zc("B25004_E003") + zc("B25003_E003")) * 100; rvac = np.where(zc("B25003_E003") >= 150, rvac, np.nan); empty = 100 * zc("B25004_E008") / (zc("B25003_E001") + zc("B25004_E001"))
    hz = load("hazard"); loss = C(1e4 * hz.EAL_VALB / hz.BUILDVALUE) if hz is not None else np.full(len(z), np.nan); peak = np.fmax.accumulate(np.where(np.isfinite(V), V, -np.inf), 1); drop = 100 * np.nanmin(np.where(np.isfinite(V), V / peak - 1, np.nan), 1); risk = np.nanmean(np.column_stack([pct(-loss), pct(-loss), pct(drop), pct(-empty)]), 1)
    # ---- what's nearby: businesses within 10 miles by ZIP, schools within 5 miles
    ok = np.isfinite(lat); T = cKDTree(F.xyz(g.INTPTLAT.to_numpy(float), g.INTPTLONG.to_numpy(float))); me = F.xyz(np.where(ok, lat, 0), np.where(ok, lon, 0)); b = load("business"); life, near_n = np.full(len(z), np.nan), {}
    if b is not None:
        lists = T.query_ball_point(me, F.chord(10)); est_n = pd.to_numeric(b.est, errors="coerce")
        for n, codes in AMEN.items(): e = est_n[b.naics.isin(codes)].groupby(b.zip[b.naics.isin(codes)]).sum().reindex(g.index).fillna(0).to_numpy(); near_n[n] = np.where(ok, [int(e[i].sum()) for i in lists], 0)
    sc = load("schools")
    if sc is not None: near_n["schools"] = np.where(ok, cKDTree(F.xyz(sc.LAT.to_numpy(float), sc.LON.to_numpy(float))).query_ball_point(me, F.chord(5), return_length=True), 0)
    pl, col = load("places"), load("colleges"); spots = {} if pl is None else {k: pl[pl.kind == k][["lat", "lon"]].to_numpy(float) for k in ("golf", "park", "mall", "hospital")}
    if col is not None: spots["college"] = col[["LAT", "LON"]].to_numpy(float)
    for k, q in spots.items(): near_n[k] = np.where(ok, cKDTree(F.xyz(q[:, 0], q[:, 1])).query_ball_point(me, F.chord(10), return_length=True), 0)
    if near_n: life = np.nanmean(np.column_stack([pct(np.log1p(x)) for x in near_n.values()]), 1)
    # ---- outlook: the tested rule
    rule = F.Rule(V, M, fips, near, Q, RM); out = rule.score(len(M) - 1); back = F.test(rule, st); print("  past tests", back["average"]); zf = load("zillow_forecast")
    up = lambda n: 100 * ((v / V[:, -1 - 12 * n]) ** (1 / n) - 1)
    # ---- ranks from 0 to 100 among places big enough to compare
    big = (pop >= 1000) & np.isfinite(v) & ok & np.isfinite(yld); P = {}
    for n, x in {"under": -gap, "rent": yld, "growth": growth, "outlook": out, "bargain": bargain, "risk": risk, "life": life}.items(): x = np.where(big, x, np.nan); s_ = np.floor(pct(x) - 1e-9); P[n] = np.where(np.isfinite(s_), np.clip(s_, 0, 99), -1).astype(int)
    keep = np.flatnonzero(big); print("  ranked ZIP codes", len(keep), "| rent estimate typical error", rent_err, "% | price model r2", round(float(r2), 3)); order = keep[np.argsort(zipc.to_numpy()[keep])]
    num = lambda x, d=0: [None if not np.isfinite(y) else (int(round(y)) if d == 0 else round(float(y), d)) for y in np.asarray(x, float)[order]]
    def codes(s_): c, u = pd.factorize(pd.Series(s_).iloc[order].fillna("")); return c.tolist(), list(u)
    city, cities = codes(z.City.where(z.City.notna() & (z.City != "None") & (z.City != "nan"), z.CountyName)); co, cos = codes(fips); stc, sts = codes(z.State)
    areas = {"zip": zipc.iloc[order].tolist(), "city": city, "county": co, "state": stc, "lat": num(lat, 3), "lon": num(lon, 3), "pop": num(pop), "income": num(inc), "value": num(v), "up1": num(up(1), 1), "up5": num(up(5), 1), "rent": num(r), "zrent": r_src[order].tolist(), "v3": num(v3), "r3": num(r3), "yield": num(yld, 1), "gap": num(gap), "tax": num(100 * tax, 2), "otax": num(100 * own_tax, 2), "ins": num(ins), "built": num(built), "drop": num(drop), "zf": num(zf.zf.reindex(zipc) if zf is not None else np.full(len(z), np.nan), 1), "days": num(days), "cuts": num(cuts), "rvac": num(rvac), "empty": num(empty), **{"n_" + k: num(x) for k, x in near_n.items()}, **{"p_" + k: x[order].tolist() for k, x in P.items()}}
    write("areas.json", {"n": len(order), "cities": cities, "counties": cos, "states": sts, "cols": areas})
    # ---- one file per state: price and rent history, and figures by bedrooms, for the detail pages and the deal checker (covers small places too)
    qi = [i for i in range(len(M) - 1, -1, -3)][::-1]; ri = [i for i in range(len(RM) - 1, -1, -3)][::-1]; h = lambda x: [None if not np.isfinite(y) else int(round(y / 100)) for y in x]; whole = lambda x: [None if not np.isfinite(y) else int(round(y)) for y in x]; seen = set()
    for s_ in sorted(set(st)):
        rows = {}
        for i in np.flatnonzero((st == s_) & np.isfinite(v) & np.isfinite(r)): rows[zipc[i]] = {"v": h(V[i, qi]), "q": whole(Q[i, ri]) if r_src[i] else None, "vb": whole(VB[i]), "rb": whole(RB[i]), "t": round(float(100 * tax[i]), 3), "o": round(float(100 * own_tax[i]), 3), "i": int(ins[i]), "w": None if not np.isfinite(vac_[i]) else round(100 * float(vac_[i])), "c": z.City[i] if isinstance(z.City[i], str) and z.City[i] not in ("nan", "None") else z.CountyName[i], "f": fips[i] if isinstance(fips[i], str) else None, "ll": [round(float(lat[i]), 3), round(float(lon[i]), 3)] if ok[i] else None}
        write(f"state/{s_}.json", {"months": [M[i][:7] for i in qi], "rmonths": [RM[i][:7] for i in ri], "zips": rows}); seen.add(s_)
    # ---- counties: population history, moves, jobs, hazards
    p0 = load("population_old"); D = {}; 
    for f in p1.index:
        o = {"n": p1.CTYNAME[f], "s": p1.STNAME[f], "p": ([int(p0[f"POPESTIMATE{y}"][f]) for y in range(2010, 2020)] if p0 is not None and f in p0.index else [None] * 10) + [int(pe(y)[f]) for y in range(2020, Y + 1)], "m": [int(p1[f"DOMESTICMIG{y}"][f]) for y in range(2021, Y + 1)], "g": round(float(grow5[f]), 2)}
        if j is not None and f in j.index and j.month3_emplvl[f] > 0: o["j"] = [int(j.month3_emplvl[f]), float(round(jg[f], 1)), float(round(wg[f], 1)), int(j.avg_wkly_wage[f])]
        if hz is not None and f in hz.index and np.isfinite(hz.EAL_SCORE[f]): o["h"] = {"r": hz.EAL_RATNG[f], "l": round(float(1e4 * hz.EAL_VALB[f] / hz.BUILDVALUE[f]), 1), "t": [S.HAZ[k] for k in sorted(S.HAZ, key=lambda k: -np.nan_to_num(hz[k + "_EALS"][f] if k + "_EALS" in hz else 0)) if (hz[k + "_EALR"][f] if k + "_EALR" in hz else "") in ("Very High", "Relatively High")][:4]}
        D[f] = o
    write("counties.json", D)
    mo = load("mortgage"); write("rates.json", {"rate": float(round(mo.rate.iloc[-1], 2)), "date": str(mo.date.iloc[-1])[:10], "year_ago": float(round(mo.rate.iloc[-53], 2))}) if mo is not None else None
    write("about.json", {"values_to": M[-1][:7], "rents_to": RM[-1][:7], "people_to": Y, "jobs_to": (j.attrs.get("when") if j is not None else None), "census": S.ACSY.get("b25103"), "zillow_to": (zf.attrs.get("to") if zf is not None else None), "hazard": (str(hz.NRI_VER.iloc[0]) if hz is not None and "NRI_VER" in hz else None), "ranked": len(order), "rent_error": rent_err, "rent_from_zillow": int(r_src[order].sum()), "price_fit": round(float(r2), 2), "test": back, "missing": [k for k, x in S.status.items() if not x["ok"]], "reset": RESET})
S_FIPS = dict(AL="01", AK="02", AZ="04", AR="05", CA="06", CO="08", CT="09", DE="10", DC="11", FL="12", GA="13", HI="15", ID="16", IL="17", IN="18", IA="19", KS="20", KY="21", LA="22", ME="23", MD="24", MA="25", MI="26", MN="27", MS="28", MO="29", MT="30", NE="31", NV="32", NH="33", NJ="34", NM="35", NY="36", NC="37", ND="38", OH="39", OK="40", OR="41", PA="42", RI="44", SC="45", SD="46", TN="47", TX="48", UT="49", VT="50", VA="51", WA="53", WV="54", WI="55", WY="56")
def write(name, d):
    f = OUT / name; f.parent.mkdir(parents=True, exist_ok=True); t = json.dumps(d, separators=(",", ":"), allow_nan=False)
    if not f.exists() or hashlib.md5(f.read_bytes()).digest() != hashlib.md5(t.encode()).digest(): f.write_text(t); print(f"  wrote {name} {len(t) / 1e6:.2f} MB")
if __name__ == "__main__": main()
