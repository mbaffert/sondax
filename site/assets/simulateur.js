/* Simulateur de second tour : version simple (/simulateur.html) et version complète
   (/simulateur-complet.html). Un seul script, le mode est lu dans les données (D.mode) ;
   le calcul (autoRate, run, tilt, calc) est le même dans les deux modes.
   Toutes les données (candidats, familles, scores par défaut, duels sondés, corps électoral)
   viennent de <script type="application/json" id="sim-data">, écrit par
   scripts/build_simulateur.py : aucune valeur n'est écrite en dur ici. */
(() => {
const D = JSON.parse(document.getElementById("sim-data").textContent);
const complet = D.mode !== "simple", LAST = complet ? "p4" : "p3";
const INSCRITS = D.inscrits, BN_T1 = D.bn_t1;
const IDS = Object.keys(D.candidats);
const BASE = { ...D.defaut.scores };
for (const i of IDS) if (!(i in BASE)) BASE[i] = 0;
const $ = id => document.getElementById(id);
const C = D.candidats;
const nom = i => C[i].nom, full = i => C[i].prenom + " " + C[i].nom;
const f1 = x => x.toLocaleString("fr-FR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
const f0 = x => Math.round(x).toLocaleString("fr-FR");
const sig = z => 1 / (1 + Math.exp(-z));
const clamp = (x, a, b) => Math.max(a, Math.min(b, x));
const key = (a, b) => [a, b].sort().join("|");
const total = t => IDS.reduce((s, i) => s + (+t[i] || 0), 0);
const S = { t1: { ...BASE }, custom: {}, part: D.defaut.participation, mob: D.defaut.mob, split: D.defaut.split, tab: "p1", max: 1 };

function arrondi100(o) {
  const k = Object.keys(o), t = k.reduce((s, i) => s + o[i], 0) || 1;
  const x = k.map(i => [i, o[i] / t * 100]), r = Object.fromEntries(x.map(([i, v]) => [i, Math.floor(v)]));
  let reste = 100 - k.reduce((s, i) => s + r[i], 0);
  x.sort((a, b) => (b[1] % 1) - (a[1] % 1));
  for (const [i] of x) { if (reste <= 0) break; r[i]++; reste--; }
  return r;
}

/* ---- tri et qualifiés ---- */
function ordre(t = S.t1) { return [...IDS].sort((a, b) => (+t[b] || 0) - (+t[a] || 0)); }
function finalists(t = S.t1) { return ordre(t).slice(0, 2); }

/* ---- calcul ---- */
function autoRate(i, A, B, tilt) {
  const x = C[i].pos, dA = Math.abs(x - C[A].pos), dB = Math.abs(x - C[B].pos);
  const go = clamp(0.74 - 0.32 * Math.min(dA, dB), 0.15, 0.95);
  const a = go * sig(2.4 * (dB - dA) + tilt);
  return { a, b: go - a };
}
function run(t, A, B, tilt, custom, part, mob, split) {
  const tot = total(t) || 1, vot = INSCRITS * part / 100, expr = vot * (1 - BN_T1), abst = INSCRITS - vot;
  const v = i => (+t[i] || 0) / tot * expr;
  let VA = v(A), VB = v(B);
  const rows = [];
  for (const i of IDS) {
    if (i === A || i === B || !(+t[i] > 0)) continue;
    const c = custom[i], r = c ? { a: (1 - c.ab) * c.sh, b: (1 - c.ab) * (1 - c.sh) } : autoRate(i, A, B, tilt);
    VA += v(i) * r.a; VB += v(i) * r.b;
    rows.push({ i, v: v(i), share: (+t[i] || 0) / tot * 100, ...r });
  }
  VA += abst * mob / 100 * split / 100; VB += abst * mob / 100 * (1 - split / 100);
  return { VA, VB, pA: VA / (VA + VB) * 100, rows, abst, vot, nonExpr: INSCRITS - VA - VB };
}
/* Inclinaison : calée par bissection pour que le scénario par défaut redonne la
   moyenne des dernières mesures du duel ; conservée quand le 1er tour change. */
const tiltCache = {};
function tilt(A, B) {
  const k = key(A, B), ref = D.duels[k];
  if (!ref) return 0;
  if (k in tiltCache) return tiltCache[k];
  const cible = ref.a === A ? ref.p : 100 - ref.p;
  let lo = -8, hi = 8;
  for (let n = 0; n < 60; n++) {
    const m = (lo + hi) / 2, r = run(BASE, A, B, m, {}, D.defaut.participation, D.defaut.mob, D.defaut.split);
    if (r.pA < cible) lo = m; else hi = m;
  }
  return tiltCache[k] = (lo + hi) / 2;
}
function calc() {
  const [A, B] = finalists();
  return { A, B, ...run(S.t1, A, B, tilt(A, B), S.custom, S.part, S.mob, S.split) };
}

/* ---- formats ---- */
function pp(a) { const r = Math.round(a); return r === 50 && Math.abs(a - 50) >= 0.05 ? [f1(a), f1(100 - a)] : [String(r), String(100 - r)]; }
function mv(n) { n = Math.abs(n); return n >= 1e5 ? f1(n / 1e6) + " M" : f0(Math.round(n / 1e3) * 1e3); }
function mio(n) { return f1(n / 1e6) + " million" + (n >= 2e6 ? "s" : ""); }
const esc = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function av(i, sz) {
  const c = C[i].couleur;
  if (C[i].photo) return `<img class="av" src="/${C[i].photo}" alt="" width="${sz}" height="${sz}" style="width:${sz}px;height:${sz}px;box-shadow:0 0 0 3px ${c}">`;
  return `<span class="av ini" style="width:${sz}px;height:${sz}px;background:${c};font-size:${Math.round(sz * .38)}px">${esc(C[i].initiales)}</span>`;
}

/* ---- étape 1 ---- */
function rowT1(i, A, B, tot) {
  const q = i === A || i === B ? " · qualifié" : "";
  return `<div class="t1row" data-r="${i}"><label class="nm" for="s-${i}">${esc(full(i))}<span class="vt">${voixT1(i, tot)} de voix${q}</span></label>` +
    `<div class="mini"><i style="width:${miniW(i)}%;background:${C[i].couleur}"></i></div>` +
    `<input id="s-${i}" data-i="${i}" type="number" inputmode="numeric" min="0" max="100" step="1" value="${S.t1[i]}"></div>`;
}
const voixT1 = (i, tot) => mv((+S.t1[i] || 0) / (tot || 1) * INSCRITS * S.part / 100 * (1 - BN_T1));
const miniW = i => (+S.t1[i] || 0) / Math.max(1, ...IDS.map(j => +S.t1[j] || 0)) * 100;
function renderTotal() {
  if (!complet) return;
  const tot = total(S.t1), ok = tot === 100;
  $("total").innerHTML = `<span${ok ? "" : ` class="warn"`}>Total : ${tot} %${ok ? "" : tot < 100 ? ` — il manque ${100 - tot} point${100 - tot > 1 ? "s" : ""}` : ` — ${tot - 100} point${tot - 100 > 1 ? "s" : ""} de trop`}</span>` +
    `${ok ? "" : `<button class="btn" id="adj" type="button">Ajuster à 100 %</button>`}<button class="lnk" id="rT1" type="button">Revenir au dernier sondage</button>`;
  if (!ok) $("adj").onclick = () => { S.t1 = arrondi100(S.t1); S.custom = {}; all(); };
  $("rT1").onclick = () => { S.t1 = { ...BASE }; S.custom = {}; all(); };
}
function renderT1() {
  if (!complet) return;
  const [A, B] = finalists(), tot = total(S.t1);
  $("t1").innerHTML = ordre().map(i => rowT1(i, A, B, tot)).join("");
  renderTotal();
}
/* Mise à jour sur place (le champ garde le focus, l'ordre est rétabli à la sortie de la liste). */
function majT1() {
  if (!complet) return;
  const [A, B] = finalists(), tot = total(S.t1);
  for (const i of IDS) {
    const row = $("t1").querySelector(`[data-r="${i}"]`); if (!row) continue;
    row.querySelector(".vt").textContent = `${voixT1(i, tot)} de voix${i === A || i === B ? " · qualifié" : ""}`;
    row.querySelector(".mini i").style.width = miniW(i) + "%";
  }
  renderTotal();
}
if (complet) {
  $("t1").addEventListener("change", e => {
    const el = e.target; if (!el.dataset.i) return;
    S.t1[el.dataset.i] = clamp(Math.round(parseFloat(String(el.value).replace(",", ".")) || 0), 0, 100);
    el.value = S.t1[el.dataset.i]; S.custom = {};
    majT1(); renderDuel(); renderReps(); renderResult();
  });
  $("t1").addEventListener("focusout", e => { if (!e.relatedTarget || !$("t1").contains(e.relatedTarget)) renderT1(); });
  $("t1").addEventListener("keydown", e => { if (e.key === "Enter" && e.target.dataset.i) { e.target.dispatchEvent(new Event("change", { bubbles: true })); renderT1(); } });
}

/* ---- étape 2 ---- */
function renderDuel() { const [A, B] = finalists(); $("tDuel").textContent = `Reports de voix entre ${full(A)} et ${full(B)}`; renderHyp(); }
function repRow(r, A, B) {
  const ab = Math.round((1 - r.a - r.b) * 100), go = r.a + r.b, sh = go > 0 ? Math.round(r.a / go * 100) : 50;
  const pa = Math.round(r.a * 100), pb = Math.round(r.b * 100), pab = 100 - pa - pb;
  return `<div class="rep" id="r-${r.i}"><div class="hd"><b>Électeurs de ${esc(full(r.i))}</b><span>${Math.round(r.share)} % · ${mv(r.v)} de voix</span></div>` +
    `<div class="bar"><i style="width:${pa}%;background:${C[A].couleur}"></i><i style="width:${pb}%;background:${C[B].couleur}"></i></div>` +
    `<div class="leg">${[pa, pb, pab].map(p => `<span style="flex:${Math.max(p, 0.01)} 1 0"><b>${p} %</b></span>`).join("")}</div>` +
    `<div class="sl"><label for="x-${r.i}">Abstention ou blanc <b class="sv">${ab} %</b></label><input type="range" id="x-${r.i}" data-i="${r.i}" data-s="ab" min="0" max="100" value="${ab}" style="accent-color:var(--grisfonce)"></div>` +
    `<div class="sl"><label for="h-${r.i}">Parmi les votants <b class="sv">${sh} % ${esc(nom(A))} · ${100 - sh} % ${esc(nom(B))}</b></label><input type="range" id="h-${r.i}" data-i="${r.i}" data-s="sh" min="0" max="100" value="${sh}" class="duel-sl" style="--ca:${C[A].couleur};--cb:${C[B].couleur}"></div></div>`;
}
/* Version simple : un encadré par famille politique. Valeurs de départ = moyenne, pondérée par
   les voix, des reports par défaut de ses candidats ; un curseur applique la même valeur à tous. */
function fams(R) {
  return D.familles.map(f => {
    const m = R.rows.filter(r => C[r.i].fam === f.id).sort((x, y) => y.share - x.share);
    const v = m.reduce((t, r) => t + r.v, 0);
    if (!v) return null;
    return { k: f.id, titre: f.titre, m, v, share: m.reduce((t, r) => t + r.share, 0),
      a: m.reduce((t, r) => t + r.v * r.a, 0) / v, b: m.reduce((t, r) => t + r.v * r.b, 0) / v };
  }).filter(Boolean);
}
/* Valeurs affichées d'une famille (entiers, le total fait 100) ; l'abstention est le complément. */
function famVals(F) {
  const go = F.a + F.b, pa = Math.round(F.a * 100), pb = Math.round(F.b * 100);
  return { pa, pb, ab: 100 - pa - pb, sh: go > 0 ? Math.round(F.a / go * 100) : 50 };
}
function famRow(F, A, B) {
  const { pa, pb, ab, sh } = famVals(F), pab = ab;
  return `<div class="rep" id="f-${F.k}"><div class="hd"><b>${esc(F.titre)}</b><span>${Math.round(F.share)} % · ${mv(F.v)} de voix</span></div>` +
    `<p class="qui">${F.m.map(r => esc(nom(r.i))).join(", ")}</p>` +
    `<div class="bar"><i style="width:${pa}%;background:${C[A].couleur}"></i><i style="width:${pb}%;background:${C[B].couleur}"></i></div>` +
    `<div class="leg">${[pa, pb, pab].map(p => `<span style="flex:${Math.max(p, 0.01)} 1 0"><b>${p} %</b></span>`).join("")}</div>` +
    `<div class="sl"><label for="x-${F.k}">Abstention ou blanc <b class="sv">${ab} %</b></label><input type="range" id="x-${F.k}" data-k="${F.k}" data-s="ab" min="0" max="100" value="${ab}" style="accent-color:var(--grisfonce)"></div>` +
    `<div class="sl"><label for="h-${F.k}">Parmi les votants <b class="sv">${sh} % ${esc(nom(A))} · ${100 - sh} % ${esc(nom(B))}</b></label><input type="range" id="h-${F.k}" data-k="${F.k}" data-s="sh" min="0" max="100" value="${sh}" class="duel-sl" style="--ca:${C[A].couleur};--cb:${C[B].couleur}"></div></div>`;
}
function renderFams() {
  const R = calc(), { A, B } = R;
  $("qualif").innerHTML = `Qualifiés d'après le dernier sondage (${D.source}) : ${esc(full(A))} ${S.t1[A]} %, ${esc(full(B))} ${S.t1[B]} %.`;
  $("reps").innerHTML = fams(R).map(F => famRow(F, A, B)).join("");
  $("reps").querySelectorAll("input[type=range]").forEach(el => el.oninput = () => {
    const k = el.dataset.k, F = fams(calc()).find(x => x.k === k), v = famVals(F);
    const c = { ab: v.ab / 100, sh: v.sh / 100, [el.dataset.s]: el.value / 100 };
    for (const r of F.m) S.custom[r.i] = { ...c };
    const d = document.createElement("div"); d.innerHTML = famRow(fams(calc()).find(x => x.k === k), A, B);
    const old = $("f-" + k);
    for (const q of [".bar", ".leg"]) old.querySelector(q).replaceWith(d.querySelector(q));
    old.querySelectorAll(".sv").forEach((b, n) => b.innerHTML = d.querySelectorAll(".sv")[n].innerHTML);
    renderResult();
  });
}
function renderReps() {
  if (!complet) return renderFams();
  const R = calc(), { A, B } = R, rows = R.rows.sort((x, y) => y.share - x.share), big = rows.slice(0, 5), small = rows.slice(5);
  const open = $("reps").querySelector("details")?.open;
  $("reps").innerHTML = big.map(r => repRow(r, A, B)).join("") +
    (small.length ? `<details class="petits"${open ? " open" : ""}><summary>${small.length > 1 ? `Les ${small.length} petits candidats` : "Le petit candidat"}</summary>${small.map(r => repRow(r, A, B)).join("")}</details>` : "");
  $("reps").querySelectorAll("input[type=range]").forEach(el => el.oninput = () => {
    const i = el.dataset.i; let c = S.custom[i];
    if (!c) { const r = calc().rows.find(x => x.i === i), go = r.a + r.b; c = { ab: Math.round((1 - go) * 100) / 100, sh: go > 0 ? Math.round(r.a / go * 100) / 100 : .5 }; }
    c = { ...c, [el.dataset.s]: el.value / 100 }; S.custom[i] = c;
    const row = calc().rows.find(x => x.i === i), d = document.createElement("div"); d.innerHTML = repRow(row, A, B);
    const old = $("r-" + i);
    for (const q of [".hd", ".bar", ".leg"]) old.querySelector(q).replaceWith(d.querySelector(q));
    old.querySelectorAll(".sv").forEach((b, k) => b.innerHTML = d.querySelectorAll(".sv")[k].innerHTML);
    renderResult();
  });
}

/* ---- étape 3 ---- */
function renderHyp() {
  const [A, B] = finalists(), ab1 = INSCRITS * (1 - S.part / 100);
  const pa = Math.round(S.mob * S.split / 100), pb = Math.round(S.mob * (1 - S.split / 100)), pr = 100 - pa - pb;
  $("mob").value = 100 - S.mob; $("split").value = S.split;
  if (complet) { $("part").value = S.part; $("vPart").textContent = S.part + " %"; }
  $("hAbs").textContent = `${100 - S.part} % des inscrits · ${mv(ab1)} de personnes`;
  $("barAbs").innerHTML = `<i style="width:${pa}%;background:${C[A].couleur}"></i><i style="width:${pb}%;background:${C[B].couleur}"></i>`;
  $("legAbs").innerHTML = [pa, pb, pr].map(p => `<span style="flex:${Math.max(p, .01)} 1 0"><b>${p} %</b></span>`).join("");
  $("vMob").textContent = (100 - S.mob) + " %"; $("vSplit").textContent = `${S.split} % ${nom(A)} · ${100 - S.split} % ${nom(B)}`;
  const sp = $("split"); sp.style.setProperty("--ca", C[A].couleur); sp.style.setProperty("--cb", C[B].couleur);
}
(complet ? ["part", "mob", "split"] : ["mob", "split"]).forEach(k => $(k).oninput = () => {
  S[k] = k === "mob" ? 100 - $(k).value : +$(k).value;
  renderHyp(); renderResult(); if (k === "part") { majT1(); renderReps(); }
});

/* ---- étape 4 ---- */
function renderResult() {
  const R = calc(), { A, B } = R, exprT2 = (R.VA + R.VB) / INSCRITS * 100, [pa, pb] = pp(R.pA), tot = total(S.t1);
  $("result").innerHTML =
    `${tot !== 100 ? `<p class="alerte">Le premier tour fait ${tot} % au lieu de 100 % : les scores sont recalés proportionnellement pour le calcul.</p>` : ""}` +
    `<div class="duo"><div>${av(A, 96)}<div class="n">${esc(full(A))}</div><div class="p">${pa} %</div></div><div>${av(B, 96)}<div class="n">${esc(full(B))}</div><div class="p">${pb} %</div></div></div>` +
    `<div class="bar"><i style="width:${R.pA}%;background:${C[A].couleur}"></i><i style="width:${100 - R.pA}%;background:${C[B].couleur}"></i><span class="mid"></span></div>` +
    `<div class="absbig"><b>${Math.round(100 - exprT2)} %</b><span>d'abstention, blancs et nuls</span></div>` +
    `<ul class="tot"><li><i style="background:${C[A].couleur}"></i>${esc(full(A))}<b>${mio(R.VA)}</b></li>` +
    `<li><i style="background:${C[B].couleur}"></i>${esc(full(B))}<b>${mio(R.VB)}</b></li>` +
    `<li><i style="background:var(--abst)"></i>Abstention, blancs et nuls<b>${mio(R.nonExpr)}</b></li>` +
    `<li class="sum">Total des inscrits<b>${mio(INSCRITS)}</b></li></ul>` +
    `<div class="share"><button class="btn" id="partager" type="button">Partager ce scénario</button><button class="btn ghost" id="reset" type="button">Tout remettre à zéro</button>` +
    `<a class="lnk dl" id="dl" download="simulateur-sondax.png">Télécharger l'image</a></div>` +
    `<input class="lien" id="lien" readonly aria-label="Lien du scénario">`;
  $("partager").onclick = partager; $("reset").onclick = reset;
  if (!complet) $("versionComplete").href = `${new URL(D.url_complet).pathname}?s=${encoder()}`;
}

/* ---- mesure (Umami) : sans effet si Umami est absent ou bloqué ---- */
function suivre(nom, donnees) {
  const essai = () => { try { if (window.umami && typeof window.umami.track === "function") { window.umami.track(nom, donnees); return true; } } catch (e) { /* mesure facultative */ } return false; };
  if (!essai()) window.addEventListener("load", essai, { once: true });
}
const vainqueur = R => R.pA >= 50 ? R.A : R.B;
let dernierEnvoi = null, chargement = true;

/* ---- partage : lien ?s=part.mob.split_id:score,…_id:ab:sh,… (version complète ; la version simple
   en déduit aussi le lien « Version complète », les réglages de famille étant recopiés sur chaque candidat)
   Version simple : ?s=f1.mob.split_famille:ab:sh,… ---- */
function encoder() {
  const sc = IDS.filter(i => +S.t1[i] > 0).map(i => `${i}:${Math.round(S.t1[i])}`).join(",");
  const cu = Object.keys(S.custom).map(i => `${i}:${Math.round(S.custom[i].ab * 100)}:${Math.round(S.custom[i].sh * 100)}`).join(",");
  return `${S.part}.${S.mob}.${S.split}_${sc}` + (cu ? `_${cu}` : "");
}
function decoder(s) {
  const [h, sc, cu] = String(s).split("_"), [part, mob, split] = (h || "").split(".").map(Number);
  if (![part, mob, split].every(Number.isFinite) || !sc) return false;
  const t1 = Object.fromEntries(IDS.map(i => [i, 0]));
  for (const p of sc.split(",")) { const [i, v] = p.split(":"); if (i in t1 && Number.isFinite(+v)) t1[i] = clamp(Math.round(+v), 0, 100); }
  if (!IDS.some(i => t1[i] > 0)) return false;
  const custom = {};
  for (const p of (cu || "").split(",").filter(Boolean)) {
    const [i, ab, sh] = p.split(":");
    if (i in t1 && Number.isFinite(+ab) && Number.isFinite(+sh)) custom[i] = { ab: clamp(+ab, 0, 100) / 100, sh: clamp(+sh, 0, 100) / 100 };
  }
  Object.assign(S, { t1, custom, part: clamp(Math.round(part), 55, 90), mob: clamp(Math.round(mob), 0, 100), split: clamp(Math.round(split), 0, 100) });
  return true;
}
const PREFIXE_SIMPLE = "f1.";
function encoderSimple() {
  const fa = D.familles.map(f => {
    const i = IDS.find(j => C[j].fam === f.id && S.custom[j]);
    return i ? `${f.id}:${Math.round(S.custom[i].ab * 100)}:${Math.round(S.custom[i].sh * 100)}` : "";
  }).filter(Boolean).join(",");
  return `${PREFIXE_SIMPLE}${S.mob}.${S.split}` + (fa ? `_${fa}` : "");
}
function decoderSimple(s) {
  s = String(s); if (!s.startsWith(PREFIXE_SIMPLE)) return false;
  const [h, fa] = s.slice(PREFIXE_SIMPLE.length).split("_"), [mob, split] = (h || "").split(".").map(Number);
  if (![mob, split].every(Number.isFinite)) return false;
  const [A, B] = finalists(), custom = {};
  for (const p of (fa || "").split(",").filter(Boolean)) {
    const [k, ab, sh] = p.split(":");
    if (!D.familles.some(f => f.id === k) || !Number.isFinite(+ab) || !Number.isFinite(+sh)) continue;
    for (const i of IDS) if (C[i].fam === k && i !== A && i !== B) custom[i] = { ab: clamp(+ab, 0, 100) / 100, sh: clamp(+sh, 0, 100) / 100 };
  }
  Object.assign(S, { custom, mob: clamp(Math.round(mob), 0, 100), split: clamp(Math.round(split), 0, 100) });
  return true;
}
const code = () => complet ? encoder() : encoderSimple();
const reportsModifies = () => complet ? Object.keys(S.custom).length : new Set(Object.keys(S.custom).map(i => C[i].fam)).size;
const lienScenario = () => `${D.url}?s=${code()}`;

async function charger(src) {
  return new Promise(ok => { const im = new Image(); im.onload = () => ok(im); im.onerror = () => ok(null); im.src = src; });
}
async function image() {
  const R = calc(), { A, B } = R, [pa, pb] = pp(R.pA), W = 1200, H = 630;
  await Promise.all(['700 40px "Space Grotesk"', '600 30px "Space Grotesk"', '400 24px "IBM Plex Sans"'].map(f => document.fonts.load(f).catch(() => {})));
  const cv = document.createElement("canvas"); cv.width = W; cv.height = H; const g = cv.getContext("2d");
  g.fillStyle = "#F7F8F5"; g.fillRect(0, 0, W, H);
  g.fillStyle = "#0B2E6F"; g.fillRect(0, 0, W, 10);
  g.textBaseline = "alphabetic";
  g.fillStyle = "#0B2E6F"; g.font = '700 34px "Space Grotesk", sans-serif'; g.textAlign = "left"; g.fillText("Simulez le second tour", 60, 70);
  const port = async (i, cx, cy, r) => {
    const im = C[i].photo ? await charger("/" + C[i].photo) : null;
    g.save(); g.beginPath(); g.arc(cx, cy, r, 0, 7); g.closePath(); g.clip();
    if (im) { const s = Math.max(2 * r / im.width, 2 * r / im.height); g.drawImage(im, cx - im.width * s / 2, cy - im.height * s / 2, im.width * s, im.height * s); }
    else { g.fillStyle = C[i].couleur; g.fillRect(cx - r, cy - r, 2 * r, 2 * r); g.fillStyle = "#fff"; g.font = `700 ${r * .7}px "Space Grotesk", sans-serif`; g.textAlign = "center"; g.fillText(C[i].initiales, cx, cy + r * .25); }
    g.restore(); g.beginPath(); g.arc(cx, cy, r + 3, 0, 7); g.lineWidth = 6; g.strokeStyle = C[i].couleur; g.stroke();
  };
  await port(A, 150, 215, 80); await port(B, W - 150, 215, 80);
  g.fillStyle = "#202632"; g.textAlign = "left"; g.font = '600 30px "Space Grotesk", sans-serif'; g.fillText(full(A), 255, 190);
  g.font = '700 92px "Space Grotesk", sans-serif'; g.fillText(pa + " %", 252, 280);
  g.textAlign = "right"; g.font = '600 30px "Space Grotesk", sans-serif'; g.fillText(full(B), W - 255, 190);
  g.font = '700 92px "Space Grotesk", sans-serif'; g.fillText(pb + " %", W - 252, 280);
  const x0 = 60, bw = W - 120, by = 335, bh = 44, wa = bw * R.pA / 100;
  g.fillStyle = C[A].couleur; g.fillRect(x0, by, wa, bh); g.fillStyle = C[B].couleur; g.fillRect(x0 + wa, by, bw - wa, bh);
  g.fillStyle = "#202632"; g.fillRect(W / 2 - 1.5, by - 8, 3, bh + 16);
  g.textAlign = "center"; g.font = '700 44px "Space Grotesk", sans-serif';
  g.fillText(`${Math.round(100 - (R.VA + R.VB) / INSCRITS * 100)} % d'abstention, blancs et nuls`, W / 2, 470);
  g.fillStyle = "#66707D"; g.font = '400 24px "IBM Plex Sans", sans-serif'; g.textAlign = "left"; g.fillText("Scénario construit sur Sondax", 60, 580);
  g.textAlign = "right"; g.fillStyle = "#0A62DC"; g.font = '600 26px "Space Grotesk", sans-serif'; g.fillText("sondax.fr/simulateur", W - 60, 580);
  return new Promise(ok => cv.toBlob(ok, "image/png"));
}
async function partager() {
  const url = lienScenario(), b = $("partager"), R = calc(), [pa, pb] = pp(R.pA);
  const mode = matchMedia("(pointer:coarse)").matches && navigator.share ? "natif" : "lien";
  const evt = { duel: `${R.A}|${R.B}`, vainqueur: vainqueur(R), scenario: code(), mode, version: D.mode || "complet" };
  if (mode === "lien") suivre("simulation_partage", evt);
  const texte = `Mon second tour : ${nom(R.A)} ${pa} %, ${nom(R.B)} ${pb} %`;
  let blob = null; try { blob = await image(); } catch (e) { /* image facultative */ }
  if (blob) { const dl = $("dl"); dl.href = URL.createObjectURL(blob); dl.classList.add("on"); }
  const mobile = matchMedia("(pointer:coarse)").matches && navigator.share;
  if (mobile) {
    try {
      const data = { title: "Simulez le second tour", text: texte, url };
      const f = blob && new File([blob], "simulateur-sondax.png", { type: "image/png" });
      if (f && navigator.canShare && navigator.canShare({ files: [f] })) data.files = [f];
      await navigator.share(data); suivre("simulation_partage", evt); return;
    } catch (e) { if (e.name === "AbortError") return; suivre("simulation_partage", { ...evt, mode: "lien" }); }
  }
  const l = $("lien"); l.value = url;
  try { await navigator.clipboard.writeText(url); b.textContent = "Lien copié"; }
  catch (e) { l.style.display = "block"; l.select(); b.textContent = "Copiez le lien ci-dessous"; }
}

/* ---- navigation ---- */
function go(p) {
  S.tab = p; const n = +p.slice(1); S.max = Math.max(S.max, n);
  document.querySelectorAll("#sim .stepper button").forEach(x => {
    const k = +x.dataset.p.slice(1);
    x.classList.toggle("on", k === n); x.classList.toggle("done", k !== n && k <= S.max);
    x.setAttribute("aria-selected", k === n); x.closest("li").classList.toggle("past", k < n);
  });
  document.querySelectorAll("#sim .pane").forEach(x => x.classList.toggle("on", x.id === p));
  if (p === LAST) {
    const sc = code();
    if (sc !== dernierEnvoi) {
      dernierEnvoi = sc;
      const R = calc(), [pa, pb] = pp(R.pA);
      suivre("simulation_resultat", {
        duel: `${R.A}|${R.B}`, finaliste_1: R.A, finaliste_2: R.B, score_1: +pa, score_2: +pb, vainqueur: vainqueur(R),
        abstention_t2: Math.round(100 - (R.VA + R.VB) / INSCRITS * 100), reports_modifies: reportsModifies(), version: D.mode || "complet",
        origine: chargement && charge ? "lien_partage" : "simulation", scenario: sc
      });
    }
  }
  const w = $("sim"); if (w.getBoundingClientRect().top < 0) w.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" });
}
document.querySelectorAll("#sim .stepper button").forEach(b => b.onclick = () => go(b.dataset.p));
document.querySelectorAll("#sim [data-go]").forEach(b => b.onclick = () => go(b.dataset.go));
function reset() {
  Object.assign(S, { t1: { ...BASE }, custom: {}, part: D.defaut.participation, mob: D.defaut.mob, split: D.defaut.split, max: 1 });
  history.replaceState(null, "", location.pathname); all(); go("p1");
}
function all() { renderT1(); renderDuel(); renderReps(); renderHyp(); renderResult(); }

const partage = new URLSearchParams(location.search).get("s");
const charge = partage && (complet ? decoder(partage) : decoderSimple(partage));
all();
if (charge) { S.max = +LAST.slice(1); go(LAST); } else go("p1");
chargement = false;
})();
