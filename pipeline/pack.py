"""Development helper: saves the trimmed source tables so the model can be worked on without downloading everything again."""
import sources as S, pandas as pd, json, os, sys
os.makedirs("packed", exist_ok=True); meta = {}
def put(name, d, f32=True):
    if d is None: return
    meta[name] = {k: v for k, v in d.attrs.items()}; d = d.copy(); d.attrs = {}
    for c in d.columns:
        if d[c].dtype == "float64": d[c] = d[c].astype("float32")
        elif d[c].dtype == object: d[c] = d[c].astype(str)
    d.columns = [str(c) for c in d.columns]; d.to_parquet(f"packed/{name}.parquet", compression="zstd"); print(name, os.path.getsize(f"packed/{name}.parquet") // 1000, "KB")
for n in sys.argv[1:] or ("zhvi_zip", "zhvi_county", "zhvi_beds", "zori_zip", "market", "zillow_forecast", "population", "population_old", "acs", "zcta", "business", "places", "schools", "colleges", "jobs", "hazard", "mortgage"): put(n, getattr(S, n)())
json.dump({"attrs": meta, "status": S.status, "acs": S.ACSY}, open("packed/meta.json", "w"), indent=1, default=str)
