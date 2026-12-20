"""Injecte le bloc « Qui vote pour qui ? » (#qui-vote) dans site/index.html.

Pour chaque tranche d'âge, profession et sexe, une barre coupée en couleurs selon
l'intention de vote au premier tour, entre les marqueurs <!-- BEGIN:qui-vote --> et
<!-- END:qui-vote -->, juste avant Rétro-Sondax (après la bannière du test).

Données : data/electorats.json, saisi à la main depuis les rapports des instituts
(croisements de l'hypothèse principale seulement, voir scripts/principale.py). Un
sondage dont le rapport ne ventile pas l'hypothèse principale n'est pas saisi.

Chaque barre est la moyenne des trois dernières saisies qui publient ce profil, sous
le même libellé (une tranche « 50-59 ans » ne se moyenne qu'avec « 50-59 ans », jamais
avec « 50-64 ans », et on n'additionne jamais deux tranches). Seules comptent les
saisies dont le terrain s'achève au plus FENETRE_JOURS avant la plus récente : on ne
mêle pas des champs de candidats de saisons différentes. Si la plus récente a plus de
PEREMPTION_JOURS, le bloc et ses marqueurs sont retirés (même règle que la sûreté du
choix).

Couleurs et ordre des candidats : ceux de la moyenne Sondax du jour (du premier au
dernier) ; les candidats sous SEUIL_AUTRES dans cette moyenne, ou retirés, sont
regroupés en gris sous « Autres ».
"""

import datetime as dt
import html as html_mod
import json
import pathlib
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
INDEX_PATH = ROOT / "site" / "index.html"
DATA_PATH = ROOT / "data" / "electorats.json"

sys.path.insert(0, str(ROOT / "scripts"))
import surete_choix as sc
from retraits import est_retire

BEGIN_MARKER = "<!-- BEGIN:qui-vote -->"
END_MARKER = "<!-- END:qui-vote -->"
AVANT = "<!-- BEGIN:bloc-retro -->"     # le bloc s'insère juste avant Rétro-Sondax

DIMENSIONS = [("age", "Âge"), ("pcs", "Profession"), ("sexe", "Sexe")]
MAX_SAISIES = 3
FENETRE_JOURS = 45
PEREMPTION_JOURS = 91        # treize semaines : l'enquête Ipsos-CEVIPOF est trimestrielle
SEUIL_AUTRES = 2.5           # en dessous (moyenne Sondax), le candidat va dans « Autres »
SEUIL_NOM = 12               # part de la barre à partir de laquelle on écrit le nom (masqué sur mobile)
SEUIL_CHIFFRE = 6            # … et à partir de laquelle on écrit au moins le chiffre
GRIS_AUTRES = "#B8BEC6"

CSS = """<style>
  #qui-vote .qv-onglets { display: flex; gap: 6px; margin: 0 0 14px; }
  #qui-vote .qv-onglets button { font: 500 14px var(--corps, "IBM Plex Sans", sans-serif); min-height: 40px; padding: 0 16px; border-radius: 20px; border: 1px solid #d9dcd6; background: none; color: var(--texte); cursor: pointer; }
  #qui-vote .qv-onglets button[aria-pressed="true"] { background: var(--bleu-vif, #0A62DC); border-color: var(--bleu-vif, #0A62DC); color: #fff; }
  #qui-vote .qv-phrase { font-size: 14.5px; margin: 0 0 12px; }
  #qui-vote .qv-lignes { display: grid; gap: 7px; }
  #qui-vote .qv-ligne { display: grid; grid-template-columns: minmax(0, 200px) minmax(0, 1fr); gap: 12px; align-items: center; }
  #qui-vote .qv-seg { font-size: 14px; line-height: 1.2; }
  #qui-vote .qv-barre { display: flex; height: 28px; border-radius: 4px; overflow: hidden; }
  #qui-vote .qv-barre span { display: flex; align-items: center; justify-content: center; color: #fff; font-size: 12px; font-weight: 600; white-space: nowrap; overflow: hidden; font-variant-numeric: tabular-nums; }
  #qui-vote .qv-barre b { font-weight: inherit; white-space: pre; }
  #qui-vote .qv-barre .qv-autres { color: #202632; }
  #qui-vote .qv-legende { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 13px; color: var(--gris); margin: 12px 0 0; padding: 0; list-style: none; }
  #qui-vote .qv-legende i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; margin-right: 5px; vertical-align: -1px; }
  #qui-vote .qv-source { font-size: 12px; line-height: 1.5; color: var(--gris); margin: 10px 0 0; }
  @media (max-width: 620px) {
    #qui-vote .qv-ligne { grid-template-columns: 1fr; gap: 3px; }
    #qui-vote .qv-barre b { display: none; }
  }
</style>"""

