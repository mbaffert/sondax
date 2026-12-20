"""Validation des données collectées (spec §8).

Trois contrôles, tous bloquants :
1. Somme des scores par hypothèse (vote blanc compris, s'il est proposé) dans
   [95, 105] (T1) ou [99, 101] (T2).
2. Tous les candidats existent dans candidats.json.
3. Aucun sondage n'a disparu du fichier par rapport au run précédent : le
   nombre total (retirés compris) n'a pas diminué et tous les `id` précédents
   sont encore là. La collecte fusionne et ne supprime jamais, donc une baisse
   signale un bug de fusion ; un retrait volontaire passe par le champ `retire`.

Produit data/derived/revue.html listant les sondages ajoutés ou modifiés, ainsi
que les signalements non bloquants (commanditaires non reconnus, instituts absents
de data/instituts.json).
"""

import json, re, sys, pathlib, subprocess, datetime, urllib.request
from sondages_io import actifs


def fmt_date(iso):
    """'2026-09-03' → '03/09/2026'"""
    y, m, d = iso.split("-")
    return f"{d}/{m}/{y}"

ROOT = pathlib.Path(__file__).resolve().parent.parent
CANDIDATS_PATH = ROOT / "data" / "candidats.json"
SONDAGES_PATH = ROOT / "data" / "sondages.json"
REVUE_PATH = ROOT / "data" / "derived" / "revue.html"
REVUE_MD_PATH = ROOT / "data" / "derived" / "revue.md"


def load_previous_sondages():
    """Charge sondages.json depuis le dernier commit git (HEAD)."""
    try:
        raw = subprocess.check_output(
            ["git", "show", "HEAD:data/sondages.json"],
            cwd=ROOT, stderr=subprocess.DEVNULL
        )
        return json.loads(raw)
    except (subprocess.CalledProcessError, FileNotFoundError):
        return []


def somme_hypothese(h):
    """Total d'une hypothèse : candidats + vote blanc quand l'institut le propose
    comme une option de réponse (champ `vote_blanc`)."""
    return sum(h["scores"].values()) + (h.get("vote_blanc") or 0)


def validate(sondages, candidats):
    """Exécute les trois contrôles. Retourne (ok, erreurs)."""
    errors = []
    candidat_ids = set(candidats.keys())

    # Contrôle 1 : sommes des scores
    for s in sondages:
        for i, h in enumerate(s["hypotheses"]):
            total = somme_hypothese(h)
            lo, hi = (95, 105) if h["tour"] == 1 else (99, 101)
            if not lo <= total <= hi:
                errors.append(
                    f"[somme] {s['id']} hypothèse {i+1} T{h['tour']} : "
                    f"somme={total:.1f} hors [{lo}, {hi}]"
                )

    # Contrôle 2 : candidats connus
    unknown = set()
    for s in sondages:
        for h in s["hypotheses"]:
            for cid in h["scores"]:
                if cid not in candidat_ids:
                    unknown.add(cid)
    if unknown:
        errors.append(f"[candidats] inconnus du référentiel : {sorted(unknown)}")

    # Contrôle 3 : aucun sondage ne disparaît (la collecte fusionne, ne supprime pas)
    previous = load_previous_sondages()
    if previous and len(sondages) < len(previous):
        errors.append(
            f"[régression] {len(sondages)} sondages contre {len(previous)} au run précédent : "
            f"la collecte ne doit jamais supprimer (bug de fusion ?), "
            f"un retrait volontaire passe par le champ `retire`"
        )
    disparus = sorted({s["id"] for s in previous} - {s["id"] for s in sondages})
    if disparus:
        errors.append(f"[régression] sondages disparus du fichier : {disparus}")

    return len(errors) == 0, errors


def diff_sondages(sondages, previous):
    """Identifie les sondages ajoutés ou modifiés par rapport au run précédent."""
    prev_by_id = {s["id"]: s for s in previous}
    added, modified = [], []
    for s in sondages:
        if s["id"] not in prev_by_id:
            added.append(s)
        elif s != prev_by_id[s["id"]]:
            modified.append(s)
    return added, modified


def _somme_class(total, tour):
    """Classe CSS pour la colonne Somme selon l'écart à 100."""
    lo, hi = (95, 105) if tour == 1 else (99, 101)
    if not lo <= total <= hi:
        return "somme-rouge"
    warn_lo, warn_hi = (98, 102) if tour == 1 else (99.5, 100.5)
    if total < warn_lo or total > warn_hi:
        return "somme-orange"
    return ""


