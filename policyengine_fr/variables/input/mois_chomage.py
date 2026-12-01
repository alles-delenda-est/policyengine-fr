from policyengine_fr.model_api import *


class mois_chomage(Variable):
    value_type = float
    default_value = 12.0
    entity = Individu
    label = "Nombre de mois d'indemnisation chômage (ARE) dans l'année"
    unit = "month"
    documentation = (
        "Nombre de mois équivalent temps plein au cours desquels l'allocataire "
        "perçoit l'ARE durant l'année simulée (vaut 12 par défaut). Permet de "
        "proratiser le plancher d'écrêtement au SMIC (CSS art. L136-1-2, II, 4°) "
        "pour les chômeurs indemnisés sur une fraction de l'année."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048768781"
