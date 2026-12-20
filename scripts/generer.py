#!/usr/bin/env python3
"""Génère une page par candidat : identité, courbe, évolution, électorat, origine des voix."""
import json, math, re, datetime as dt, unicodedata, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from balise_time import time_tag, baliser_dates
from site_template import head_commun, photo_attrs
from pages_second_tour import page_duel, terrain_court, fmt_score
import html as html_mod

HYP_CROIS = "G. Attal, E. Philippe, B. Retailleau, D. Lisnard"
AUJ = dt.date(2026, 9, 19)
ORDRE_PCS = ["Cadres","Prof. intermédiaires","Employés","Ouvriers",
             "Agriculteurs et prof. indépendantes","Retraités CSP+","Retraités CSP-"]
ART = {"Cadres":"les cadres","Prof. intermédiaires":"les professions intermédiaires",
       "Employés":"les employés","Ouvriers":"les ouvriers",
       "Agriculteurs et prof. indépendantes":"les agriculteurs et indépendants",
       "Retraités CSP+":"les retraités aisés","Retraités CSP-":"les retraités modestes"}
JOLI = {"Prof. intermédiaires":"Professions intermédiaires",
        "Agriculteurs et prof. indépendantes":"Agriculteurs, indépendants",
        "Retraités CSP+":"Retraités aisés","Retraités CSP-":"Retraités modestes"}
EXCLUS_2022 = {"Jean Lassalle","Nicolas Dupont-Aignan"}   # lignes non fiables (parser)
MOIS = ['jan','fév','mars','avr','mai','juin','juil','août','sept','oct','nov','déc']

def slugify(s):
    s = ''.join(c for c in unicodedata.normalize('NFD', s) if unicodedata.category(c) != 'Mn')
    return ''.join(c if c.isalnum() else '-' for c in s.lower()).strip('-')

def fr(x, d=1):
    return f"{x:.{d}f}".replace('.', ',')

def age(naissance):
    n = dt.date.fromisoformat(naissance)
    return AUJ.year - n.year - ((AUJ.month, AUJ.day) < (n.month, n.day))