def alertes_instituts(sondages):
    """Signalements non bloquants : commanditaires non reconnus, instituts
    absents de data/instituts.json. Retourne une liste de (sondage, motif)."""
    from instituts import calculer_commanditaires
    alertes = []
    extraction = calculer_commanditaires(sondages)
    for s in sondages:
        r = extraction[s["id"]]
        if r["statut"] == "non_reconnu":
            alertes.append((s, f"commanditaire non reconnu : <code>{r['slug']}</code> "
                               "(à ajouter dans data/commanditaires.json)"))
        elif r["statut"] == "institut_inconnu":
            alertes.append((s, "institut absent de data/instituts.json"))
    return alertes


def generate_revue(sondages, candidats, added, modified, poly_warnings=None,
                   alertes_inst=None):
    """Génère data/derived/revue.html."""
    now = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")

    blocks = []
    for label, group in [("Ajouté", added), ("Modifié", modified)]:
        for s in group:
            ech = int(s["echantillon"]) if s.get("echantillon") else "—"
            source = ""
            if s.get("url_source"):
                source = f'<a href="{s["url_source"]}">notice</a>'

            nhyp = len(s["hypotheses"])
            blocks.append(
                f'<tr class="sondage-header">'
                f'<td rowspan="{nhyp + 1}">{label}</td>'
                f"<td colspan=\"4\"><strong>{s['institut']}</strong> — "
                f"{fmt_date(s['terrain_fin'])} — "
                f"n = {ech} — {source}</td>"
                f"</tr>"
            )
            for i, h in enumerate(s["hypotheses"]):
                total = somme_hypothese(h)
                cls = _somme_class(total, h["tour"])
                td_cls = f' class="{cls}"' if cls else ""
                blocks.append(
                    f"<tr>"
                    f"<td>T{h['tour']} hyp.{i+1}</td>"
                    f"<td>{len(h['scores'])} candidats</td>"
                    f"<td{td_cls}>{total:.1f}</td>"
                    f"<td>{', '.join(sorted(h['scores'].keys()))}</td>"
                    f"</tr>"
                )

    # Bloc avertissements Polymarket
    poly_block = ""
    if poly_warnings:
        rows = "".join(f"<tr><td>{w}</td></tr>" for w in poly_warnings)
        poly_block = (
            '<h2>Polymarket — P(victoire) &gt; P(second tour)</h2>'
            '<p class="meta">Non bloquant — inefficience de marché probable</p>'
            f'<table><tr><th>Avertissement</th></tr>{rows}</table>'
        )

    # Bloc commanditaires et instituts (non bloquant)
    inst_block = ""
    if alertes_inst:
        rows = "".join(
            f'<tr><td>{s["id"]}</td><td>{motif}</td>'
            f'<td><a href="{s.get("url_source", "")}">notice</a></td></tr>'
            for s, motif in alertes_inst
        )
        inst_block = (
            '<h2>Instituts et commanditaires</h2>'
            '<p class="meta">Non bloquant — le commanditaire n\u2019est pas affiché sur le site</p>'
            f'<table><tr><th>Sondage</th><th>Signalement</th><th>Source</th></tr>{rows}</table>'
        )

    if not blocks and not poly_block and not inst_block:
        print("Rien de neuf, pas de page de revue.")
        return

    html = f"""<!DOCTYPE html>
<html lang="fr">
<head>
<meta charset="utf-8">
<title>Sondax — revue du {now}</title>
<style>
  body {{ font-family: system-ui, sans-serif; margin: 2em; }}
  table {{ border-collapse: collapse; width: 100%; }}
  th, td {{ border: 1px solid #ccc; padding: 0.4em 0.6em; text-align: left; font-size: 0.9em; }}
  th {{ background: #f5f5f5; }}
  tr.sondage-header td {{ background: #f9f9f9; }}
  .somme-orange {{ background: #fff3cd; font-weight: bold; }}
  .somme-rouge {{ background: #f8d7da; font-weight: bold; }}
  .meta {{ color: #666; margin-bottom: 1em; }}
  a {{ color: #0066cc; }}
</style>
</head>
<body>
<h1>Revue de collecte</h1>
<p class="meta">{now} — {len(added)} ajouté(s), {len(modified)} modifié(s)</p>
<table>
<tr>
  <th>Statut</th><th>Hypothèse</th><th>Candidats</th>
  <th>Somme</th><th>Détail</th>
</tr>
{"".join(blocks)}
</table>
{poly_block}
{inst_block}
</body>
</html>
"""
    REVUE_PATH.parent.mkdir(parents=True, exist_ok=True)
    REVUE_PATH.write_text(html, encoding="utf-8")
    print(f"Page de revue : {REVUE_PATH}")

    # Markdown pour le corps de la PR
    md = generate_revue_markdown(added, modified)
    REVUE_MD_PATH.write_text(md, encoding="utf-8")
    print(f"Revue markdown : {REVUE_MD_PATH}")


