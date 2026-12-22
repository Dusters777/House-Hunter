// The deal checker's math. No page code here, so it can be tested on its own.
export const DEFAULTS = { down: 25, rate: null, years: 30, closing: 3, repairs: 0, vacancy: 7, manage: 8, upkeep: 1, landlordIns: 20, investorAdd: 0.75, minCash: 0 };
export const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
export const ok = (x) => typeof x === "number" && isFinite(x);
const MIN_UPKEEP = 1.1; // dollars a square foot each year, so cheap houses still get a roof
const SIZE = { 1: 750, 2: 1100, 3: 1600, 4: 2300, 5: 3200 }, bedKey = (b) => clamp(Math.round(b || 3), 1, 5);
export const monthlyPayment = (loan, ratePct, years) => { const r = ratePct / 1200, n = years * 12; return loan <= 0 ? 0 : r === 0 ? loan / n : (loan * r) / (1 - (1 + r) ** -n); };
export const miles = (a, b) => { const R = 3959, r = Math.PI / 180, d1 = (b[0] - a[0]) * r, d2 = (b[1] - a[1]) * r, h = Math.sin(d1 / 2) ** 2 + Math.cos(a[0] * r) * Math.cos(b[0] * r) * Math.sin(d2 / 2) ** 2; return 2 * R * Math.asin(Math.sqrt(h)); };
export const kind = (type = "") => { const t = type.toLowerCase(); return /land|lot\b|acre/.test(t) ? "land" : /mobile|manufactured/.test(t) ? "mobile" : /condo|co-op|coop|apartment/.test(t) && !/multi/.test(t) ? "condo" : /town/.test(t) ? "town" : /multi|duplex|triplex|fourplex|\d-\d unit/.test(t) ? "multi" : /commercial|retail|office|industrial/.test(t) ? "commercial" : "house"; };
function median(pairs) { // weighted: pairs of [value, weight]
  pairs.sort((a, b) => a[0] - b[0]); const t = pairs.reduce((s, p) => s + p[1], 0); let c = 0; for (const [v, w] of pairs) { c += w; if (c >= t / 2) return v; } return null;
}
/** What homes like this one go for: similar homes from your list (sold ones count double), blended with the ZIP code's usual value. */
export function fairPrice(h, all, zip) {
  const k = kind(h.type), out = { comps: 0, sold: 0 };
  if (k === "land") {
    if (!h.lot) return { ...out, value: null }; const near = [];
    for (const o of all) { if (o === h || o.id === h.id || kind(o.type) !== "land" || !o.lot || !o.price || o.lot / h.lot > 5 || h.lot / o.lot > 5) continue; const d = h.ll && o.ll ? miles(h.ll, o.ll) : o.zip === h.zip ? 5 : 99; if (d > 30) continue; near.push([(o.price / o.lot) * (h.lot / o.lot) ** -0.3 * h.lot, (o.sold ? 2 : 1) / (1 + d / 6) / (1 + Math.abs(Math.log(o.lot / h.lot)))]); out.comps++; if (o.sold) out.sold++; }
    return { ...out, value: near.length >= 4 ? median(near) : null, trust: near.length >= 15 ? "fair" : "low" };
  }
  const near = [];
  if (h.sqft) for (const o of all) {
    if (o === h || o.id === h.id || !o.sqft || !o.price || kind(o.type) !== k) continue; const s = o.sqft / h.sqft; if (s < 0.65 || s > 1.55 || (h.beds && o.beds && Math.abs(o.beds - h.beds) > 1)) continue;
    const d = h.ll && o.ll ? miles(h.ll, o.ll) : o.zip === h.zip ? 1.5 : 99; if (d > 6) continue; const age = h.year && o.year ? Math.abs(h.year - o.year) : 20, baths = h.baths && o.baths ? Math.abs(h.baths - o.baths) : 0.5;
    near.push([(o.price / o.sqft) * s ** 0.35 * h.sqft, ((o.sold ? 2 : 1) * (o.zip === h.zip ? 1.3 : 1)) / (0.4 + d) / (1 + 2 * Math.abs(Math.log(s))) / (1 + age / 18) / (1 + baths / 2)]); out.comps++; if (o.sold) out.sold++;
  }
  const b = bedKey(h.beds), base = zip?.vb?.[b - 1] ? zip.vb[b - 1] * (h.sqft ? clamp(h.sqft / SIZE[b], 0.4, 2.5) ** 0.6 : 1) * (k === "mobile" ? 0.55 : 1) : null, comp = near.length >= 3 ? median(near) : null;
  if (!comp && !base) return { ...out, value: null }; if (!comp) return { ...out, value: base, trust: "low", base };
  const w = base ? near.length / (near.length + 3) : 1; return { ...out, value: Math.exp(w * Math.log(comp) + (1 - w) * Math.log(base || comp)), trust: near.length >= 12 ? (out.sold >= 5 ? "good" : "fair") : near.length >= 6 ? "fair" : "low", base, comp };
}
export function rentFor(h, zip) { if (h.rentOwn) return h.rentOwn; if (!zip?.rb) return null; const b = bedKey(h.beds), units = kind(h.type) === "multi" ? Math.max(1, h.units || 1) : 1; return Math.round(zip.rb[b - 1] * units * (h.sqft ? clamp(h.sqft / units / SIZE[b], 0.4, 2.2) ** 0.35 : 1) * (kind(h.type) === "mobile" ? 0.75 : 1)); }
/** Money in and out for a home you'd rent out. `x` holds any figures the user typed over. */
export function worksheet(h, zip, set, x = {}) {
  const s = { ...DEFAULTS, ...set }, v = (key, d) => (ok(x[key]) ? x[key] : d), price = v("offer", h.price), rate = v("rate", s.rate), rent = v("rent", rentFor(h, zip)), taxRate = v("taxRate", zip?.t ?? 1.1), ref = zip?.vb?.[bedKey(h.beds) - 1] || price;
  const tax = v("tax", (price * taxRate) / 100), ins = v("ins", Math.round((zip?.i ?? 1500) * clamp(price / ref, 0.35, 4) ** 0.6 * (1 + s.landlordIns / 100) * (kind(h.type) === "condo" ? 0.5 : 1))), hoa = v("hoa", h.hoa || 0) * 12, down = v("down", s.down), repairs = v("repairs", s.repairs), vac = v("vacancy", s.vacancy), man = v("manage", s.manage), upk = v("upkeep", s.upkeep) * (kind(h.type) === "condo" ? 0.5 : 1);
  if (!ok(price) || price <= 0) return null; const gross = (rent || 0) * 12, lost = (gross * vac) / 100, managing = ((gross - lost) * man) / 100, upkeep = Math.max((price * upk) / 100, upk > 0 ? (h.sqft || SIZE[bedKey(h.beds)]) * MIN_UPKEEP * (kind(h.type) === "condo" ? 0.5 : 1) : 0), costs = tax + ins + hoa + managing + upkeep, noi = gross - lost - costs, loan = price * (1 - down / 100), pay = monthlyPayment(loan, rate, s.years) * 12, cash = noi - pay, invested = price * (down / 100) + (price * s.closing) / 100 + repairs;
  const perRent = (1 - vac / 100) * (1 - man / 100); return { price, rent, gross, lost, managing, upkeep, tax, taxRate, ins, hoa, costs, noi, loan, rate, down, pay, cash, month: cash / 12, invested, cap: (100 * noi) / price, coc: (100 * cash) / invested, cover: pay ? noi / pay : null, breakEven: (costs - managing + pay) / 12 / perRent, vac, man, upk, repairs, years: s.years };
}
/** The same deal if things go worse than planned. */
export function stress(h, zip, set, x = {}) {
  const w = worksheet(h, zip, set, x); if (!w?.rent) return []; const r = (o) => worksheet(h, zip, set, { ...x, ...o }).month;
  return [["As planned", w.month], ["Rent comes in 10% lower", r({ rent: w.rent * 0.9 })], ["Empty 5 points more of the year", r({ vacancy: w.vac + 5 })], ["Insurance up 30%", r({ ins: w.ins * 1.3 })], ["Loan rate 1 point higher", r({ rate: w.rate + 1 })], ["All four at once", r({ rent: w.rent * 0.9, vacancy: w.vac + 5, ins: w.ins * 1.3, rate: w.rate + 1 })]];
}
/** The highest price that still brings in the monthly profit you want. */
export function maxOffer(h, zip, set, want, x = {}) { let lo = 1000, hi = h.price * 3; const f = (p) => worksheet(h, zip, set, { ...x, offer: p, rent: ok(x.rent) ? x.rent : rentFor(h, zip) }).month; if (f(lo) < want) return null; for (let i = 0; i < 50; i++) { const m = (lo + hi) / 2; f(m) >= want ? (lo = m) : (hi = m); } return lo; }
/** 0 to 100: price against the estimate 40%, return on cash 35%, how the area scores 25%. */
export function dealScore(gap, coc, area) { const p = [[ok(gap) ? clamp((30 - gap) / 0.6, 0, 100) : null, 40], [ok(coc) ? clamp((coc + 6) / 0.18, 0, 100) : null, 35], [ok(area) ? area : null, 25]].filter((q) => q[0] !== null), t = p.reduce((s, q) => s + q[1], 0); return t ? Math.round(p.reduce((s, q) => s + q[0] * q[1], 0) / t) : null; }
export function flags(h, w, fair, county, st) {
  const f = [], gap = fair?.value ? h.price / fair.value - 1 : null, k = kind(h.type);
  if (ok(gap) && gap < -0.4) f.push(["Check why it's so cheap", "Prices this far below similar homes usually have a reason: an auction, a share of a property, leased land, damage or a typing mistake."]);
  if (fair && fair.trust === "low") f.push(["Rough price estimate", `Only ${fair.comps} similar home${fair.comps === 1 ? "" : "s"} in your list. Add more listings from this area, sold ones if you can.`]);
  if (k === "mobile") f.push(["Manufactured home", "Ask whether the land comes with it. Loans are harder to get and these often lose value."]);
  if (/foreclosure|auction|short sale|bank/i.test(h.sale || "")) f.push([h.sale, "Often sold as is, sometimes cash only. Get a title search and an inspection first."]);
  if (h.year && h.year < 1978 && k !== "land") f.push([`Built in ${h.year}`, "Budget for wiring, plumbing and roof. Homes from before 1978 may have lead paint."]);
  if (h.hoa > 400) f.push([`$${Math.round(h.hoa)} a month in fees`, "Ask for the association's budget and reserves, and whether it allows rentals."]);
  if (k === "condo" && st === "FL") f.push(["Florida condo", "Older Florida condo buildings need structural inspections and reserve funding. Ask about planned special assessments."]);
  if (h.dom > 90) f.push([`On the market ${h.dom} days`, "The seller may take less than the asking price."]);
  const wet = (county?.h?.t || []).filter((t) => /flood|hurricane/.test(t)); if (wet.length) f.push(["Flood and storm risk", `This county has high expected losses from ${wet.join(" and ")}. Look up the flood zone and get an insurance quote before you offer.`]);
  if (k === "land") f.push(["Land checks", "Confirm road access, zoning, water, sewer or septic, wetlands, and who owns the mineral rights."]);
  if (w?.cover && w.cover < 1.2 && w.month > 0) f.push(["Thin cushion", `Income covers the loan ${w.cover.toFixed(2)} times. Many lenders for rental homes want 1.2 or more.`]); return f;
}
/** Shops, offices and other buildings, from the figures a seller or broker gives you. */
export function commercial(c) { const gross = c.income || 0, lost = (gross * (c.vacancy ?? 8)) / 100, noi = gross - lost - (c.expenses || 0), loan = c.price * (1 - (c.down ?? 30) / 100), pay = monthlyPayment(loan, c.rate, c.years ?? 25) * 12, invested = c.price - loan + c.price * 0.03; return { gross, lost, noi, loan, pay, cap: (100 * noi) / c.price, cash: noi - pay, coc: (100 * (noi - pay)) / invested, cover: pay ? noi / pay : null, psf: c.sqft ? c.price / c.sqft : null, worth: c.marketCap ? noi / (c.marketCap / 100) : null, invested }; }
