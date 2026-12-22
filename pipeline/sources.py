"""Downloads the free public data. Each source can fail without stopping the rest; the site then says that part is missing or older."""
import io, os, re, zipfile, hashlib, time
from pathlib import Path
import requests, numpy as np, pandas as pd
CACHE = Path(os.environ.get("CACHE", "cache")); CACHE.mkdir(exist_ok=True)
UA = {"User-Agent": "House-Hunter data job (https://github.com/Dusters777/House-Hunter)"}
Z = "https://files.zillowstatic.com/research/public_csvs"; C = "https://www2.census.gov"; TIER = "uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv"
status = {}
def fetch(url, days=20):
    f = CACHE / (hashlib.md5(url.encode()).hexdigest() + Path(url.split("?")[0]).suffix)
    if f.exists() and time.time() - f.stat().st_mtime < days * 86400: return f.read_bytes()
    for i in range(3):
        try:
            r = requests.get(url, headers=UA, timeout=300)
            if r.status_code == 200 and len(r.content) > 200: f.write_bytes(r.content); return r.content
            if r.status_code in (403, 404): break
        except requests.RequestException: pass
        time.sleep(4 * (i + 1))
    raise IOError(f"{url} didn't answer ({getattr(r, 'status_code', 'no reply') if 'r' in dir() else 'no reply'})")
def source(name):
    def deco(fn):
        def run(*a, **k):
            try: d = fn(*a, **k); status[name] = {"ok": True, "rows": int(len(d))}; print(f"  {name}: {len(d):,} rows"); return d
            except Exception as e: status[name] = {"ok": False, "why": str(e)[:160]}; print(f"  {name}: MISSING, {e!r}"[:300]); return None
        return run
    return deco
def first(urls, **k):
    err = None
    for u in urls:
        try: return u, fetch(u, **k)
        except Exception as e: err = e
    raise err
def unzip(b, want=r"\.(csv|txt)$"):
    z = zipfile.ZipFile(io.BytesIO(b)); return z.read(max((i for i in z.infolist() if re.search(want, i.filename, re.I)), key=lambda i: i.file_size))
csv = lambda b, **k: pd.read_csv(io.BytesIO(b), low_memory=False, **k)
def first_wide(urls):
    err = None
    for u in urls:
        try: return wide(u)
        except Exception as e: err = e
    raise err
def wide(url):                                  # a Zillow file: one row per place, one column per month
    d = csv(fetch(url), dtype={"RegionName": str}); months = [c for c in d.columns if re.fullmatch(r"\d{4}-\d\d-\d\d", c)]; return d, months

@source("Zillow home values by ZIP")
def zhvi_zip(): d, m = wide(f"{Z}/zhvi/Zip_zhvi_{TIER}"); d["RegionName"] = d.RegionName.str.zfill(5); d.attrs["months"] = m; return d
@source("Zillow home values by county")
def zhvi_county(): d, m = wide(f"{Z}/zhvi/County_zhvi_{TIER}"); d["fips"] = d.StateCodeFIPS.astype(int).astype(str).str.zfill(2) + d.MunicipalCodeFIPS.astype(int).astype(str).str.zfill(3); d.attrs["months"] = m; return d
@source("Zillow home values by bedrooms")
def zhvi_beds():
    out = {}
    for b in (1, 2, 3, 4, 5): d, m = wide(f"{Z}/zhvi/Zip_zhvi_bdrmcnt_{b}_{TIER}"); out[b] = pd.Series(d[m[-1]].values, index=d.RegionName.str.zfill(5))
    return pd.DataFrame(out)