def _somme_flag(total, tour):
    """Marqueur pour le markdown : ⚠️ si orange, 🔴 si rouge."""
    lo, hi = (95, 105) if tour == 1 else (99, 101)
    if not lo <= total <= hi:
        return " **HORS BORNES**"
    warn_lo, warn_hi = (98, 102) if tour == 1 else (99.5, 100.5)
    if total < warn_lo or total > warn_hi:
        return " ⚠"
    return ""


def generate_revue_markdown(added, modified):
    """Génère le résumé markdown de la revue pour le corps de la PR."""
    lines = ["## Revue de collecte\n"]

    for label, group in [("Ajouté", added), ("Modifié", modified)]:
        if not group:
            continue
        lines.append(f"### {label}s ({len(group)})\n")
        lines.append("| Institut | Date | Éch. | Hyp. | Cands | Somme |")
        lines.append("|----------|------|------|------|-------|-------|")
        for s in group:
            ech = str(int(s["echantillon"])) if s.get("echantillon") else "—"
            date = fmt_date(s["terrain_fin"])
            for i, h in enumerate(s["hypotheses"]):
                total = somme_hypothese(h)
                flag = _somme_flag(total, h["tour"])
                inst = s["institut"] if i == 0 else ""
                d = date if i == 0 else ""
                e = ech if i == 0 else ""
                lines.append(
                    f"| {inst} | {d} | {e} | T{h['tour']} hyp.{i+1} "
                    f"| {len(h['scores'])} | {total:.1f}{flag} |"
                )
        lines.append("")

    if not added and not modified:
        lines.append("Rien de neuf.\n")

    return "\n".join(lines)


POLYMARKET_PATH = ROOT / "data" / "polymarket.json"

POLYMARKET_EVENTS = {
    "victoire": "next-french-presidential-election",
    "second_tour": "next-french-presidential-election-who-will-advance-to-the-2nd-round",
}


