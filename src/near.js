// "What's close by", asked for one place at a time when someone presses the button.
import { esc } from "./app.js"; import { miles } from "./deal.js";
const KINDS = [["School", (t) => t.amenity === "school"], ["College", (t) => /college|university/.test(t.amenity)], ["Park", (t) => t.leisure === "park"], ["Golf course", (t) => t.leisure === "golf_course"], ["Mall", (t) => t.shop === "mall"], ["Supermarket", (t) => t.shop === "supermarket"], ["Hospital", (t) => t.amenity === "hospital"]];
export async function closeBy(p, box, middle) {
  box.innerHTML = "<p>Looking on OpenStreetMap</p>"; const at = (r) => `(around:${r},${p[0]},${p[1]})`, q = `[out:json][timeout:25];(nwr${at(8000)}[amenity=school][name];nwr${at(24000)}[amenity~"^(college|university)$"][name];nwr${at(12000)}[amenity=hospital][name];nwr${at(16000)}[leisure=golf_course][name];nwr${at(5000)}[leisure=park][name];nwr${at(20000)}[shop=mall][name];nwr${at(8000)}[shop=supermarket][name];);out tags center 1500;`;
  for (const host of ["https://overpass-api.de/api/interpreter", "https://overpass.private.coffee/api/interpreter"]) try {
    const x = await fetch(host, { method: "POST", body: new URLSearchParams({ data: q }), signal: AbortSignal.timeout(30000) }); if (!x.ok) continue; const j = await x.json(); if (j.remark && !j.elements?.length) continue;
    const L = j.elements.map((e) => ({ t: e.tags || {}, d: miles(p, [e.lat ?? e.center?.lat, e.lon ?? e.center?.lon]) })).filter((e) => isFinite(e.d)).sort((a, b) => a.d - b.d), h = `<dl class="kv">${KINDS.map(([n, f]) => { const all = L.filter((e) => f(e.t)), e = all[0]; return `<div><dt>${n}</dt><dd style="white-space:normal">${e ? `${esc(e.t.name)}, ${e.d.toFixed(1)} miles` : "None found close by"}</dd></div>`; }).join("")}</dl><small>The nearest of each, in a straight line${middle ? " from the middle of the ZIP code" : ""}. From OpenStreetMap contributors.</small>`; if (box.isConnected) box.innerHTML = h; return h;
  } catch {}
  if (box.isConnected) box.innerHTML = `<p>The map service is busy. <button class="link" data-act="${middle === "area" ? "nearzip" : "near"}">Try again</button></p>`; return null;
}
