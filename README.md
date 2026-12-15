# Sondax

Code et données de [sondax.fr](https://sondax.fr), agrégateur des sondages de l'élection
présidentielle française de 2027.

## Les données

Le fichier à utiliser est le CSV publié sur le site, mis à jour chaque jour :

**https://sondax.fr/donnees/sondages-presidentielle-2027.csv**

Une ligne par sondage, par configuration testée et par candidat. Colonnes, sources et
conditions de réutilisation : [sondax.fr/donnees.html](https://sondax.fr/donnees.html).

Les fichiers JSON de `data/` sont des formats de travail internes, susceptibles de
changer sans préavis. L'historique git de `data/sondages.json` donne l'état des données
à chaque collecte.

## Sources

- Sondages : page Wikipédia
  [Liste de sondages sur l'élection présidentielle française de 2027](https://fr.wikipedia.org/wiki/Liste_de_sondages_sur_l%27%C3%A9lection_pr%C3%A9sidentielle_fran%C3%A7aise_de_2027),
  et, pour quelques sondages, notices déposées à la Commission des sondages. Le wikitexte brut de chaque version utilisée est conservé dans
  `data/snapshots/`.
- Résultats officiels des présidentielles 2002 à 2022 : Ministère de l'Intérieur via
  data.gouv.fr ([Données des élections agrégées](https://www.data.gouv.fr/datasets/6481e741d4cf002ec0efec9d),
  Licence Ouverte), complétés pour 2002 et 2007 (Français de l'étranger, collectivités
  d'outre-mer) par les fichiers par commune du ministère sur data.gouv.fr. Agrégés une fois pour toutes par `scripts/collecte_resultats.py`
  (exécution manuelle) dans `data/resultats.json` et `data/resultats-departements.json`.
- Cotes des marchés de prédiction : Polymarket (affichées sur le site, non incluses dans
  le jeu de données).

## Licence

Données : [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/deed.fr), héritée
de Wikipédia. Mention à reprendre : « Sondax, d'après Wikipédia », avec un lien vers
sondax.fr.

## Fonctionnement

Une collecte automatique (GitHub Actions) lit le wikitexte de la page Wikipédia environ une
fois par heure en journée, valide les données et ouvre une pull request. Elle est fusionnée
automatiquement si les contrôles passent (`scripts/publication_auto.py`), relue à la main
sinon. Le site est statique, régénéré à chaque fusion. Règles de méthode et modèle de données : `SPEC.md`.

Erreur dans les chiffres : le mieux est de la corriger sur Wikipédia, la correction
remonte ici à la collecte suivante. Sinon : contact@sondax.fr.