# ---------- graphique ----------
def _svg(serie, bruts, couleur, succession, mobile, nom=""):
    if mobile:
        W, H, MB, MT = 360, 240, 26, 20
        fs, fs_rep, r_pt, r_fin, tr, r_brut, op_brut = 11, 11, 5, 5, 2.5, 2.5, ".35"
        taille = f'height="{H}"'
    else:
        W, H, MB, MT = 1000, 400, 30, 22
        fs, fs_rep, r_pt, r_fin, tr, r_brut, op_brut = 11, 11.5, 6, 6, 3.2, 3, ".25"
        taille = f'height="{H}"'
    xs = [dt.date.fromisoformat(d).toordinal() for d, _ in serie] + \
         [dt.date.fromisoformat(d).toordinal() for d, _ in bruts]
    x0, x1 = min(xs), max(xs)
    ymax = max(max(v for _, v in serie), max(v for _, v in bruts)) * 1.15
    px = lambda o: 6 + (o - x0) / (x1 - x0) * (W - 12)
    py = lambda v: MT + (1 - v / ymax) * (H - MT - MB)
    P = [(px(dt.date.fromisoformat(d).toordinal()), py(v)) for d, v in serie]
    ligne = f"M{P[0][0]:.1f},{P[0][1]:.1f}"
    for i in range(1, len(P)):
        (ax, ay), (bx, by) = P[i-1], P[i]; m = (ax + bx) / 2
        ligne += f" C{m:.1f},{ay:.1f} {m:.1f},{by:.1f} {bx:.1f},{by:.1f}"
    aire = ligne + f" L{P[-1][0]:.1f},{H-MB} L{P[0][0]:.1f},{H-MB} Z"
    pas = 2 if ymax <= 10 else 5 if ymax <= 22 else 10
    reperes = list(range(pas, int(ymax), pas))
    if len(reperes) < 2:
        reperes = list(range(1, int(ymax) + 1))
    grille = "".join(
        f'<line x1="0" y1="{py(v):.1f}" x2="{W}" y2="{py(v):.1f}" stroke="currentColor" opacity=".10"/>'
        f'<text x="6" y="{py(v)-5:.1f}" font-size="{fs}" fill="currentColor" opacity=".45" '
        f'font-family="IBM Plex Mono,monospace">{v}%</text>'
        for v in reperes)
    ticks = []; cur = dt.date.fromordinal(x0).replace(day=1)
    while cur.toordinal() <= x1:
        if cur.toordinal() >= x0:
            ticks.append(cur)
        cur = (cur.replace(day=28) + dt.timedelta(days=8)).replace(day=1)
    if mobile and len(ticks) > 6:
        ticks = [c for i, c in enumerate(ticks) if (len(ticks) - 1 - i) % 2 == 0]
    mois = "".join(f'<text x="{px(c.toordinal()):.1f}" y="{H-8}" text-anchor="middle" '
                   f'font-size="{fs}" fill="currentColor" opacity=".45">{MOIS[c.month-1]}</text>'
                   for c in ticks)
    pts = "".join(f'<circle cx="{px(dt.date.fromisoformat(d).toordinal()):.1f}" cy="{py(v):.1f}" '
                  f'r="{r_brut}" fill="{couleur}" opacity="{op_brut}"/>' for d, v in bruts)
    repere = ""; boite = None
    if succession:
        dsucc, avant, apres = succession
        xo = dt.date.fromisoformat(dsucc).toordinal()
        if x0 <= xo <= x1:
            X = px(xo)
            if mobile:
                l1, l2 = apres, f"remplace {avant}"
                larg = max(len(l1), len(l2)) * 6 + 8
                cote = "start" if X + larg <= W - 4 or X < larg else "end"
            else:
                cote = "end" if X > W * 0.62 else "start"
            dx = -8 if cote == "end" else 8
            if mobile:
                texte = (f'<tspan x="{X+dx:.1f}">{l1}</tspan>'
                         f'<tspan x="{X+dx:.1f}" dy="13">{l2}</tspan>')
            else:
                texte = f'{apres} remplace {avant}'
            if mobile:
                xa = X + dx - larg if cote == "end" else X + dx
                boite = (xa, xa + larg, MT, MT + 13 + 13 + 4)
            repere = (f'<line x1="{X:.1f}" y1="{MT}" x2="{X:.1f}" y2="{H-MB}" '
                      f'stroke="currentColor" stroke-width="1.5" stroke-dasharray="4 4" opacity=".45"/>'
                      f'<text x="{X+dx:.1f}" y="{MT+13}" text-anchor="{cote}" font-size="{fs_rep}" '
                      f'fill="currentColor" opacity=".7">{texte}</text>')
    valeur = ""
    if mobile:
        fx, fy = P[-1]
        ty = fy - 10 if fy - 10 - 12 >= 2 else fy + 20
        if boite and ty - 12 < boite[3] and ty > boite[2] and fx > boite[0] and fx - 44 < boite[1]:
            ty = fy + 20
        valeur = (f'<text x="{fx:.1f}" y="{ty:.1f}" text-anchor="end" font-size="12" '
                  f'font-weight="600" fill="{couleur}" stroke="var(--carte)" stroke-width="3" '
                  f'paint-order="stroke">{fr(serie[-1][1])}&nbsp;%</text>')
    gid = "g" + slugify(couleur) + ("-m" if mobile else "-l")
    return (f'<svg class="chart-{"mobile" if mobile else "large"}" viewBox="0 0 {W} {H}" width="100%" {taille} '
            f'style="color:var(--texte)" role="img" '
            f'aria-label="Évolution de {html_mod.escape(nom, quote=True)} dans les sondages">'
            f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0%" stop-color="{couleur}" stop-opacity=".28"/>'
            f'<stop offset="100%" stop-color="{couleur}" stop-opacity="0"/></linearGradient></defs>'
            f'{grille}{mois}<path d="{aire}" fill="url(#{gid})"/>{pts}{repere}'
            f'<path d="{ligne}" fill="none" stroke="{couleur}" stroke-width="{tr}" stroke-linecap="round"/>'
            f'<circle cx="{P[-1][0]:.1f}" cy="{P[-1][1]:.1f}" r="{r_fin}" fill="{couleur}" '
            f'stroke="var(--carte)" stroke-width="2.5"/>{valeur}</svg>')