def validate_polymarket_conditions(candidats):
    """Contrôle 4 : conditionId Polymarket uniques et existants côté API."""
    errors = []

    # Collecter tous les conditionId par type de marché
    seen = {}  # conditionId → (candidat, marché)
    for cid, info in candidats.items():
        cp = info.get("condition_polymarket")
        if not cp:
            continue
        for marche in ("victoire", "second_tour"):
            cond = cp.get(marche)
            if cond is None:
                continue
            key = (marche, cond)
            if key in seen:
                errors.append(
                    f"[polymarket] conditionId doublon {marche} {cond} : "
                    f"{seen[key]} et {cid}"
                )
            else:
                seen[key] = cid

    # Vérifier l'existence côté API
    for marche, event_slug in POLYMARKET_EVENTS.items():
        expected = {cond for (m, cond), _ in seen.items() if m == marche}
        if not expected:
            continue
        url = f"https://gamma-api.polymarket.com/events?slug={event_slug}"
        req = urllib.request.Request(url, headers={"User-Agent": "sondax/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=30) as resp:
                data = json.loads(resp.read())
        except Exception as e:
            errors.append(f"[polymarket] impossible de vérifier {marche} : {e}")
            continue

        api_conditions = set()
        for market in data[0].get("markets", []):
            api_conditions.add(market.get("conditionId", ""))

        for cond in expected:
            if cond not in api_conditions:
                cand = seen[(marche, cond)]
                errors.append(
                    f"[polymarket] {cand}.{marche} conditionId {cond} "
                    f"absent de l'événement {event_slug}"
                )

    return errors


def check_polymarket_coherence():
    """Contrôle non bloquant : P(victoire) ≤ P(second_tour) par candidat."""
    warnings = []
    if not POLYMARKET_PATH.exists():
        return warnings
    poly = json.loads(POLYMARKET_PATH.read_text())
    marches = poly.get("marches", {})
    victoire = marches.get("victoire", {}).get("candidats", {})
    second_tour = marches.get("second_tour", {}).get("candidats", {})

    for cid in victoire:
        if cid not in second_tour:
            continue
        pv = victoire[cid].get("prix_actuel")
        ps = second_tour[cid].get("prix_actuel")
        if pv is not None and ps is not None and pv > ps:
            warnings.append(
                f"{cid}: P(victoire)={pv:.4f} > P(second_tour)={ps:.4f}"
            )
    return warnings


def valider_modele():
    """Contrôles du modèle Sondax (SPEC §14.18) : modele.json présent, tests du
    moteur verts. Lancé après modele.py : python scripts/validation.py --modele."""
    modele_path = ROOT / "data" / "derived" / "modele.json"
    if not modele_path.exists():
        print("VALIDATION ÉCHOUÉE : data/derived/modele.json manquant", file=sys.stderr)
        sys.exit(1)
    sys.path.insert(0, str(ROOT / "scripts"))
    import test_modele
    test_modele.main()   # sortie 1 au premier échec
    import test_fusion
    test_fusion.main()
    import test_surete_choix
    test_surete_choix.main()
    import test_electorats
    test_electorats.main()


def main():
    if "--modele" in sys.argv:
        return valider_modele()
    candidats = json.loads(CANDIDATS_PATH.read_text())
    sondages = json.loads(SONDAGES_PATH.read_text())

    ok, errors = validate(sondages, candidats)

    # Contrôle 4 : conditionId Polymarket
    poly_errors = validate_polymarket_conditions(candidats)
    if poly_errors:
        errors.extend(poly_errors)
        ok = False

    if not ok:
        print("VALIDATION ÉCHOUÉE :", file=sys.stderr)
        for e in errors:
            print(f"  {e}", file=sys.stderr)
        sys.exit(1)

    nh = sum(len(s["hypotheses"]) for s in sondages)
    print(f"Validation OK : {len(sondages)} sondages, {nh} hypothèses")

    previous = load_previous_sondages()
    added, modified = diff_sondages(sondages, previous)
    print(f"  {len(added)} ajouté(s), {len(modified)} modifié(s)")

    # Contrôle 5 (non bloquant) : P(victoire) ≤ P(second_tour)
    poly_warnings = check_polymarket_coherence()
    if poly_warnings:
        print(f"  {len(poly_warnings)} avertissement(s) Polymarket :")
        for w in poly_warnings:
            print(f"    {w}")

    # Contrôle non bloquant : commanditaires et référentiel des instituts
    alertes_inst = alertes_instituts(actifs(sondages))
    if alertes_inst:
        print(f"  {len(alertes_inst)} signalement(s) instituts/commanditaires :")
        for s, motif in alertes_inst:
            print(f"    {s['id']} : {re.sub('<[^>]+>', '', motif)}")

    generate_revue(sondages, candidats, added, modified, poly_warnings, alertes_inst)
    retires = [s for s in sondages if s.get("retire")]
    if retires:
        print(f"  {len(retires)} sondage(s) retiré(s) (exclus des calculs et des pages) :")
        for s in retires:
            print(f"    {s['id']} : {s.get('retire_motif', '—')} ({s.get('retire_le', '—')})")

    # Résumé pour le workflow (GITHUB_OUTPUT + fichier mail)
    import os
    gh_output = os.environ.get("GITHUB_OUTPUT")
    if gh_output:
        with open(gh_output, "a") as f:
            f.write(f"added={len(added)}\n")
            f.write(f"modified={len(modified)}\n")

    # Détail des ajouts pour le corps du mail
    mail_lines = []
    if added:
        for s in added:
            mail_lines.append(f"- {s['institut']} — {fmt_date(s['terrain_debut'])} → {fmt_date(s['terrain_fin'])}")
    else:
        mail_lines.append("Aucun nouveau sondage.")
    # Avertissements de la collecte (ex. sondage manuel aussi présent sur Wikipédia)
    avert = ROOT / "data" / "derived" / "avertissements_collecte.txt"
    if avert.exists() and avert.read_text(encoding="utf-8").strip():
        mail_lines += ["", "⚠ Avertissements de collecte :",
                       avert.read_text(encoding="utf-8").rstrip()]
    REVUE_MAIL_PATH = ROOT / "data" / "derived" / "mail_body.txt"
    REVUE_MAIL_PATH.parent.mkdir(parents=True, exist_ok=True)
    REVUE_MAIL_PATH.write_text("\n".join(mail_lines), encoding="utf-8")


if __name__ == "__main__":
    main()
