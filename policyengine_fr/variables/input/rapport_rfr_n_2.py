from policyengine_fr.model_api import *


class rapport_rfr_n_2(Variable):
    value_type = float
    default_value = 1.0
    entity = FoyerFiscal
    label = "Rapport entre le RFR de l'année N-2 et celui de l'année N"
    unit = "/1"
    documentation = (
        "Le taux de CSG d'une pension ou d'une allocation chômage dépend du revenu "
        "fiscal de référence de l'année N-2 (CSS art. L136-8 III). Le modèle ne connaît que celui de "
        "l'année N ; ce rapport le ramène au niveau de N-2. Vaut 1 par défaut "
        "(revenu stable) ; inférieur à 1 dans la population, car les pensions ont "
        "augmenté entre-temps. Nombre positif attendu."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048768785"