CSS_CHART = ("<style>.chart-large,.chart-mobile{display:block}.chart-large{height:auto}"
             ".chart-mobile{display:none}"
             "@media (max-width:599.98px){.chart-large{display:none}.chart-mobile{display:block}}</style>")

def svg(serie, bruts, couleur, succession=None, nom=""):
    return (CSS_CHART + _svg(serie, bruts, couleur, succession, False, nom) +
            _svg(serie, bruts, couleur, succession, True, nom))

# ---------- textes ----------
MOIS_LONG = ['janvier','février','mars','avril','mai','juin','juillet','août',
             'septembre','octobre','novembre','décembre']

def rang_mot(n, f=False):
    m = {1:"premier",2:"deuxième",3:"troisième",4:"quatrième",5:"cinquième",
         6:"sixième",7:"septième",8:"huitième",9:"neuvième",10:"dixième",
         11:"onzième",12:"douzième"}.get(n, f"{n}e")
    return "première" if (f and n == 1) else m

def texte_evolution(nom, serie, n_sondages, rangs, ecart_devant, genre="m", succession=None):
    F = (genre == "f")
    IL = "Elle" if F else "Il"
    cur = serie[-1][1]
    d0 = dt.date.fromisoformat(serie[-1][0])
    ref = [v for d, v in serie if dt.date.fromisoformat(d) <= d0 - dt.timedelta(days=91)]
    mx = max(serie, key=lambda x: x[1]); mn = min(serie, key=lambda x: x[1])
    r = [x[1] for x in rangs]
    p = []
    if r:
        actuel = r[-1]
        depuis = dt.date.fromisoformat(rangs[0][0])
        quand = time_tag(depuis.isoformat()[:7], f"{MOIS_LONG[depuis.month-1]} {depuis.year}")
        art = "la" if F else "le"
        if len(set(r)) == 1 and actuel == 1:
            p.append(f"{nom} arrive <b>en tête</b> du premier tour dans tous les sondages "
                     f"depuis que son nom y est testé, en {quand}.")
        elif len(set(r)) == 1:
            p.append(f"{nom} est <b>{rang_mot(actuel, F)}</b> des intentions de vote au premier tour, "
                     f"rang {'qu-elle' if F else 'qu-il'} occupe sans discontinuer depuis {quand}."
                     .replace("qu-elle", "qu'elle").replace("qu-il", "qu'il"))
        else:
            p.append(f"{nom} est <b>{rang_mot(actuel, F)}</b> des intentions de vote au premier tour. "
                     f"Depuis {quand}, {'elle' if F else 'il'} a occupé le "
                     f"{rang_mot(min(r))} comme le {rang_mot(max(r))} rang.")
        if ecart_devant:
            devant, ecart = ecart_devant
            p.append(f"{IL} compte {fr(ecart)} point{'s' if ecart >= 2 else ''} de retard sur {devant}.")
    p.append(f"{IL} est mesuré{'e' if F else ''} à <b>{fr(cur)}&nbsp;%</b>, moyenne pondérée de "
             f"{n_sondages} sondages sur les trente derniers jours.")
    if ref:
        e = cur - ref[-1]
        if abs(e) < 0.7:
            p.append(f"Son niveau n'a pratiquement pas bougé depuis trois mois ({fr(ref[-1])}&nbsp;%).")
        else:
            p.append(f"{IL} a {'gagné' if e > 0 else 'perdu'} {fr(abs(e))} "
                     f"point{'s' if abs(e) >= 2 else ''} en trois mois (contre {fr(ref[-1])}&nbsp;%).")
    if mx[1] - mn[1] >= 1.5:
        p.append(f"Sur l'ensemble de la période mesurée, {'elle' if F else 'il'} oscille entre "
                 f"{fr(mn[1])} et {fr(mx[1])}&nbsp;%.")
    if succession:
        dsucc, avant, apres = succession
        d = dt.date.fromisoformat(dsucc)
        p.append(f"La courbe couvre la candidature de son parti : jusqu'au "
                 f"{time_tag(dsucc, f'{d.day} {MOIS_LONG[d.month-1]} {d.year}')}, les instituts testaient {avant}, "
                 f"que {apres} a remplacé. Les deux n'ont jamais été proposés ensemble.")
    return " ".join(p)

