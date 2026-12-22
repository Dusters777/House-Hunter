"""Checks which public data sources answer, and what their files look like."""
import io, zipfile, requests, sys
UA = {"User-Agent": "House-Hunter data job (https://github.com/Dusters777/House-Hunter)"}
Z = "https://files.zillowstatic.com/research/public_csvs"; C = "https://www2.census.gov"; ACS = C + "/programs-surveys/acs/summary_file/2024/table-based-SF/data/5YRData/acsdt5y2024-%s.dat"
U = [Z + "/zhvi/Zip_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv", Z + "/zhvi/County_zhvi_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv", Z + "/zhvi/Zip_zhvi_bdrmcnt_3_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv", Z + "/zori/Zip_zori_uc_sfrcondomfr_sm_month.csv", Z + "/zori/Zip_zori_uc_sfr_sm_month.csv", Z + "/zori/County_zori_uc_sfrcondomfr_sm_month.csv", Z + "/zhvf_growth/Zip_zhvf_growth_uc_sfrcondo_tier_0.33_0.67_sm_sa_month.csv",
     "https://econdata.s3-us-west-2.amazonaws.com/Reports/Core/RDC_Inventory_Core_Metrics_Zip.csv", "https://econdata.s3-us-west-2.amazonaws.com/Reports/Core/RDC_Inventory_Core_Metrics_County.csv",
     C + "/programs-surveys/popest/datasets/2020-2025/counties/totals/co-est2025-alldata.csv", C + "/programs-surveys/popest/datasets/2010-2020/counties/totals/co-est2020-alldata.csv", C + "/programs-surveys/popest/datasets/2010-2020/counties/totals/co-est2020.csv",
     *[ACS % t for t in ("b25103", "b25077", "b25064", "b25031", "b19013", "b25141", "b25004", "b01003", "b25035", "b25018")], C + "/programs-surveys/acs/summary_file/2024/table-based-SF/documentation/ACS20245YR_Table_Shells.txt",
     C + "/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_zcta_national.zip", C + "/geo/docs/maps-data/data/gazetteer/2025_Gazetteer/2025_Gaz_counties_national.zip",
     C + "/programs-surveys/cbp/datasets/2024/zbp24detail.zip", C + "/programs-surveys/cbp/datasets/2023/zbp23detail.zip",
     "https://data.bls.gov/cew/data/api/2025/a/industry/10.csv", "https://data.bls.gov/cew/data/api/2026/1/industry/10.csv", "https://www.bls.gov/lau/laucntycur14.txt",
     "https://fred.stlouisfed.org/graph/fredgraph.csv?id=MORTGAGE30US", "https://hazards.fema.gov/nri/Content/StaticDocuments/DataDownload//NRI_Table_Counties/NRI_Table_Counties.zip",
     "https://www.huduser.gov/portal/datasets/fmr/fmr2027/fy2027_safmrs.xlsx", "https://www.huduser.gov/portal/datasets/fmr/fmr2026/fy2026_safmrs.xlsx", "https://redfin-public-data.s3.us-west-2.amazonaws.com/redfin_market_tracker/county_market_tracker.tsv000.gz"]
for u in U:
    try:
        r = requests.get(u, headers=UA, stream=True, timeout=60); n = r.headers.get("content-length"); print(f"\n== {r.status_code} {int(n or 0)/1e6:.1f}MB {u}")
        if r.status_code != 200: print("   ", next(r.iter_content(200), b"")[:200]); continue
        if u.endswith(".zip") and int(n or 0) < 90e6:
            z = zipfile.ZipFile(io.BytesIO(r.content)); print("   ", z.namelist()[:6]); f = z.open(max(z.infolist(), key=lambda i: i.file_size)); head = f.read(6000)
        elif u.endswith((".xlsx", ".gz")): r.close(); continue
        else: head = next(r.iter_content(9000)); r.close()
        for l in head.decode("latin-1").split("\n")[:3]: print("   ", l[:700] + (" ... " + l[-160:] if len(l) > 860 else ""))
    except Exception as e: print("== FAILED", u, repr(e)[:200])
