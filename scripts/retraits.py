"""Candidats qui ont retiré leur candidature (SPEC §3.1, champ `retire_le`).

Un candidat retiré reste dans le référentiel et dans l'historique : ses sondages
passés, sa courbe jusqu'au retrait et sa page restent en ligne. Il sort de tout
ce qui décrit la course telle qu'elle est aujourd'hui (moyenne du jour, modèle,
candidats déclarés, menu du bandeau)."""
import datetime


def est_retire(cand, jour):
    """Vrai si le candidat a retiré sa candidature au plus tard ce jour
    (date ISO « AAAA-MM-JJ » ou datetime.date)."""
    d = (cand or {}).get("retire_le")
    if d is None:
        return False
    jour = jour.isoformat() if isinstance(jour, datetime.date) else jour
    return d <= jour


def retires(candidats, jour=None):
    """Identifiants des candidats retirés au plus tard ce jour (aujourd'hui par défaut)."""
    jour = jour or datetime.date.today()
    return {cid for cid, c in candidats.items() if est_retire(c, jour)}
