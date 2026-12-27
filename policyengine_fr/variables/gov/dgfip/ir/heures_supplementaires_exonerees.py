from policyengine_fr.model_api import *


class heures_supplementaires_exonerees(Variable):
    value_type = float
    entity = Individu
    label = "Heures supplémentaires exonérées d'impôt sur le revenu"
    unit = EUR
    documentation = (
        "Rémunération des `heures_supplementaires` exonérée d'impôt sur le revenu, dans "
        "la limite annuelle de l'art. 81 quater du CGI et du salaire déclaré. Reste "
        "comptée dans le revenu fiscal de référence (CGI art. 1417, IV) et dans les "
        "ressources des allocations familiales et de l'APL."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/id/LEGISCTA000006179577/"

    def formula(individu, period, parameters):
        plafond = parameters(period).gov.dgfip.ir.heures_supplementaires.plafond
        return min_(
            min_(individu("heures_supplementaires", period), plafond),
            individu("salaire_declare", period),
        )
