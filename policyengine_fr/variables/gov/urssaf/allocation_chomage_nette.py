from policyengine_fr.model_api import *


class allocation_chomage_nette(Variable):
    value_type = float
    entity = Individu
    label = "Allocation chômage nette de CSG et de CRDS"
    unit = EUR
    documentation = (
        "Allocation chômage annuelle nette de prélèvements sociaux :\n\n"
        "    allocation_chomage_nette = allocation_chomage_brute - csg_chomage - crds_chomage\n\n"
        "Entre dans `revenu_disponible` ainsi que dans les bases ressources "
        "du RSA, de la prime d'activité et de l'ASPA."
    )
    definition_period = YEAR
    reference = "https://www.service-public.gouv.fr/particuliers/vosdroits/F14860"

    def formula(individu, period, parameters):
        alloc = individu("allocation_chomage_brute", period)
        csg = individu("csg_chomage", period)
        crds = individu("crds_chomage", period)
        return max_(alloc - csg - crds, 0)