def nat_txt(v):
    return fr(v, 0) if float(v).is_integer() else fr(v, 1)

def texte_electorat(nom, national, pcs, sexe, ages, genre="m"):
    if not pcs: return None
    hi = max(pcs.items(), key=lambda x: x[1]); lo = min(pcs.items(), key=lambda x: x[1])
    ecarts = [abs(v - national) for v in pcs.values()]
    if max(ecarts) < 3:
        t = (f"Le profil de l'électorat de {nom} est remarquablement uniforme : aucune catégorie "
             f"socioprofessionnelle ne s'écarte de plus de trois points de son score d'ensemble "
             f"de {nat_txt(national)}&nbsp;%.")
    else:
        t = (f"Son électorat est d'abord social : <b>{fr(hi[1], 0)}&nbsp;%</b> chez "
             f"{ART.get(hi[0], hi[0].lower())}, contre <b>{fr(lo[1], 0)}&nbsp;%</b> chez "
             f"{ART.get(lo[0], lo[0].lower())}, pour un score d'ensemble de {nat_txt(national)}&nbsp;%.")
    if ages:
        jeune = ages.get("18-24 ans"); vieux = ages.get("70 ans et plus")
        if jeune is not None and vieux is not None and abs(jeune - vieux) >= 3:
            sens = "plus jeune" if jeune > vieux else "plus âgé"
            t += (f" L'âge {'la' if genre=='f' else 'le'} distingue nettement : {fr(jeune, 0)}&nbsp;% chez les 18-24 ans contre "
                  f"{fr(vieux, 0)}&nbsp;% chez les 70 ans et plus, soit un électorat sensiblement {sens} "
                  f"que la moyenne des Français.")
    if sexe and abs(sexe.get("Hommes", 0) - sexe.get("Femmes", 0)) >= 3:
        h, f = sexe["Hommes"], sexe["Femmes"]
        t += (f" L'écart entre hommes et femmes est marqué : {fr(h, 0)}&nbsp;% contre {fr(f, 0)}&nbsp;%.")
    elif sexe:
        t += f" Le sexe ne {'la' if genre=='f' else 'le'} distingue presque pas."
    return t


# ---------- second tour ----------
REFERENTIEL = json.load(
    open(os.path.join(os.path.dirname(__file__), "..", "data", "candidats.json"), encoding="utf-8"))
COULEURS = {cid: c.get("couleur", "#9AA2AC") for cid, c in REFERENTIEL.items()}


def bandeau_retrait(slug, fiche):
    """Encadré en tête de page d'un candidat qui a retiré sa candidature
    (`retire_le`, `rallie_a` dans candidats.json). Vide sinon."""
    c = REFERENTIEL.get(slug, {})
    d = c.get("retire_le")
    if not d:
        return ""
    jour = dt.date.fromisoformat(d)
    quand = time_tag(d, f"{jour.day}{'er' if jour.day == 1 else ''} {MOIS_LONG[jour.month-1]} {jour.year}")
    F = fiche.get("genre", "m") == "f"
    texte = f"A retiré sa candidature le {quand}"
    allie = REFERENTIEL.get(c.get("rallie_a") or "", {})
    if allie:
        nom_allie = f"{allie.get('prenom', '')} {allie['nom']}".strip()
        lien = f'<a href="{c["rallie_a"]}.html">{nom_allie}</a>'
        texte += f" et soutient {lien}"
    texte += (f". Les sondages ci-dessous {'la' if F else 'le'} testaient avant ce retrait ; "
              "sa courbe s'arrête à cette date.")
    return f'<p class="retrait"><b>Candidature retirée.</b> {texte}</p>'