@source("Zillow rents by ZIP")
def zori_zip(): d, m = first_wide([f"{Z}/zori/Zip_zori_uc_{k}_sm_month.csv" for k in ("sfrcondomfr", "sfrcondo_mfr")]); d["RegionName"] = d.RegionName.str.zfill(5); d.attrs["months"] = m; return d
@source("Zillow market speed by metro")
def market():
    """How fast homes sell and how often sellers cut prices, by metro area (Zillow doesn't publish these by ZIP)."""
    want = {"cuts": "perc_listings_price_cut/Metro_perc_listings_price_cut_uc_sfrcondo_sm_month.csv", "days": "mean_doz_pending/Metro_mean_doz_pending_uc_sfrcondo_sm_month.csv", "stock": "invt_fs/Metro_invt_fs_uc_sfrcondo_sm_month.csv", "heat": "market_temp_index/Metro_market_temp_index_uc_sfrcondo_month.csv"}; out = {}
    for k, u in want.items():
        try: d, m = first_wide([f"{Z}/{u}", f"{Z}/{u.replace('_sm_month', '_month')}"])
        except Exception as e: print("   ", k, "missing", str(e)[:90]); continue
        d = d.set_index("RegionName"); out[k] = d[m[-1]].fillna(d[m[-2]]); out[k + "_ly"] = d[m[-13]] if len(m) > 13 else np.nan; out[k + "_n"] = m[-1]
    if "days" not in out and "heat" not in out: raise IOError("no market files")
    return pd.DataFrame(out)
@source("Zillow's own forecast by ZIP")
def zillow_forecast(): d = csv(fetch(f"{Z}/zhvf_growth/Zip_zhvf_growth_{TIER}"), dtype={"RegionName": str}); d["RegionName"] = d.RegionName.str.zfill(5); c = [c for c in d.columns if re.fullmatch(r"\d{4}-\d\d-\d\d", c)][-1]; o = d.set_index("RegionName")[[c]].rename(columns={c: "zf"}); o.attrs["to"] = c; return o
@source("Census county population and moves")
def population():
    y, b = first([f"{C}/programs-surveys/popest/datasets/2020-{v}/counties/totals/co-est{v}-alldata.csv" for v in range(pd.Timestamp.now().year, 2023, -1)]); d = csv(b, encoding="latin-1"); d = d[d.SUMLEV == 50].copy(); d["fips"] = d.STATE.astype(int).astype(str).str.zfill(2) + d.COUNTY.astype(int).astype(str).str.zfill(3); d = d.set_index("fips"); d.attrs["year"] = int(re.search(r"co-est(\d{4})", y)[1]); return d
@source("Census county population, 2010 to 2020")
def population_old(): d = csv(fetch(f"{C}/programs-surveys/popest/datasets/2010-2020/counties/totals/co-est2020-alldata.csv", days=300), encoding="latin-1"); d = d[d.SUMLEV == 50].copy(); d["fips"] = d.STATE.astype(int).astype(str).str.zfill(2) + d.COUNTY.astype(int).astype(str).str.zfill(3); return d.set_index("fips")
ACSY = {}
@source("Census neighborhood survey (ACS)")
def acs():
    """Median rent, value, income, property tax, home insurance, rooms and age by ZIP area and county."""
    now = pd.Timestamp.now().year; out = None
    for t in ("b25103", "b25077", "b25064", "b25031", "b19013", "b25141", "b01003", "b25035", "b25018", "b25003", "b25004"):
        u, b = first([f"{C}/programs-surveys/acs/summary_file/{y}/table-based-SF/data/5YRData/acsdt5y{y}-{t}.dat" for y in range(now, now - 4, -1)], days=90); ACSY[t] = int(re.search(r"5y(\d{4})", u)[1])
        d = csv(b, sep="|"); d = d[d.GEO_ID.str.startswith(("860", "050", "040", "010"))]; d = d.set_index("GEO_ID"); d = d[[c for c in d.columns if "_E" in c]].apply(pd.to_numeric, errors="coerce"); d = d.where(d > -1e6); out = d if out is None else out.join(d, how="outer")
    return out
@source("Census ZIP locations")
def zcta(): u, b = first([f"{C}/geo/docs/maps-data/data/gazetteer/{y}_Gazetteer/{y}_Gaz_zcta_national.zip" for y in range(pd.Timestamp.now().year, 2022, -1)], days=200); t = unzip(b); d = csv(t, sep="|" if b"|" in t[:300] else "\t", dtype={"GEOID": str}); d.columns = [c.strip() for c in d.columns]; return d.set_index("GEOID")
@source("Census business counts by ZIP")
def business():
    u, b = first([f"{C}/programs-surveys/cbp/datasets/{y}/zbp{y % 100}detail.zip" for y in range(pd.Timestamp.now().year, 2020, -1)], days=200); d = csv(unzip(b), dtype={"zip": str, "naics": str}, encoding="latin-1"); d.columns = [c.lower() for c in d.columns]; d["zip"] = d.zip.str.zfill(5); d["naics"] = d.naics.str.strip().str.strip("/-"); return d[d.naics.str.len() == 6]
