# House Hunter

Finds US areas and for-sale homes that look underpriced, using free public data.

**Open the site: https://dusters777.github.io/House-Hunter/**

- **Areas.** Ranks about 22,000 ZIP codes on price, rent, people and jobs, price outlook, risk, room to bargain and what's nearby. It starts with the states that have no state income tax.
- **Deals.** Add homes for sale from a Redfin download, a RentCast search or by hand. Each one gets a price estimate, a rent estimate and a full worksheet: taxes, insurance, upkeep, loan and monthly profit. It also handles land and commercial buildings.
- **Saved.** Keep areas and homes with notes. Everything stays in your browser.

It's a tool for narrowing down where to look, not financial advice. Get an inspection, a title search and an insurance quote before you buy.

## How it updates

GitHub runs `.github/workflows/update.yml` every Thursday. It downloads the latest figures, rebuilds `docs/data`, and publishes only if something changed. If a source is down, the last good copy in `pipeline/keep` is used.

## Data sources

Zillow Research (home values, rents, market speed and forecast), US Census Bureau (population, American Community Survey, business counts, ZIP code locations), Bureau of Labor Statistics (jobs, pay, golf courses, hospitals, big stores), FEMA National Risk Index, National Center for Education Statistics (schools and colleges), and Freddie Mac's loan rate through the St. Louis Fed. New-buyer property tax gaps come from the 50-State Property Tax Comparison Study. "Close by" lookups use OpenStreetMap, © OpenStreetMap contributors.

Zillow's data is free to use with credit to Zillow. Check each source's terms before selling anything built on it.

## For developers

```
npm install
npm test          # deal math and file importers
npm run build     # src/ to docs/
pip install requests pandas numpy scipy pyarrow openpyxl
cd pipeline && python build.py
```

`pipeline/forecast.py` holds the price outlook rule and its year-by-year test. `pipeline/build.py` puts the data together. `src/deal.js` is the deal math.
