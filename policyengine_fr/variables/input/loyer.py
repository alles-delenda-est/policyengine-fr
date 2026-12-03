from policyengine_fr.model_api import *


class loyer(Variable):
    value_type = float
    default_value = 0.0
    entity = Menage
    label = "Loyer mensuel hors charges"
    unit = EUR
    documentation = (
        "Loyer mensuel principal acquitté par le ménage locataire, hors charges "
        "locatives (CCH art. D823-16). Vaut 0 par défaut (ménage propriétaire ou "
        "non renseigné)."
    )
    definition_period = MONTH
    set_input = set_input_dispatch_by_period
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038878905"
