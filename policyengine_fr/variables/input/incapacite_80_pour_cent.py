from policyengine_fr.model_api import *


class incapacite_80_pour_cent(Variable):
    value_type = bool
    entity = Individu
    label = "Taux d'incapacité d'au moins 80 %"
    documentation = (
        "Vrai si le taux d'incapacité permanente reconnu est d'au moins 80 %. Condition de la "
        "majoration pour la vie autonome (CSS art. L821-1-2). Faux par défaut."
    )
    definition_period = YEAR
    reference = "https://www.service-public.gouv.fr/particuliers/vosdroits/F2914"