JS = """<script>
(function () {
  var bloc = document.getElementById('qui-vote');
  bloc.querySelector('.qv-onglets').addEventListener('click', function (e) {
    var b = e.target.closest('button');
    if (!b) return;
    bloc.querySelectorAll('.qv-onglets button').forEach(function (x) {
      x.setAttribute('aria-pressed', x === b ? 'true' : 'false');
    });
    bloc.querySelectorAll('.qv-vue').forEach(function (v) {
      v.hidden = v.getAttribute('data-vue') !== b.getAttribute('data-vue');
    });
  });
})();
</script>"""


def _json(nom):
    return json.loads((ROOT / "data" / nom).read_text(encoding="utf-8"))


def _date(iso):
    return dt.date.fromisoformat(iso)


def charger(chemin=None):
    return json.loads((chemin or DATA_PATH).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def valider(data, sondages, candidats):
    """Lève ValueError au premier problème. Vérifie que chaque saisie porte sur un
    sondage connu, sur son hypothèse principale (mêmes candidats), et que chaque
    profil fait environ 100 %."""
    import principale
    sondages = json.loads(json.dumps(sondages))          # calculer() annote en place
    principale.calculer(sondages, candidats)
    par_id = {s["id"]: s for s in sondages}
    vus = set()
    for s in data["saisies"]:
        sid = s.get("sondage")
        if sid in vus:
            raise ValueError(f"{sid} : saisi deux fois")
        vus.add(sid)
        if sid not in par_id:
            raise ValueError(f"{sid} : sondage absent de data/sondages.json")
        for champ in ("institut", "commanditaires", "terrain_debut", "terrain_fin", "url_rapport"):
            if not s.get(champ):
                raise ValueError(f"{sid} : champ {champ} manquant")
        hp = next((h for h in par_id[sid]["hypotheses"]
                   if h.get("principale") and h.get("tour", 1) == 1), None)
        if hp is None:
            raise ValueError(f"{sid} : pas d'hypothèse principale de 1er tour")
        attendus = set(hp["scores"])
        if not any(d in s for d, _ in DIMENSIONS):
            raise ValueError(f"{sid} : aucun profil saisi")
        for dim, _ in DIMENSIONS:
            for seg, scores in s.get(dim, {}).items():
                inconnus = set(scores) - set(candidats)
                if inconnus:
                    raise ValueError(f"{sid} {dim} {seg} : candidats inconnus {sorted(inconnus)}")
                if set(scores) != attendus:
                    raise ValueError(f"{sid} {dim} {seg} : ce ne sont pas les candidats de "
                                     f"l'hypothèse principale ({sorted(set(scores) ^ attendus)})")
                total = sum(scores.values())
                if not 95 <= total <= 106:
                    raise ValueError(f"{sid} {dim} {seg} : total {total} %, loin de 100")
    return True


# ---------------------------------------------------------------------------
# Calcul
# ---------------------------------------------------------------------------

def retenues(data, aujourdhui=None):
    """Les saisies moyennées (de la plus récente à la plus ancienne), ou [] si la plus
    récente est périmée."""
    aujourdhui = aujourdhui or dt.date.today()
    saisies = sorted(data["saisies"], key=lambda s: s["terrain_fin"], reverse=True)
    if not saisies:
        return []
    derniere = _date(saisies[0]["terrain_fin"])
    if (aujourdhui - derniere).days > PEREMPTION_JOURS:
        return []
    return [s for s in saisies if (derniere - _date(s["terrain_fin"])).days <= FENETRE_JOURS]


def moyennes(saisies, dim):
    """[(profil, {candidat: moyenne}, nb de saisies)] : profils dans l'ordre de la saisie
    la plus récente qui publie cette dimension, chacun moyenné sur les MAX_SAISIES
    dernières saisies qui le publient sous le même libellé."""
    avec = [s for s in saisies if dim in s]
    if not avec:
        return []
    resultat = []
    for seg in avec[0][dim]:
        sources = [s[dim][seg] for s in avec if seg in s[dim]][:MAX_SAISIES]
        cands = {c for sc_ in sources for c in sc_}
        moy = {}
        for c in cands:
            vals = [sc_[c] for sc_ in sources if c in sc_]
            moy[c] = sum(vals) / len(vals)
        resultat.append((seg, moy, len(sources)))
    return resultat


def ordre_candidats(moyenne_sondax, candidats, presents, jour):
    """(affichés dans l'ordre de la moyenne Sondax, regroupés dans « Autres »)."""
    rang = sorted(presents, key=lambda c: (-moyenne_sondax.get(c, 0), candidats[c]["nom"]))
    affiches = [c for c in rang
                if moyenne_sondax.get(c, 0) >= SEUIL_AUTRES and not est_retire(candidats[c], jour)]
    return affiches, [c for c in rang if c not in affiches]


def fmt(x):
    """Entier arrondi au plus proche (0,5 vers le haut), « <1 » sous 1."""
    if x < 1:
        return "&lt;1"
    return str(int(x + 0.5))


# ---------------------------------------------------------------------------
# Phrases
# ---------------------------------------------------------------------------

def _premier(scores, affiches):
    return max(affiches, key=lambda c: (scores.get(c, 0), -affiches.index(c)))


def phrase(dim, lignes, affiches, candidats):
    nom = lambda c: candidats[c]["nom"]
    if dim == "age":
        (s1, sc1, _), (s2, sc2, _) = lignes[0], lignes[-1]
        a, z = _premier(sc1, affiches), _premier(sc2, affiches)
        if a == z:
            return (f"{nom(a)} est en tête chez les {s1} ({fmt(sc1[a])} %) comme chez les "
                    f"{s2} ({fmt(sc2[z])} %).")
        return (f"{nom(a)} est en tête chez les {s1} ({fmt(sc1[a])} %), "
                f"{nom(z)} chez les {s2} ({fmt(sc2[z])} %).")
    if dim == "pcs":
        seg, c, v = max(((s, c, sc_.get(c, 0)) for s, sc_, _ in lignes for c in affiches),
                        key=lambda t: t[2])
        return f"{nom(c)} fait son meilleur score chez les {seg.lower()} ({fmt(v)} %)."
    if dim == "sexe":
        scores = {s: sc_ for s, sc_, _ in lignes}
        h, f = scores.get("Hommes"), scores.get("Femmes")
        if h is None or f is None:
            return ""
        c = max(affiches, key=lambda c: (abs(round(f.get(c, 0)) - round(h.get(c, 0))),
                                         -affiches.index(c)))
        ecart = abs(round(f.get(c, 0)) - round(h.get(c, 0)))
        detail = f"{fmt(h.get(c, 0))} % chez les hommes, {fmt(f.get(c, 0))} % chez les femmes"
        if ecart < 4:
            return f"Hommes et femmes votent presque pareil : le plus gros écart concerne {nom(c)} ({detail})."
        return f"Le plus gros écart entre hommes et femmes concerne {nom(c)} : {detail}."
    return ""


# ---------------------------------------------------------------------------
# HTML
# ---------------------------------------------------------------------------

def _barre(seg, scores, affiches, autres, candidats):
    esc = html_mod.escape
    parts = [(candidats[c]["nom"], scores.get(c, 0), candidats[c]["couleur"], "") for c in affiches]
    reste = sum(scores.get(c, 0) for c in autres)
    if reste > 0:
        parts.append(("Autres", reste, GRIS_AUTRES, ' class="qv-autres"'))
    total = sum(p[1] for p in parts) or 1
    spans = []
    for nom, v, coul, cls in parts:
        if v <= 0:
            continue
        largeur = v / total * 100
        texte = f"<b>{esc(nom)} </b>{fmt(v)}" if largeur >= SEUIL_NOM else fmt(v) if largeur >= SEUIL_CHIFFRE else ""
        spans.append(f'<span{cls} style="width:{largeur:.2f}%;background:{coul}" '
                     f'title="{esc(nom)} {fmt(v).replace("&lt;", "<")} %">{texte}</span>')
    trois = sorted(((candidats[c]["nom"], scores.get(c, 0)) for c in affiches), key=lambda t: -t[1])[:3]
    label = f"{seg} : " + ", ".join(f"{n} {fmt(v).replace('&lt;', 'moins de ')} %" for n, v in trois)
    return (f'<div class="qv-ligne"><span class="qv-seg">{esc(seg)}</span>'
            f'<span class="qv-barre" role="img" aria-label="{esc(label)}">{"".join(spans)}</span></div>')


def ligne_source(saisies):
    from instituts import charger_referentiel
    ref = charger_referentiel()
    esc = html_mod.escape
    morceaux = [f'<a href="{esc(s["url_rapport"])}" rel="noopener" target="_blank">'
                f'{esc(ref[s["institut"]]["nom"])}</a> pour {esc(s["commanditaires"])}, '
                f'{sc.terrain_abrege(s["terrain_debut"], s["terrain_fin"])}' for s in saisies]
    if len(saisies) == 1:
        debut = "Intentions de vote au 1er tour, hypothèse principale. Source : "
    else:
        debut = (f"Moyenne des {len(saisies)} derniers sondages publiant ces croisements, "
                 f"hypothèse principale du 1er tour : ")
    return debut + " ; ".join(morceaux) + ' · <a href="methodologie.html#qui-vote">Méthode</a>'


def generate_bloc(data=None, aujourdhui=None, candidats=None, moyenne_sondax=None):
    """HTML du bloc, ou chaîne vide (rien à montrer, ou dernière saisie périmée)."""
    data = charger() if data is None else data
    candidats = _json("candidats.json") if candidats is None else candidats
    aujourdhui = aujourdhui or dt.date.today()
    saisies = retenues(data, aujourdhui)
    if not saisies:
        return ""
    if moyenne_sondax is None:
        import build_index_premier_tour as bpt
        moyenne_sondax = bpt.derniers_scores(bpt.load_json(bpt.SERIES_PATH))
    vues = [(d, lib, moyennes(saisies, d)) for d, lib in DIMENSIONS]
    vues = [v for v in vues if v[2]]
    if not vues:
        return ""
    presents = {c for _, _, lignes in vues for _, scores, _ in lignes for c in scores}
    affiches, autres = ordre_candidats(moyenne_sondax, candidats, presents, aujourdhui.isoformat())
    if not affiches:
        return ""
    esc = html_mod.escape

    onglets, panneaux = [], []
    for i, (dim, lib, lignes) in enumerate(vues):
        onglets.append(f'<button type="button" data-vue="{dim}" '
                       f'aria-pressed="{"true" if i == 0 else "false"}">{lib}</button>')
        corps = "\n".join("        " + _barre(seg, scores, affiches, autres, candidats)
                          for seg, scores, _ in lignes)
        panneaux.append(
            f'    <div class="qv-vue" data-vue="{dim}"{"" if i == 0 else " hidden"}>\n'
            f'      <p class="qv-phrase">{esc(phrase(dim, lignes, affiches, candidats))}</p>\n'
            f'      <div class="qv-lignes">\n{corps}\n      </div>\n'
            f'    </div>')
    legende = [f'<li><i style="background:{candidats[c]["couleur"]}"></i>{esc(candidats[c]["nom"])}</li>'
               for c in affiches]
    if autres:
        legende.append(f'<li><i style="background:{GRIS_AUTRES}"></i>Autres</li>')

    return (
        f'<div class="bloc" id="qui-vote">\n'
        f'  {CSS}\n'
        f'  <div class="section-label">Électorats</div>\n'
        f'  <h2>Qui vote pour qui ?</h2>\n'
        f'  <div class="qv-onglets" role="group" aria-label="Découper par">{"".join(onglets)}</div>\n'
        + "\n".join(panneaux) + '\n'
        f'  <ul class="qv-legende">{"".join(legende)}</ul>\n'
        f'  <p class="qv-source">{ligne_source(saisies)}</p>\n'
        f'  {JS}\n'
        f'</div>'
    )


def inject(content, bloc):
    """Renvoie `content` avec le bloc inséré, remplacé ou retiré (bloc vide). Retirer
    rend la page strictement identique à celle d'avant l'insertion."""
    present = BEGIN_MARKER in content and END_MARKER in content
    if not bloc:
        if not present:
            return content
        return re.sub(re.escape(BEGIN_MARKER) + r".*?" + re.escape(END_MARKER) + r"\n",
                      "", content, count=1, flags=re.S)
    if present:
        i_begin = content.index(BEGIN_MARKER)
        i_end = content.index(END_MARKER) + len(END_MARKER)
        return content[:i_begin] + BEGIN_MARKER + "\n" + bloc + "\n" + END_MARKER + content[i_end:]
    if AVANT not in content:
        raise ValueError(f"Repère {AVANT} introuvable dans index.html")
    i = content.index(AVANT)
    return content[:i] + BEGIN_MARKER + "\n" + bloc + "\n" + END_MARKER + "\n" + content[i:]


def main():
    data = charger()
    valider(data, _json("sondages.json"), _json("candidats.json"))
    bloc = generate_bloc(data)
    contenu = INDEX_PATH.read_text(encoding="utf-8")
    INDEX_PATH.write_text(inject(contenu, bloc), encoding="utf-8")
    if bloc:
        print(f"Bloc qui-vote injecté : {len(retenues(data))} sondage(s)")
    else:
        print("Bloc qui-vote retiré : aucune saisie récente")


if __name__ == "__main__":
    main()
