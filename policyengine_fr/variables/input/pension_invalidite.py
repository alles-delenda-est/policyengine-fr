from policyengine_fr.model_api import *


class pension_invalidite(Variable):
    value_type = float
    entity = Individu
    label = "Pension d'invalidité annuelle (brute)"
    unit = EUR
    documentation = (
        "Pension ou rente d'invalidité brute perçue dans l'année (cases 1AZ à 1DZ). "
        "Imposable et soumise à la CSG, à la CRDS et à la CASA comme une pension de "
        "retraite. Vaut 0 par défaut."
    )
    definition_period = YEAR
    reference = "https://www.service-public.gouv.fr/particuliers/vosdroits/F672"
