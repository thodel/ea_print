// Freie Suche über alle Abschiede (s/volltext.html, docs/PLAN_suche.md Schritt 5).
// Index s/volltext/ (ea_print/site_fulltext.py); dieselbe Rechnung wie site_fulltext.Reader:
// BM25 über norm-Wörter, Kosinus mit embeddinggemma-300m (256 Dim., int8), RRF k = 60 über je 1 000 Einheiten,
// Treffer je Abschied (beste Stelle zählt). Das Modell lädt beim Öffnen parallel; bis es da ist, zählt die Lexik.
// «Mehr davon» (?wie=<Einheit>, Schritt 6): nächste Nachbarn mit den qwen-4b-Vektoren aus #1 (384 Dim., int8,
// qw-<Band>.bin), ohne Stellen desselben Abschieds, mit denselben Filtern; geladen erst bei Bedarf.
import { AutoModel, AutoTokenizer, env } from "https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2";

const $ = (s, r = document) => r.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
// same normalisation as ea_print.superindex.norm
const norm = s => String(s || "").replace(/ſ/g, "s").replace(/ß/g, "ss").normalize("NFKD").toLowerCase()
  .replace(/[̀-ͯ]/g, "").replace(/v/g, "u").replace(/j/g, "i").replace(/y/g, "i").replace(/w/g, "u")
  .replace(/(ae|oe|ue)/g, m => m[0]).replace(/th/g, "t").replace(/ck/g, "k").replace(/[^a-z ]/g, " ").replace(/\s+/g, " ").trim();

// fetch with up to three retries (a dropped connection must not break the search)
const get = async (u, n = 3) => { try { return await fetch(u); } catch (e) { if (!n) throw e; await new Promise(r => setTimeout(r, 400)); return get(u, n - 1); } };
const BASE = "volltext/", TOP = 1000, RRF_K = 60, PAGE = 20;
const params = new URLSearchParams(location.search);
// q4 with a plain Gather: model_q4 uses GatherBlockQuantized, which onnxruntime-web (wasm) lacks
const DTYPE = params.get("dtype") || "q4", FILE = params.get("datei") || (DTYPE === "q4" ? "model_no_gather" : "model");
const SORTS = ["", "alt", "neu"];
const S = {wie: params.get("wie") || "", q: params.get("q") || "", mode: params.get("modus") || "kombi", sort: SORTS.includes(params.get("sort")) ? params.get("sort") : "", band: params.get("band") || "", stand: params.get("stand") || "", sprache: params.get("sprache") || "",
           y0: +(params.get("von") || 0), y1: +(params.get("bis") || 0), shown: PAGE};
const status = (t, cls = "") => { $("#vstatus").innerHTML = t; $("#vstatus").className = "meta " + cls; };

// ---- index
const meta = await (await get(BASE + "meta.json")).json();
const N = meta.n, STOP = new Set(meta.stop);
const units = new Uint8Array(await (await get(BASE + "units.bin")).arrayBuffer());
const DL = new Uint16Array(units.buffer, 0, N), YEAR = new Int16Array(units.buffer, 2 * N, N);
// Stände mit Gesandten je Einheit (Bit i = meta.staende[i]); 0 = keine Gesandtenliste
const STAND = new Uint32Array(await (await get(BASE + "staende.bin")).arrayBuffer());
if (!meta.staende.includes(S.stand)) S.stand = "";
// Latein, Französisch, Italienisch in der Einheit (Bit i = meta.sprachen[i])
const LANG = new Uint8Array(await (await get(BASE + "sprachen.bin")).arrayBuffer());
if (!meta.sprachen.some(([k]) => k === S.sprache)) S.sprache = "";
const SC = new Float32Array(N), Q8 = new Int8Array(N * meta.dims);
const vecsReady = Promise.all(meta.vols.map(async ([v, a, n]) => {
  const b = await (await get(`${BASE}vec-${v}.bin`)).arrayBuffer();
  SC.set(new Float32Array(b, 0, n), a);
  Q8.set(new Int8Array(b, 4 * n, n * meta.dims), a * meta.dims);
}));
const ix = {}, txt = {};
const bucket = xy => ix[xy] || (ix[xy] = Promise.all([
  get(`${BASE}ix/${xy}.json`).then(r => r.ok ? r.json() : {}),
  get(`${BASE}ix/${xy}.bin`).then(r => r.ok ? r.arrayBuffer() : new ArrayBuffer(0)).then(b => new Uint8Array(b))]));
