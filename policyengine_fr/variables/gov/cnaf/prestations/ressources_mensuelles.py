from policyengine_fr.model_api import *


def _mois_travailles(individu, period):
    """Whole months worked in the year (1 to 12) and rank of the month."""
    mois = min_(max_(round_(individu("mois_travailles", period.this_year)), 1), 12)
    return mois, period.start.month


class salaire_net_mensuel(Variable):
    value_type = float
    entity = Individu
    label = "Salaire net du mois"
    unit = EUR
    documentation = (
        "`salaire_net` de l'année réparti sur les `mois_travailles`, premiers mois de "
        "l'année ; nul ensuite. Base mensuelle du RSA et de la prime d'activité. "
        "Simplification : revenus du mois même, au lieu de la moyenne des trois mois "
        "précédents (CASF art. R262-7, CSS art. R843-1)."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000051258442/2025-03-01/"

    def formula(individu, period, parameters):
        mois, rang = _mois_travailles(individu, period)
        return where(rang <= mois, individu("salaire_net", period.this_year) / mois, 0)


class allocation_chomage_nette_mensuelle(Variable):
    value_type = float
    entity = Individu
    label = "Allocation chômage nette du mois"
    unit = EUR
    documentation = (
        "`allocation_chomage_nette` de l'année répartie sur les mois sans travail d'une "
        "personne qui a travaillé une partie de l'année, sur douze mois sinon."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000051258442/2025-03-01/"

    def formula(individu, period, parameters):
        mois, rang = _mois_travailles(individu, period)
        annuelle = individu("allocation_chomage_nette", period.this_year)
        partiel = (individu("salaire_net", period.this_year) > 0) & (mois < 12)
        hors_travail = where(rang > mois, annuelle / max_(12 - mois, 1), 0)
        return where(partiel, hors_travail, annuelle / 12)
