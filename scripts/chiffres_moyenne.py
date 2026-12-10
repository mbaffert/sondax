"""Chiffres de la moyenne Sondax pour les extraits Google (meta description de
l'accueil, fiche data.gouv.fr).

Source unique : derniers_scores() de build_index_premier_tour.py, la même que le
bloc premier tour de l'accueil, qui ne garde que les candidats présents dans la
fenêtre de 30 jours (candidates_in_window). Aucun deuxième calcul ici : seulement
le tri, l'arrondi à l'entier et la mise en forme (nom seul, espace insécable
avant « % »).
"""

from build_index_premier_tour import derniers_scores

NB = 3          # nombre de candidats cités


def classement_moyenne(series_data):
    """[(cid, score entier)] de tous les candidats de la moyenne, du premier au
    dernier ; vide sans donnée. Arrondi à l'entier le plus proche (0,5 vers le
    haut). Source unique de top_moyenne() et de donnees/moyenne.json."""
    classes = sorted(derniers_scores(series_data).items(), key=lambda x: -x[1])
    return [(cid, int(v + 0.5)) for cid, v in classes]


def top_moyenne(series_data, candidats, n=NB):
    """[(nom, score entier)] des n premiers de la moyenne, nom sans prénom ;
    vide sans donnée. Arrondi à l'entier le plus proche (0,5 vers le haut)."""
    return [(candidats.get(cid, {}).get("nom", cid), score)
            for cid, score in classement_moyenne(series_data)[:n]]


def phrase_chiffres(top):
    """« Le Pen 32 %, Mélenchon 18 %, Lisnard 12 % » (espace insécable avant %)."""
    return ", ".join(f"{nom} {score} %" for nom, score in top)
