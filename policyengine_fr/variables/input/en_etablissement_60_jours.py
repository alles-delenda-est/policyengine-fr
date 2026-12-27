from policyengine_fr.model_api import *


class en_etablissement_60_jours(Variable):
    value_type = bool
    entity = Individu
    label = "Accueilli depuis plus de 60 jours dans un établissement qui réduit l'AAH"
    documentation = (
        "Vrai pour une personne sans enfant ni conjoint à charge accueillie depuis plus de 60 jours "
        "en maison d'accueil spécialisée, à l'hôpital ou en prison : l'AAH est ramenée à "
        "30 % (CSS art. R821-8). Faux par défaut."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000031828843/2016-01-01/"