const texts = v => txt[v] || (txt[v] = get(`${BASE}txt-${v}.json`).then(r => r.json()));
const volOf = k => meta.vols.find(([, a, n]) => k >= a && k < a + n);
// unit id from its row in txt-<Band>.json: points «Abschied#p-…», articles and Abschiede as their doc id
const unitId = ([d, anchor]) => anchor.startsWith("p-") ? d + "#" + anchor : anchor.startsWith("akt") ? null : d;
let QS = null, QQ = null, qwReady = null;
const qwLoad = () => qwReady || (qwReady = (async () => {
  const D = meta.qw_dims, sc = new Float32Array(N), q8 = new Int8Array(N * D);
  await Promise.all(meta.vols.map(async ([v, a, n]) => {
    const b = await (await get(`${BASE}qw-${v}.bin`)).arrayBuffer();
    sc.set(new Float32Array(b, 0, n), a);
    q8.set(new Int8Array(b, 4 * n, n * D), a * D);
  }));
  QS = sc; QQ = q8;
})());
async function unitIndex(id) {
  const vol = meta.vols.find(([v]) => v === id.split("-")[0]);
  if (!vol) return -1;
  const i = (await texts(vol[0])).u.findIndex(u => unitId(u) === id);
  return i < 0 ? -1 : vol[1] + i;
}
function near(k, ok) {
  const D = meta.qw_dims, s = new Float32Array(N).fill(-Infinity), o = k * D;
  for (let j = 0; j < N; j++) {
    if (!QS[j] || !ok(j)) continue;
    let d = 0;
    for (let t = 0, p = j * D; t < D; t++) d += QQ[o + t] * QQ[p + t];
    s[j] = QS[j] * QS[k] * d;
  }
  return s;
}

// ---- model, loaded at once and in parallel (Entscheid 11.12.2026)
let embed = null;
const loaded = {};
const modelReady = (async () => {
  env.allowLocalModels = false;
  const progress_callback = p => {
    if (p.status === "progress" && p.total) {
      loaded[p.file] = [p.loaded, p.total];
      const [l, t] = Object.values(loaded).reduce(([a, b], [x, y]) => [a + x, b + y], [0, 0]);
      status(`Bedeutungssuche lädt: ${Math.round(l / 1e6)} von ${Math.round(t / 1e6)} MB (nur beim ersten Besuch) — bis dahin wörtliche Treffer.`);
    }
  };
  const [tok, model] = await Promise.all([AutoTokenizer.from_pretrained(meta.model),
    AutoModel.from_pretrained(meta.model, {dtype: DTYPE, model_file_name: FILE, progress_callback})]);
  embed = async q => {
    const out = await model(await tok([meta.prompt + q], {padding: true, truncation: true}));
    const v = out.sentence_embedding.data.slice(0, meta.dims);
    let s = 0; for (const x of v) s += x * x; s = Math.sqrt(s) || 1;
    return Float32Array.from(v, x => x / s);
  };
  window.eaEmbed = embed;      // für die Prüfung gegen die Python-Vektoren
})().catch(err => { console.error(err); status("Die Bedeutungssuche konnte nicht geladen werden; es gilt die wörtliche Suche.", "warn"); });

