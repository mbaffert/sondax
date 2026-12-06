# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Projet

Sondax (sondax.fr) : agrégateur des sondages de la présidentielle française 2027. Site statique en HTML généré par des scripts Python (pas de framework, pas de serveur), données en JSON versionnées dans le dépôt. Le contenu est en français.

**`SPEC.md` fait autorité** (modèle de données, règles de méthode, pages générées, modèle Sondax §14, Rétro-Sondax §15). En cas de doute, le lire plutôt qu'improviser ; toute évolution de règle se décide explicitement et se répercute dans `SPEC.md`. `BRIEF-modele-sondax.md` complète la spec pour le modèle. Le déploiement public n'intervient qu'après accord explicite : développement et prévisualisation en local d'ici là.

## Commandes

```bash
pip install -r requirements.txt            # numpy, Pillow (+ requirements-gsc.txt, requirements-resultats.txt selon le script)
scripts/apercu.sh [port]                   # aperçu local : copie le dépôt dans un dossier temporaire, rejoue le build de pages.yml, sert sur :8000
python scripts/validation.py               # valide data/sondages.json (lance aussi les tests du modèle)
python scripts/validation.py --modele      # validation de la sortie du modèle
python scripts/test_modele.py              # tests du moteur du modèle (aussi test_fusion.py, test_chiffres_moyenne.py, etc.)
python -m pytest scripts/test_fusion.py    # un fichier de test ; ajouter -k nom pour un seul test
```

Les tests sont des fichiers `scripts/test_*.py` (exécutables directement ou via pytest). Il n'y a pas de linter configuré.

## Architecture

Flux : **collecte → validation → `data/*.json` → scripts `build_*` / `series*` / `modele` → `site/` + `data/derived/`**.

- **Collecte** (`.github/workflows/collecte.yml`, 2×/jour) : `collecte_wikipedia.py` lit le wikitexte de la page Wikipédia des sondages (snapshot brut immuable dans `data/snapshots/`), `collecte_polymarket.py` les cotes, `validation.py` contrôle, `series.py` et `modele.py --historiser` recalculent. Le résultat est poussé sur une branche `collecte/AAAA-MM-JJ` avec une PR à relire avant fusion. Les sondages absents de Wikipédia se saisissent à la main dans `data/sondages_manuels.json`.
- **Build** (`.github/workflows/pages.yml`) : exécute dans un ordre précis la liste de scripts `python scripts/xxx.py` (l'ordre compte : séries → pages → modèle → injections d'en-tête/alertes → `inline_css` → sitemap/llms → `validate_urls`). `apercu.sh` lit cette liste dans le workflow : un nouveau script de build doit y être ajouté sur une ligne `python scripts/nom.py` pour être pris en compte.
- **Pages** : `site/*.html` (accueil, candidats, élections passées, méthodologie, modèle) sont versionnées et leur contenu textuel est rendu au build (le JS ne sert qu'à l'interaction). Les pages par sondage, institut, duel de second tour, `donnees.html`, `sitemap.xml`, `partage/`, `llms.txt` sont reconstructibles et dans `.gitignore`.
- **`data/derived/`** : entièrement reconstructible, ignoré par git. À l'inverse `data/modele_history.json` (ce que le site a affiché) ne se reconstruit pas et est versionné. `data/historique*.json` et `resultats*.json` sont produits une fois (scripts d'import/collecte manuels).
- **Modèle Sondax** : `modele.py` (moteur) → `data/derived/modele.json`, alimenté par `calibration.py` et `backtest.py` ; `build_modele.py` et `build_methode_modele.py` en tirent les pages et blocs.
- Les `data/*.json` hors `sondages.json` sont des formats de travail internes ; le CSV public est généré par `build_donnees.py`.
- Données sous CC BY-SA 4.0 (héritée de Wikipédia) : mention « Sondax, d'après Wikipédia ».

## Quiz présidentielle

Dans ce travail, tu es le **coordinateur**. Tu ne fais pas le travail toi-même.

- Tu confies chaque tâche au bon sous-agent (recherche, rédaction, développement, vérification, etc.), avec un brief clair : objectif, contexte, fichiers utiles, périmètre.
- Tu vérifies leurs résultats avant de les retenir : cohérence, exactitude, respect de la demande.
- Tu me présentes une synthèse à valider avant toute étape engageante (publication, fusion, envoi).