def carte_duel(slug, adv, moi, lui, noms, detail, page):
    """Carte d'un duel, comme sur l'accueil : vainqueur à gauche, barre aux couleurs
    des deux candidats (repère à 50 %), détail des mesures dessous. La carte
    renvoie vers la page du duel quand elle existe."""
    a, sa, b, sb = (slug, moi, adv, lui) if moi >= lui else (adv, lui, slug, moi)
    total = (sa + sb) or 1
    la = round(100 * sa / total, 1)
    contenu = (f'<span class="t2-noms"><span>{noms.get(a, a)} <b>{fr(sa,0)}\u00a0%</b></span>'
               f'<span><b>{fr(sb,0)}\u00a0%</b> {noms.get(b, b)}</span></span>'
               f'<span class="t2-barre" aria-hidden="true">'
               f'<span style="width:{la}%;background:{COULEURS.get(a, "#9AA2AC")}"></span>'
               f'<span style="width:{round(100 - la, 1)}%;background:{COULEURS.get(b, "#9AA2AC")}"></span></span>'
               f'<span class="t2-meta">{detail}</span>')
    if page:
        return f'<a class="t2-carte" href="/second-tour/{page}.html">{contenu}</a>'
    return f'<div class="t2-carte">{contenu}</div>'


def lien_adv(slug, noms, pages):
    n = noms.get(slug, slug)
    return f'<a href="/{slug}.html">{n}</a>' if pages and slug in pages else f'<b>{n}</b>'

def duels_du_candidat(slug, duels):
    """[(adversaire, mesures)] des duels du candidat, les plus mesurés d'abord.
    Source unique du bloc second tour de la page et de sa FAQ."""
    mes = []
    for cle, v in duels.items():
        a, b = cle.split("|")
        if slug not in (a, b): continue
        adv = b if slug == a else a
        mes.append((adv, v))
    mes.sort(key=lambda x: -len(x[1]))
    return mes

def bloc_second_tour(slug, nom, duels, noms, genre="m", pages=None):
    mes = duels_du_candidat(slug, duels)
    if not mes: return "", ""
    F = (genre == "f")
    lignes = ""
    gagne, perd = [], []
    for adv, v in mes:
        der = v[-1]
        moi, lui = der["s"][slug], der["s"][adv]
        (gagne if moi > lui else perd).append(noms.get(adv, adv))
        detail = ""
        if len(v) >= 5:
            xs = [x["s"][slug] for x in v]
            detail = (f"{len(v)} mesures depuis "
                      f"{time_tag(v[0]['d'][:7], dt.date.fromisoformat(v[0]['d']).strftime('%m/%Y'))}, "
                      f"entre {fr(min(xs),0)} et {fr(max(xs),0)} %")
        else:
            detail = f"{len(v)} mesure{'s' if len(v) > 1 else ''} seulement"
        page = page_duel(slug, adv)
        lignes += carte_duel(slug, adv, moi, lui, noms, detail, page)
    if gagne and not perd:
        intro = (f"{nom} l'emporte dans {'tous les duels' if len(gagne) > 1 else 'le seul duel'} "
                 f"de second tour {'testés' if len(gagne) > 1 else 'testé'} par les instituts.")
    elif perd and not gagne:
        intro = (f"{nom} est {'battue' if F else 'battu'} dans "
                 f"{'tous les duels de second tour testés' if len(perd) > 1 else 'le seul duel de second tour testé'} "
                 f"par les instituts, face à {', '.join(perd)}.")
    else:
        intro = (f"{nom} l'emporte face à {', '.join(gagne)}, mais est "
                 f"{'battue' if F else 'battu'} par {', '.join(perd)}.")
    if all(len(v) < 5 for _, v in mes):
        intro += (" Attention : trop peu de mesures pour parler de tendance, ces chiffres sont "
                  "des relevés ponctuels.")
    corps = (f'<section class="carte"><div class="pad">'
             f'<div class="label">Second tour</div><h2>{nom} au second tour</h2>'
             f'<div class="sous">Dernière mesure de chaque duel testé</div>'
             f'<div class="txt"><p>{intro}</p></div><div class="t2-cartes">{lignes}</div></div></section>')
    return corps, intro