// ---- scoring (as site_fulltext.Reader)
const tokens = q => [...new Set(norm(q).split(" ").filter(w => w.length > 1 && !STOP.has(w)))];
async function lex(q) {
  const s = new Float32Array(N), {k1, b, avgdl} = meta;
  for (const w of tokens(q)) {
    const [dir, blob] = await bucket(w.slice(0, 2));
    if (!dir[w]) continue;
    const [start, len, df] = dir[w], idf = Math.log(1 + (N - df + 0.5) / (df + 0.5));
    for (let i = start, k = -1; i < start + len;) {
      let gap = 0, shift = 0, byte;
      do { byte = blob[i++]; gap |= (byte & 0x7f) << shift; shift += 7; } while (byte >= 0x80);
      k += gap + 1;
      const tf = blob[i++];
      s[k] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * DL[k] / avgdl));
    }
  }
  return s;
}
function sem(qv) {
  const s = new Float32Array(N), D = meta.dims;
  for (let k = 0; k < N; k++) {
    let d = 0;
    for (let j = 0, o = k * D; j < D; j++) d += qv[j] * Q8[o + j];
    s[k] = SC[k] * d;
  }
  return s;
}
function ranked(s, ok, positiveOnly) {
  const idx = [];
  for (let k = 0; k < N; k++) if (ok(k) && (!positiveOnly || s[k] > 0)) idx.push(k);
  idx.sort((a, b) => s[b] - s[a]);
  return idx.slice(0, TOP);
}
function rrf(...lists) {
  const sc = new Map();
  for (const L of lists) L.forEach((k, r) => sc.set(k, (sc.get(k) || 0) + 1 / (RRF_K + r + 1)));
  return [...sc.keys()].sort((a, b) => sc.get(b) - sc.get(a));
}