LAND = {"K2561": "golf", "K2361": "mall", "K1231": "hospital", **{f"K218{i}": "park" for i in range(10)}}; ST = [f"{i:02d}" for i in range(1, 57) if i not in (3, 7, 14, 43, 52)]
@source("Places nearby (Census landmarks)")
def places():
    """Golf courses, shopping centers, hospitals and parks from the Census Bureau's landmark maps, one point each."""
    import shapefile, itertools; rows = []; year = None
    for y in range(pd.Timestamp.now().year, 2022, -1):
        try: fetch(f"{C}/geo/tiger/TIGER{y}/AREALM/tl_{y}_12_arealm.zip", days=300); year = y; break
        except IOError: pass
    for s, k in itertools.product(ST, ("AREALM", "POINTLM")):
        z = zipfile.ZipFile(io.BytesIO(fetch(f"{C}/geo/tiger/TIGER{year}/{k}/tl_{year}_{s}_{k.lower()}.zip", days=300))); part = {e: io.BytesIO(z.read(next(n for n in z.namelist() if n.endswith("." + e)))) for e in ("dbf", "shp")}
        r = shapefile.Reader(dbf=part["dbf"], encoding="latin-1") if k == "AREALM" else shapefile.Reader(**part, encoding="latin-1"); f = [x[0] for x in r.fields if x[0] != "DeletionFlag"]
        for i, rec in enumerate(r.iterRecords()):
            d = dict(zip(f, rec)); t = LAND.get(d["MTFCC"])
            if not t or (t == "park" and not (d.get("FULLNAME") or "").strip()): continue
            la, lo = (float(d["INTPTLAT"]), float(d["INTPTLON"])) if k == "AREALM" else r.shape(i).points[0][::-1]; rows.append((la, lo, t, (d.get("FULLNAME") or "").strip()))
    d = pd.DataFrame(rows, columns=["lat", "lon", "kind", "name"]); d["g"] = d.lat.round(2).astype(str) + d.lon.round(2).astype(str) + d.kind + d.name.str.lower(); d = d.drop_duplicates("g"); print("   ", year, d.kind.value_counts().to_dict()); return d[["lat", "lon", "kind"]].reset_index(drop=True)
def edge(kind):                                                            # school locations from the National Center for Education Statistics
    u, b = first([f"https://nces.ed.gov/programs/edge/data/EDGE_GEOCODE_{kind}_{y % 100}{(y + 1) % 100}.zip" for y in range(pd.Timestamp.now().year, 2021, -1)], days=300); z = zipfile.ZipFile(io.BytesIO(b)); names = [i for i in z.namelist() if re.search(r"\.(xlsx|csv|txt)$", i, re.I)]; print("    ", u[-40:], z.namelist()[:12])
    for n in sorted(names, key=lambda i: -z.getinfo(i).file_size):
        d = pd.read_excel(io.BytesIO(z.read(n))) if n.lower().endswith("xlsx") else pd.read_csv(io.BytesIO(z.read(n)), sep="|" if b"|" in z.read(n)[:400] else ("\t" if b"\t" in z.read(n)[:400] else ","), encoding="latin-1", low_memory=False); la, lo = ([c for c in d.columns if str(c).upper().startswith(k)] for k in ("LAT", "LON"))
        if la and lo: return d[[la[0], lo[0]]].set_axis(["LAT", "LON"], axis=1).apply(pd.to_numeric, errors="coerce").dropna()
        print("      no location in", n, list(d.columns)[:20])
    raise IOError("no file with locations")