# ---------- barres ----------
# Tranches d'âge regroupées quand la source en donne plus de cinq : moyenne
# pondérée par la population de chaque tranche (Insee, 1er janvier 2025, en millions).
AGES_MAX = 5
REGROUPEMENT_AGES = {"18-24 ans": ("18-34 ans", 5.6), "25-34 ans": ("18-34 ans", 7.8)}

def ages_affiches(ages):
    if len(ages) <= AGES_MAX:
        return list(ages.items())
    groupes = {}
    for lab, v in ages.items():
        g, poids = REGROUPEMENT_AGES.get(lab, (lab, 1))
        groupes.setdefault(g, []).append((v, poids))
    return [(g, sum(v * w for v, w in vs) / sum(w for _, w in vs)) for g, vs in groupes.items()]

def barres_mini(titre, rows, national, amp):
    lignes = ""
    for lab, v in rows:
        e = v - national; w = abs(e) / amp * 48
        cote = f"left:50%;width:{w:.1f}%" if e > 0 else f"right:50%;width:{w:.1f}%"
        cls = "pos" if e > 0 else "neg"
        # Score strictement égal à la référence : petit trait neutre au centre
        marque = ('<span class="egal"></span>' if v == national
                  else f'<span class="barre {cls}" style="{cote}"></span>')
        lignes += (f'<div class="lab">{JOLI.get(lab, lab)}</div>'
                   f'<div class="piste">{marque}</div>'
                   f'<div class="val">{fr(v,0)}&nbsp;%</div>')
    return f'<div class="mini"><h3>{titre}</h3><div class="mini-lignes">{lignes}</div></div>'

def graphiques_electorat(dims, national):
    dims = [(t, rows) for t, rows in dims if rows]
    amp = max([4] + [abs(v - national) for _, rows in dims for _, v in rows])
    return (f'<div class="minis-titre">Écart à son score dans ce sondage ({nat_txt(national)}&nbsp;%)&nbsp;: '
            f'en bleu au-dessus, en rouge en dessous</div>'
            f'<div class="minis">{"".join(barres_mini(t, rows, national, amp) for t, rows in dims)}</div>')

def barres_simple(rows):
    mx = max(v for _, v in rows) or 1
    return "".join(f'<div class="ligne s"><div class="lab">{lab}</div>'
                   f'<div class="piste"><span class="barre pos" style="left:0;width:{v/mx*100:.1f}%"></span></div>'
                   f'<div class="val">{fr(v,0)}&nbsp;%</div></div>' for lab, v in rows)

CSS = open(os.path.join(os.path.dirname(__file__), "style-candidat.css")).read()
PHOTOS = {}      # slug -> data-URI ou chemin, injecté par le script appelant
CREDITS = {}     # slug -> {"auteur":..., "licence":..., "page":...}

def portrait_html(slug, nom, fiche):
    src = PHOTOS.get(slug)
    if not src:
        ini = ''.join(w[0] for w in nom.split()[:2]).upper()
        return f'<div class="portrait" aria-hidden="true">{ini}</div>'
    attrs = f'src="{src}"' if src.startswith("data:") else photo_attrs(src, 104)
    return f'<img class="portrait" {attrs} alt="{nom}" width="104" height="104" loading="lazy">'

def credit_html(slug):
    c = CREDITS.get(slug)
    if not c: return ""
    if not c.get("page"):
        return '<div class="credit">Portrait : photo de presse, auteur non identifié</div>'
    a = f'<a href="{c["page"]}" rel="nofollow">{c["licence"]}</a>'
    return f'<div class="credit">Portrait : {c["auteur"]} — {a}, via Wikimedia Commons</div>'

def liens_autres(slug, noms):
    return " · ".join(f'<a href="/{s}.html">{n}</a>'
                      for s, n in noms.items() if s != slug)

def phrase_dernier_sondage(dernier):
    """« Dernier sondage : Ifop, 25–29 septembre 2026, 32 % au premier tour. »
    `dernier` = (institut, terrain_debut, terrain_fin, score) ; chaîne vide s'il manque."""
    if not dernier:
        return ""
    institut, debut, fin, score = dernier
    return (f'<p class="dernier-sondage">Dernier sondage&nbsp;: {html_mod.escape(institut)}, '
            f'{terrain_court(debut, fin)}, {fmt_score(score)} au premier tour.</p>')