// ---- search
let lastQ = null, order = [];
async function run() {
  const q = S.q.trim();
  history.replaceState(null, "", "?" + new URLSearchParams(Object.entries({wie: S.wie, q, modus: S.wie ? "" : S.mode, sort: S.sort, band: S.band, stand: S.stand, sprache: S.sprache,
    von: S.y0 || "", bis: S.y1 || "", dtype: params.get("dtype") || "", datei: params.get("datei") || ""}).filter(([, v]) => v)));
  $("#vwie").innerHTML = "";
  $("#vsnote").textContent = "";
  if (!q && !S.wie) { $("#vhits").innerHTML = ""; $("#vcount").textContent = ""; return; }
  const [va, vn] = S.band ? (meta.vols.find(([v]) => v === S.band) || []).slice(1) : [0, N];
  if (S.stand) {
    let have = 0;
    for (let k = va; k < va + vn; k++) if (STAND[k]) have++;
    $("#vsnote").textContent = `Nur Stellen aus Abschieden, an denen ${S.stand} laut Gesandtenliste vertreten war. Eine solche Liste `
      + `gibt es für ${Math.round(100 * have / vn)} % der Stellen ${S.band ? "dieses Bandes" : "aller Bände"}; die übrigen fehlen hier.`;
  }
  const bit = S.stand ? 1 << meta.staende.indexOf(S.stand) : 0;
  const lbit = S.sprache ? 1 << meta.sprachen.findIndex(([k]) => k === S.sprache) : 0;
  const ok = k => k >= va && k < va + vn && (!bit || STAND[k] & bit) && (!lbit || LANG[k] & lbit) && (!S.y0 || YEAR[k] >= S.y0) && (!S.y1 || (YEAR[k] && YEAR[k] <= S.y1));
  if (S.wie) return runNear(ok);
  const useSem = S.mode !== "lex" && embed, useLex = S.mode !== "sem" || !embed;
  const lists = [];
  if (useLex) lists.push(ranked(await lex(q), ok, true));
  if (useSem) { await vecsReady; lists.push(ranked(sem(await embed(q)), k => ok(k) && SC[k], false)); }
  const units = lists.length > 1 ? rrf(...lists) : lists[0];
  // group by Abschied (or Herrschaft article), best place first
  order = await group(units.slice(0, 400));
  lastQ = {q, words: new Set(tokens(q)), sem: !!useSem, lex: useLex};
  show();
}
async function group(units, skip = null) {
  const vols = [...new Set(units.map(k => volOf(k)[0]))];
  const T = Object.fromEntries(await Promise.all(vols.map(async v => [v, await texts(v)])));
  const docs = new Map();
  for (const k of units) {
    const [v, a] = volOf(k), u = T[v].u[k - a], [d, anchor, text] = u;
    if (d === skip) continue;
    if (!docs.has(d)) docs.set(d, {d, v, meta: T[v].d[d], places: []});
    docs.get(d).places.push({anchor, text, id: u[3] ? null : unitId(u)});
  }
  return [...docs.values()];
}
async function runNear(ok) {
  status("Ähnliche Stellen werden geladen …");
  const k = await unitIndex(S.wie);
  if (k < 0) { status(""); $("#vcount").textContent = "Diese Stelle ist nicht im Index."; $("#vhits").innerHTML = ""; return; }
  await qwLoad();
  if (!QS[k]) { status(""); $("#vcount").textContent = "Zu dieser Stelle sind noch keine ähnlichen berechnet."; $("#vhits").innerHTML = ""; return; }
  const [v, a] = volOf(k), T = await texts(v), [d, anchor, text] = T.u[k - a], [lab, year, link] = T.d[d];
  $("#vwie").innerHTML = `<b>Mehr davon:</b> Stellen, die inhaltlich nahe sind bei <a href="${esc(link + (anchor ? "#" + anchor : ""))}">${esc(lab)}</a>
    <span class="meta">${esc(meta.labels[v] || v)}${year ? " · " + year : ""}</span><br>${esc(text)}${text.length >= 240 ? " …" : ""}`;
  const s = near(k, ok);
  order = await group(ranked(s, j => s[j] > -Infinity && j !== k, false).slice(0, 400), d);
  lastQ = {q: "", words: new Set(), near: true};
  status(embed ? "Bedeutungssuche bereit." : "");
  show();
}
// #13: the hits in order of year (same year: by relevance, the sort is stable; no year: at the end)
function sorted() {
  if (!S.sort) return order;
  const y = h => h.meta[1] ?? null, dir = S.sort === "neu" ? -1 : 1;
  return [...order].sort((a, b) => (y(a) === null) - (y(b) === null) || dir * ((y(a) ?? 0) - (y(b) ?? 0)));
}
const decade = y => y === null || y === undefined ? "ohne Jahr" : `${Math.floor(y / 10) * 10}er Jahre`;
const mark = (text, words) => esc(text).replace(/[\p{L}ſ]+/gu, w => words.has(norm(w)) ? `<mark>${w}</mark>` : w);
function show() {
  const {words} = lastQ;
  const how = lastQ.near ? "ähnlich, nach den qwen-Vektoren" : lastQ.sem && lastQ.lex ? "kombiniert" : lastQ.sem ? "nach Bedeutung" : "wörtlich";
  const by = S.sort === "alt" ? ", älteste zuerst" : S.sort === "neu" ? ", jüngste zuerst" : "";
  $("#vcount").textContent = order.length ? `${order.length}${order.length >= 400 ? "+" : ""} Abschiede und Artikel (${how}${by})` : "Keine Treffer.";
  let last;
  $("#vhits").innerHTML = sorted().slice(0, S.shown).map(({d, v, meta: [lab, year, link], places}) => {
    const sep = S.sort && decade(year) !== last ? `<li class="vdec">${esc(last = decade(year))}</li>` : "";
    const p = places[0], href = link + (p.anchor ? "#" + p.anchor : "");
    const kind = p.anchor.startsWith("akt") ? "Aktenstück" : p.anchor.startsWith("p-") ? "Punkt" : p.anchor.startsWith("art-") ? "Artikel" : "Abschied";
    const more = places.length > 1 ? ` · ${places.length - 1} weitere Stelle${places.length > 2 ? "n" : ""}` : "";
    const mehr = p.id ? ` · <a class="mehr" href="?wie=${encodeURIComponent(p.id)}${S.sort ? "&sort=" + S.sort : ""}">Mehr davon</a>` : "";
    return `${sep}<li class="vt"><a href="${esc(href)}"><b>${esc(lab)}</b></a> <span class="meta">${esc(meta.labels[v] || v)}${year ? " · " + year : ""} · ${kind}${more}${mehr}</span>
      <p>${mark(p.text, words)}${p.text.length >= 240 ? " …" : ""}</p></li>`;
  }).join("");
  $("#vmore").hidden = order.length <= S.shown;
}

