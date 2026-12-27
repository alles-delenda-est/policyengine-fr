from policyengine_fr.model_api import *


class handicap_aah(Variable):
    value_type = bool
    entity = Individu
    label = "Remplit les conditions de handicap de l'AAH"
    documentation = (
        "Vrai si la personne remplit les conditions médicales de l'allocation aux adultes "
        "handicapés : taux d'incapacité d'au moins 80 %, ou de 50 à 79 % avec une "
        "restriction substantielle et durable d'accès à l'emploi (CSS art. L821-1 et "
        "L821-2). Faux par défaut."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/id/LEGIARTI000006739685/"
