// Suchvergleich (s/suchvergleich.html, docs/PLAN_suche.md Schritt 7): gespeicherter Bericht s/suchvergleich.json,
// Ränge der erwarteten Abschiede je Modell und, für eine gewählte Frage, die drei Trefferlisten nebeneinander.
(async () => {
  const $ = s => document.querySelector(s);
  const esc = s => String(s ?? "").replace(/[&<>"]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}[c]));
  const R = await (await fetch("suchvergleich.json")).json();
  const ART = {gezielt: "gezielt", umschrieben: "andere Formulierung", erklaerend: "erklärend", mehrere: "mehrere Quellen"};
  const params = new URLSearchParams(location.hash.slice(1));
  let model = params.get("modell") || "seite", pick = params.get("frage") || "";
  $("#svmodel").innerHTML = R.models.map(m => `<option value="${m}">${esc(R.labels[m])}</option>`).join("");
  $("#svmodel").value = model;
  const f2 = x => x.toFixed(2).replace(".", ",");
  const ranks = r => r.map(x => x ?? "–").join(", ");
  const modes = () => [["lex", "wörtlich"], ["sem:" + model, "nach Bedeutung"], ["kombi:" + model, "kombiniert"]];
  const cell = r => `<td class="${r[1] === 1 ? "full" : r[1] === 0 ? "none" : "part"}">${f2(r[1])} <span class="meta">(${ranks(r[2])})</span></td>`;
  function rows() {
    $("#svrows").innerHTML = R.fragen.map(q => `<tr data-q="${q.id}"${q.id === pick ? ' class="sel"' : ""}>
      <td><a href="#frage=${q.id}&modell=${model}">${esc(q.text)}</a>${q.sprache !== "de" ? ` <span class="meta">${q.sprache}</span>` : ""}</td>
      <td class="meta">${ART[q.art]}</td>${modes().map(([m]) => cell(q.m[m])).join("")}</tr>`).join("");
  }
  function detail() {
    const q = R.fragen.find(x => x.id === pick);
    if (!q) { $("#svdetail").innerHTML = ""; return; }
    const exp = new Set(q.erwartet);
    const li = d => { const [lab, year, link] = R.docs[d] || [d, null, ""];
      return `<li${exp.has(d) ? ' class="hit"' : ""}>${link ? `<a href="${esc(link)}">${esc(lab)}</a>` : esc(lab)}${year ? ` <span class="meta">${year}</span>` : ""}${exp.has(d) ? " ✓" : ""}</li>`; };
    $("#svdetail").innerHTML = `<h3>${esc(q.text)}</h3><p class="meta">${ART[q.art]} · erwartet: ${q.erwartet.map(d => (R.docs[d] || [d])[0]).map(esc).join("; ")}</p>
      <div class="sv-cols">${modes().map(([m, lab]) => `<div><h4>${lab} <span class="meta">Vollständig@5 ${f2(q.m[m][1])}</span></h4><ol>${q.m[m][3].map(li).join("")}</ol></div>`).join("")}</div>`;
  }
  function route() {
    const p = new URLSearchParams(location.hash.slice(1));
    model = p.get("modell") || model; pick = p.get("frage") || "";
    $("#svmodel").value = model; rows(); detail();
    if (pick) $("#svdetail").scrollIntoView({block: "nearest"});
  }
  $("#svmodel").addEventListener("change", () => { model = $("#svmodel").value; location.hash = `frage=${pick}&modell=${model}`; });
  window.addEventListener("hashchange", route);
  route();
})();