def descriptions_meta(nom, dernier):
    """(meta description, og:description), échappées pour un attribut HTML.
    Texte brut tiré du dernier sondage ; descriptions génériques s'il manque."""
    if not dernier:
        return (f"Sondage {nom} pour la présidentielle 2027 : intention de vote {nom} au premier "
                f"tour, évolution, duels de second tour et électorat.",
                f"Intentions de vote, second tour et électorat de {nom}.")
    institut, debut, fin, score = dernier
    terrain = re.sub(r"<[^>]+>", "", terrain_court(debut, fin)).replace("\u2013", "-")
    sc = fmt_score(score).replace("\u00a0", " ")
    desc = (f"Sondage {nom} présidentielle 2027 : {sc} au premier tour selon le dernier sondage "
            f"{institut} ({terrain}). Évolution des intentions de vote, duels de second tour et électorat.")
    og = (f"{nom} : {sc} au premier tour (dernier sondage {institut}, {terrain}). "
          f"Intentions de vote, second tour et électorat.")
    return html_mod.escape(desc, quote=True), html_mod.escape(og, quote=True)

# Mêmes abréviations que le bloc « Dernier sondage » de l'accueil (MOIS_ABBREV)
MOIS_COURTS_TITRE = ['janv.', 'fév.', 'mars', 'avr.', 'mai', 'juin', 'juil.', 'août',
                     'sept.', 'oct.', 'nov.', 'déc.']
TITRE_MAX = 60   # Google coupe vers 60 caractères (même règle que le titre de l'accueil)


def titre_page(slug, nom, dernier):
    """<title> d'une page candidat, texte brut. Avec un dernier sondage, le score
    et sa source y figurent, pour que le résultat Google dise d'emblée « combien »
    (comme le titre de l'accueil) : on garde le premier gabarit qui tient en
    TITRE_MAX, de « Sondage X 2027 : 17 % (dernier sondage Ifop, 30 nov.) » à
    « Sondage X 2027 : 17 % ». Sans sondage, candidat retiré ou en veille
    électorale (loi de 1977) : l'ancien titre sans chiffre, suffixé « — sondax.fr »."""
    import veille
    sans_chiffre = f"{nom} : sondages présidentielle 2027 — sondax.fr"
    if not dernier or REFERENTIEL.get(slug, {}).get("retire_le") or veille.en_veille():
        return sans_chiffre
    institut, _, fin, score = dernier
    jour = dt.date.fromisoformat(fin)
    date = f"{jour.day}{'er' if jour.day == 1 else ''} {MOIS_COURTS_TITRE[jour.month - 1]}"
    tete = f"Sondage {nom} 2027 : {fmt_score(score).replace(chr(160), ' ')}"
    essais = [f"{tete} (dernier sondage {institut}, {date})", f"{tete} ({institut}, {date})",
              f"{tete} ({date})", tete]
    return next((t for t in essais if len(t) <= TITRE_MAX), essais[-1])