@source("Public schools")
def schools(): return edge("PUBLICSCH")
@source("Colleges")
def colleges(): u, b = first([f"https://nces.ed.gov/ipeds/datacenter/data/HD{y}.zip" for y in range(pd.Timestamp.now().year, 2020, -1)], days=300); d = csv(unzip(b), encoding="latin-1"); d.columns = [c.strip("\ufeffï»¿").upper() for c in d.columns]; d = d[d.ICLEVEL.isin([1, 2]) & (d.CYACTIVE == 1)]; return d[["LATITUDE", "LONGITUD"]].set_axis(["LAT", "LON"], axis=1).apply(pd.to_numeric, errors="coerce").dropna()
@source("Jobs and pay by county (BLS)")
def jobs():
    y = pd.Timestamp.now().year
    for yy, q in [(y, 2), (y, 1), (y - 1, 4), (y - 1, 3), (y - 1, 2), (y - 1, 1)]:
        try: d = csv(fetch(f"https://data.bls.gov/cew/data/api/{yy}/{q}/industry/10.csv", days=30), dtype={"area_fips": str}); d = d[(d.agglvl_code == 70) & (d.own_code == 0)].set_index("area_fips"); d.attrs["when"] = f"{yy} Q{q}"
        except Exception: continue
        if len(d) > 2000: return d
    raise IOError("no quarter answered")
HAZ = {"HRCN": "hurricanes", "TRND": "tornadoes", "WFIR": "wildfire", "ERQK": "earthquakes", "HAIL": "hail", "IFLD": "inland flooding", "RFLD": "river flooding", "CFLD": "coastal flooding", "SWND": "strong wind", "WNTW": "winter storms", "DRGT": "drought", "HWAV": "heat waves", "CWAV": "cold waves", "ISTM": "ice storms", "LNDS": "landslides", "LTNG": "lightning"}
@source("Natural hazard risk (FEMA)")
def hazard():
    """FEMA's National Risk Index by county, from FEMA's own map service (its download site refuses GitHub's computers)."""
    base = "https://services.arcgis.com/XG15cJAlne2vxtgt/ArcGIS/rest/services/"; names = ["National_Risk_Index_Counties"]
    try: names += [x["name"] for x in requests.get(base + "?f=json", headers=UA, timeout=60).json()["services"] if x["type"] == "FeatureServer" and re.search(r"(NRI|Risk_Index).*Count", x["name"], re.I)]
    except Exception as e: print("    service list:", e)
    print("    FEMA services:", names[:12])
    for n in dict.fromkeys(names):
        try:
            rows, off = [], 0; info = requests.get(f"{base}{n}/FeatureServer/0?f=json", headers=UA, timeout=60).json(); f = {x["name"] for x in info["fields"]}
            if not {"STCOFIPS", "RISK_SCORE", "EAL_SCORE"} <= f: continue
            keep = [c for c in ["STCOFIPS", "RISK_SCORE", "RISK_RATNG", "EAL_SCORE", "EAL_RATNG", "EAL_VALB", "BUILDVALUE", "NRI_VER"] + [h + "_EALR" for h in HAZ] + [h + "_EALS" for h in HAZ] if c in f]
            while True:
                q = requests.get(f"{base}{n}/FeatureServer/0/query", params={"where": "1=1", "outFields": ",".join(keep), "returnGeometry": "false", "f": "json", "resultOffset": off, "resultRecordCount": 1000, "orderByFields": "STCOFIPS"}, headers=UA, timeout=120).json()["features"]
                rows += [x["attributes"] for x in q]; off += len(q)
                if not q or off > 6000: break
            if len(rows) > 3000: d = pd.DataFrame(rows); d["STCOFIPS"] = d.STCOFIPS.astype(str).str.zfill(5); d.attrs["service"] = n; return d.set_index("STCOFIPS")
        except Exception as e: print("   ", n, repr(e)[:120])
    raise IOError("no FEMA service answered")
@source("Mortgage rate (Freddie Mac via FRED)")
def mortgage(): d = csv(fetch("https://fred.stlouisfed.org/graph/fredgraph.csv?id=MORTGAGE30US", days=3)); d.columns = ["date", "rate"]; d["date"] = pd.to_datetime(d.date); d["rate"] = pd.to_numeric(d.rate, errors="coerce"); return d.dropna()