// für die Prüfung gegen site_fulltext.Reader.near: die ersten n Abschiede zu einer Einheit, ohne Filter
window.eaNear = async (id, n = 5) => {
  const k = await unitIndex(id);
  await qwLoad();
  const s = near(k, () => true), d = (await texts(volOf(k)[0])).u[k - volOf(k)[1]][0];
  return (await group(ranked(s, j => s[j] > -Infinity && j !== k, false).slice(0, 200), d)).slice(0, n).map(x => x.d);
};

// ---- form
$("#vq").value = S.q;
$("#vmode").value = S.mode;
$("#vsort").value = S.sort;
$("#vband").innerHTML = '<option value="">alle Bände</option>' + meta.vols.map(([v]) => `<option value="${v}">${esc(meta.labels[v] || v)}</option>`).join("");
$("#vband").value = S.band;
const opts = a => a.map(s => `<option>${esc(s)}</option>`).join("");
$("#vstand").innerHTML = `<option value="">alle Stände</option><optgroup label="XIII Orte">${opts(meta.staende.slice(0, meta.orte13))}</optgroup>`
  + `<optgroup label="Zugewandte">${opts(meta.staende.slice(meta.orte13))}</optgroup>`;
$("#vstand").value = S.stand;
$("#vsprache").innerHTML = '<option value="">alle Sprachen</option>' + meta.sprachen.map(([k, n]) => `<option value="${k}">mit ${n}</option>`).join("");
$("#vsprache").value = S.sprache;
$("#vy0").value = S.y0 || ""; $("#vy1").value = S.y1 || "";
$("#vform").addEventListener("submit", ev => {
  ev.preventDefault();
  // «Mehr davon» bleibt beim Ändern der Filter stehen, bis eine Suche eingegeben wird
  Object.assign(S, {wie: $("#vq").value.trim() ? "" : S.wie, q: $("#vq").value, mode: $("#vmode").value, sort: $("#vsort").value, band: $("#vband").value, stand: $("#vstand").value, sprache: $("#vsprache").value,
                    y0: +$("#vy0").value || 0, y1: +$("#vy1").value || 0, shown: PAGE});
  run();
});
["#vmode", "#vband", "#vstand", "#vsprache"].forEach(s => $(s).addEventListener("change", () => $("#vform").requestSubmit()));
$("#vmore").addEventListener("click", () => { S.shown += PAGE; show(); });
// the order of the hits only: no new search, the URL follows
$("#vsort").addEventListener("change", () => {
  S.sort = $("#vsort").value; S.shown = PAGE;
  const u = new URLSearchParams(location.search); S.sort ? u.set("sort", S.sort) : u.delete("sort");
  history.replaceState(null, "", "?" + u);
  if (lastQ) show();
});
status("Bedeutungssuche lädt … bis dahin wörtliche Treffer.");
modelReady.then(() => { if (embed) { status("Bedeutungssuche bereit.", "ok"); if (S.q && !S.wie) run(); } });
run();
