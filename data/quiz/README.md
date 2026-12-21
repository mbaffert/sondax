# Données du quiz d'affinité

- `programmes.json` : candidats retenus et sources officielles de leurs programmes.
- `propositions.json` : la base de propositions courtes, classées par thème, qui alimente le jeu.
- Le jeu et le calcul d'affinité tournent entièrement dans le navigateur
  (`site/assets/quiz.js`) ; méthode expliquée sur `site/quiz/methode.html`.

## programmes.json

```json
{
  "mis_a_jour": "AAAA-MM-JJ",
  "candidats": [
    {
      "id": "melenchon",                 // clé de data/candidats.json
      "statut": "declare",               // declare | pressenti
      "declaration": {"date": "AAAA-MM-JJ", "url": "…"},
      "programme_publie": true,          // un programme complet et officiel existe-t-il ?
      "sources": [
        {
          "id": "melenchon-aec-2027",
          "titre": "L'Avenir en commun (édition 2027)",
          "editeur": "La France insoumise",
          "type": "programme",           // programme | site_campagne | document_parti | discours | entretien | tribune
          "url": "https://…",
          "date": "AAAA-MM-JJ",          // date de publication (ou de consultation si inconnue, voir consulte_le)
          "consulte_le": "AAAA-MM-JJ",
          "officiel": true               // émane du candidat, de sa campagne ou de son parti
        }
      ],
      "notes": "…"
    }
  ]
}
```

## propositions.json — la base qui alimente le jeu

Base unique, complétée au fil de la publication des programmes (tâche hebdomadaire
qui ouvre une PR, jamais de fusion automatique). Le jeu ne lit que ce fichier
(et programmes.json pour les sources).

```json
{
  "mis_a_jour": "AAAA-MM-JJ",
  "themes": [
    {"id": "pouvoir_achat", "nom": "Pouvoir d'achat, salaires et retraites"},
    {"id": "economie", "nom": "Économie, impôts et dette"},
    {"id": "immigration", "nom": "Immigration et intégration"},
    {"id": "securite", "nom": "Sécurité et justice"},
    {"id": "environnement", "nom": "Environnement et énergie"},
    {"id": "international", "nom": "Europe, défense et international"},
    {"id": "institutions", "nom": "Institutions et démocratie"},
    {"id": "logement", "nom": "Logement et vie quotidienne"},
    {"id": "education", "nom": "Éducation et jeunesse"},
    {"id": "sante", "nom": "Santé"}
  ],
  "propositions": [
    {
      "id": "smic-1600-net",                 // stable, jamais réutilisé
      "theme": "pouvoir_achat",
      "texte": "Porter le SMIC à 1 600 € net par mois",   // ≤ 90 caractères, lisible d'un coup d'œil, neutre, sans jargon de camp
      "jouable": true,                       // false = gardée dans la base mais pas tirée dans le jeu
      "ajoutee_le": "AAAA-MM-JJ",
      "porteurs": [                          // un ou plusieurs candidats qui portent la même idée
        {
          "candidat": "melenchon",           // clé de data/candidats.json
          "source": "melenchon-aec-2027",    // id d'une source de programmes.json
          "url": "https://…",                // lien le plus précis possible
          "citation": "extrait court et exact de la source",
          "officiel": true                   // false si la source est un article de presse
        }
      ]
    }
  ]
}
```

Règles de rédaction du texte : verbe à l'infinitif, une seule idée, aucun nom de
candidat ou de parti, aucun slogan ni mot marqué d'un camp, chiffres conservés
quand ils font la proposition. Deux candidats ne partagent une entrée que si leurs
propositions sont réellement équivalentes (même mesure, même ampleur).

`jouable: false` pour une proposition qui ne départage pas : maintien de l'existant
(« Maintenir le système de retraites par répartition »), énoncé que personne ne
conteste (« Interdire les pesticides dangereux »), formule trop vague (« Appliquer la
tolérance zéro »). Tirée dans le jeu, elle donnerait les points de presque tous les
joueurs à son seul auteur (cas Asselineau, décembre 2026).

Aucune source antérieure à la campagne 2027 : pas de programme 2022 (ni plus ancien),
même pour un candidat qui n'a pas encore publié son programme 2027. Ce candidat reste
hors du test tant qu'il n'a rien publié pour 2027 (décision de Maxime, 21/12/2026).