def page(slug, fiche, serie, bruts, n_sondages, crois, base, rangs, ecart_devant,
         duels=None, noms=None, pages=None, succession=None, derniers="", dernier=None,
         faq="", recents="", surete=""):
    nom = fiche["nom"]; coul = fiche["couleur"]
    pcs = {k: v[slug] for k, v in crois.get("pcs", {}).items()
           if slug in v and k in ORDRE_PCS}
    sexe = {k: v[slug] for k, v in crois.get("sexe", {}).items() if slug in v}
    ages = {k: v[slug] for k, v in crois.get("age", {}).items() if slug in v}
    nat = crois.get("_national", {}).get(slug)
    rep = [(k, v[slug]) for k, v in crois.get("vote-2022", {}).items()
           if slug in v and k not in EXCLUS_2022]
    rep.sort(key=lambda x: -x[1]); rep = [r for r in rep if r[1] >= 1][:10]

    blocs = []
    bloc2t, _ = bloc_second_tour(slug, nom, duels or {}, noms or {}, fiche.get("genre","m"), pages)
    if bloc2t: blocs.append(bloc2t)
    if recents: blocs.append(recents)
    if (pcs or sexe or ages) and nat is not None:
        rows_pcs = sorted(((k, pcs[k]) for k in ORDRE_PCS if k in pcs), key=lambda x: -x[1])
        rows_sexe = [(k, sexe[k]) for k in ("Hommes", "Femmes") if k in sexe]
        texte = texte_electorat(nom, nat, pcs, sexe, ages, fiche.get("genre","m"))
        blocs.append(f'''<section class="carte"><div class="pad">
  <div class="label">Électorat</div><h2>Qui vote pour {nom}&nbsp;?</h2>
  {f'<div class="txt"><p>{texte}</p></div>' if texte else ''}
  {surete}
  {graphiques_electorat([("Sexe", rows_sexe), ("Âge", ages_affiches(ages)), ("Profession", rows_pcs)], nat)}
</div></section>''')
    if rep:
        blocs.append(f'''<section class="carte"><div class="pad">
  <div class="label">Origine des voix</div><h2>D'où vient son électorat</h2>
  <div class="sous">Part de chaque électorat de 2022 qui voterait {nom} aujourd'hui</div>
  {barres_simple(rep)}
</div></section>''')

    bio = "".join(f"<li>{baliser_dates(x)}</li>" for x in fiche["bio"])
    meta_desc, og_desc = descriptions_meta(nom, dernier)
    titre = titre_page(slug, nom, dernier)
    return f'''<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html_mod.escape(titre)}</title>
<meta name="description" content="{meta_desc}">
<link rel="canonical" href="https://sondax.fr/{slug}.html">
<meta property="og:title" content="{html_mod.escape(titre.removesuffix(' — sondax.fr'), quote=True)}">
<meta property="og:description" content="{og_desc}">
<meta property="og:type" content="article">
{head_commun()}
<style>{CSS.replace("__COULEUR__", coul)}</style><script type="application/ld+json">{{
"@context":"https://schema.org","@type":"Person","name":"{nom}",
"affiliation":{{"@type":"Organization","name":"{fiche['parti']}"}},
"subjectOf":{{"@type":"WebPage","name":"Sondages {nom} — présidentielle 2027",
"url":"https://sondax.fr/{slug}.html"}}}}</script>
</head><body><div class="page-candidat"><main>
<div class="fil"><a href="/">Sondax</a> › Candidats › {nom}</div>
<section class="carte hero"><div class="pad">
  {portrait_html(slug, nom, fiche)}
  <div class="ident"><span class="parti">{fiche["parti"]}</span><h1>{nom.replace(' ','&nbsp;',1)}<span class="h1-suite">Sondages présidentielle 2027</span></h1>
  <div class="statut">{age(fiche["naissance"])} ans</div></div>
</div>{bandeau_retrait(slug, fiche)}<ul class="bio">{bio}</ul></section>
<section class="carte">
  <div class="pad" style="padding-bottom:12px"><div class="label">Tendance</div>
  <h2>Sondage {nom} : évolution de l'intention de vote</h2>
  <div class="sous">Moyenne pondérée sur 30 jours · premier tour · hypothèse principale de chaque sondage</div>
  {phrase_dernier_sondage(dernier)}</div>
  <div class="chart">{svg(serie, bruts, coul, succession, nom)}</div>
  <div class="txt" style="padding-bottom:26px"><p>{texte_evolution(nom, serie, n_sondages, rangs, ecart_devant, fiche.get("genre","m"), succession)}</p></div>
  {derniers}
</section>
{''.join(blocs)}
<nav class="autres"><span>Autres candidats :</span> {liens_autres(slug, pages or {})}</nav>
{faq}
<footer><p>Sondages issus de la page Wikipédia « Liste de sondages sur l'élection présidentielle
française de 2027 », sous licence CC BY-SA. Croisements issus de la notice déposée par Ipsos bva
auprès de la commission des sondages.</p>
<p>Les effectifs par catégorie n'étant pas publiés, aucune marge d'erreur par sous-groupe ne peut
être calculée.</p>
{credit_html(slug)}</footer></main></div></body></html>'''
