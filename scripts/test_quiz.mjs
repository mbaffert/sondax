// Tests de la logique du quiz (site/assets/quiz.js) : tirage, barème, classement.
// Usage : node scripts/test_quiz.mjs   (après python scripts/build_quiz.py pour le test sur la vraie base)
import assert from 'node:assert/strict';
import { createRequire } from 'node:module';
import { readFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const ici = path.dirname(fileURLToPath(import.meta.url));
const racine = path.resolve(ici, '..');
const require = createRequire(import.meta.url);
const Q = require(path.join(racine, 'site/assets/quiz.js'));

let n = 0;
function test(nom, f) { f(); n++; console.log('ok  ' + nom); }

// Générateur pseudo-aléatoire reproductible (mulberry32)
function rng(graine) {
  let a = graine >>> 0;
  return function () {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const prop = (id, ...cands) => ({ id, t: 'x', x: id, p: cands.map(c => ({ c, u: 'https://exemple.fr', o: 1 })) });

function comptes(ecran) {
  const c = {};
  for (const p of ecran) for (const x of Q.porteursDe(p)) c[x] = (c[x] || 0) + 1;
  return c;
}

// Base synthétique : 15 candidats, 4 propositions chacun, plus des propositions partagées
function baseLarge() {
  const props = [];
  for (let i = 0; i < 15; i++) for (let k = 0; k < 4; k++) props.push(prop(`c${i}-${k}`, `c${i}`));
  props.push(prop('partage-a', 'c0', 'c1'), prop('partage-b', 'c2', 'c3', 'c4'), prop('partage-c', 'c5', 'c14'));
  return props;
}

test('au plus 1 proposition par candidat et 10 au plus par écran (15 candidats)', () => {
  const props = baseLarge();
  for (let g = 1; g <= 2000; g++) {
    const e = Q.tirerEcran(props, { rng: rng(g), max: 10 });
    assert.ok(e.length <= 10, 'plus de 10 propositions');
    assert.equal(new Set(e.map(p => p.id)).size, e.length, 'proposition en double');
    for (const [c, k] of Object.entries(comptes(e))) assert.ok(k <= 1, `${c} apparaît ${k} fois (graine ${g})`);
  }
});

test('écran plein (10) quand assez de candidats, et 10 candidats tirés au hasard', () => {
  const props = [];
  for (let i = 0; i < 15; i++) for (let k = 0; k < 3; k++) props.push(prop(`c${i}-${k}`, `c${i}`));
  const vus = {};
  for (let g = 1; g <= 3000; g++) {
    const e = Q.tirerEcran(props, { rng: rng(g), max: 10 });
    assert.equal(e.length, 10);
    for (const c of Object.keys(comptes(e))) vus[c] = (vus[c] || 0) + 1;
  }
  // Chaque candidat doit être présent dans environ 10/15 des écrans
  for (let i = 0; i < 15; i++) {
    const part = vus[`c${i}`] / 3000;
    assert.ok(Math.abs(part - 10 / 15) < 0.05, `c${i} présent dans ${(part * 100).toFixed(1)} % des écrans`);
  }
});

test('moins de 10 candidats : tous présents, complément par une 2e proposition, jamais 3', () => {
  const props = [];
  for (let i = 0; i < 6; i++) for (let k = 0; k < 3; k++) props.push(prop(`c${i}-${k}`, `c${i}`));
  for (let g = 1; g <= 500; g++) {
    const e = Q.tirerEcran(props, { rng: rng(g), max: 10 });
    const c = comptes(e);
    assert.equal(e.length, 10);
    assert.equal(Object.keys(c).length, 6, 'un candidat manque');
    for (const k of Object.values(c)) assert.ok(k >= 1 && k <= 2);
  }
  // Pas assez de matière : on s'arrête quand il n'y a plus rien
  const maigre = [prop('a1', 'a'), prop('b1', 'b'), prop('b2', 'b'), prop('b3', 'b'), prop('c1', 'c')];
  const e = Q.tirerEcran(maigre, { rng: rng(3), max: 10 });
  assert.equal(e.length, 4);
  assert.deepEqual(comptes(e), { a: 1, b: 2, c: 1 });
});

test('« Autres propositions » évite les propositions déjà vues quand c’est possible', () => {
  const props = baseLarge();
  const e1 = Q.tirerEcran(props, { rng: rng(7), max: 10 });
  const e2 = Q.tirerEcran(props, { rng: rng(8), max: 10, eviter: e1.map(p => p.id) });
  const deja = new Set(e1.map(p => p.id));
  assert.ok(e2.every(p => !deja.has(p.id)));
});

test('barème 3/2/1 attribué à chaque porteur, propositions montrées comptées', () => {
  const props = [prop('p1', 'a', 'b'), prop('p2', 'c'), prop('p3', 'a'), prop('p4', 'd'), prop('p5', 'b', 'c', 'd')];
  const parId = Object.fromEntries(props.map(p => [p.id, p]));
  const s = Q.calculerScores([
    { montres: ['p1', 'p2', 'p3', 'p4'], classement: ['p1', 'p2', 'p3'] },
    { montres: ['p5', 'p4'], classement: ['p5', 'p4'] }
  ], parId);
  assert.deepEqual(s.a, { points: 3 + 1, montres: 2 });
  assert.deepEqual(s.b, { points: 3 + 3, montres: 2 });
  assert.deepEqual(s.c, { points: 2 + 3, montres: 2 });
  assert.deepEqual(s.d, { points: 3 + 2, montres: 3 });
  assert.deepEqual(Q.BAREME, [3, 2, 1]);
});

test('classement : points, puis le moins montré, puis ordre alphabétique', () => {
  const r = Q.classer({
    zed: { points: 5, montres: 2 }, bob: { points: 5, montres: 3 }, eve: { points: 7, montres: 9 },
    amy: { points: 5, montres: 2 }, nul: { points: 0, montres: 1 }
  });
  assert.deepEqual(r.map(x => x.id), ['eve', 'amy', 'zed', 'bob', 'nul']);
  const r2 = Q.classer({ a: { points: 1, montres: 1 }, b: { points: 1, montres: 1 } },
    c => ({ a: 'zola', b: 'abel' })[c]);
  assert.deepEqual(r2.map(x => x.id), ['b', 'a']);
});

test('ordre des thèmes aléatoire (toutes positions atteintes, sans perte)', () => {
  const themes = Array.from({ length: 10 }, (_, i) => ({ id: 't' + i }));
  const premiers = new Set(), ordres = new Set();
  for (let g = 1; g <= 500; g++) {
    const o = Q.ordreThemes(themes, rng(g));
    assert.deepEqual(o.map(t => t.id).sort(), themes.map(t => t.id).sort());
    premiers.add(o[0].id);
    ordres.add(o.map(t => t.id).join());
  }
  assert.equal(premiers.size, 10, 'chaque thème doit pouvoir être affiché en premier');
  assert.ok(ordres.size > 490, 'ordres trop répétitifs');
  assert.deepEqual(themes.map(t => t.id), Array.from({ length: 10 }, (_, i) => 't' + i), 'liste d’origine modifiée');
  // Sans rng fourni : Math.random, deux tirages diffèrent presque toujours
  const a = Q.ordreThemes(themes).map(t => t.id).join(), b = Q.ordreThemes(themes).map(t => t.id).join();
  const c = Q.ordreThemes(themes).map(t => t.id).join();
  assert.ok(a !== b || b !== c);
});

const page = path.join(racine, 'site/quiz/index.html');
if (existsSync(page)) {
  test('vraie base (site/quiz/index.html) : contraintes de tirage sur les 10 thèmes', () => {
    const html = readFileSync(page, 'utf8');
    const m = html.match(/<script type="application\/json" id="quiz-data">([\s\S]*?)<\/script>/);
    const D = JSON.parse(m[1].replace(/<\\\//g, '</'));
    assert.equal(D.themes.length, 10);
    for (const t of D.themes) {
      const props = D.props.filter(p => p.t === t.id);
      const nCands = new Set(props.flatMap(p => Q.porteursDe(p))).size;
      for (let g = 1; g <= 300; g++) {
        const e = Q.tirerEcran(props, { rng: rng(g), max: 10 });
        assert.ok(e.length <= 10 && e.length >= 3, `${t.id} : ${e.length} propositions`);
        const lim = nCands >= 10 ? 1 : 2;
        for (const [c, k] of Object.entries(comptes(e))) assert.ok(k <= lim, `${t.id} : ${c} x${k}`);
      }
    }
    for (const p of D.props) for (const po of p.p) assert.ok(D.cands[po.c], `candidat inconnu ${po.c}`);
  });
}

console.log(`\n${n} tests réussis`);
