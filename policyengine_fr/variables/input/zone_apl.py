from policyengine_fr.model_api import *


class zone_apl(Variable):
    value_type = int
    default_value = 2
    entity = Menage
    label = "Zone géographique des aides au logement (1, 2 ou 3)"
    documentation = (
        "Zone géographique du logement (1 : agglomération parisienne ; 2 : grandes "
        "agglomérations et reste de l'Île-de-France ; 3 : reste du territoire ; "
        "CCH art. R823-16 et arrêté du 17 mars 1978). Vaut 2 par défaut ; toute "
        "valeur hors {1, 2, 3} se replie vers la zone 2."
    )
    definition_period = YEAR
    reference = [
        "https://www.legifrance.gouv.fr/loda/id/JORFTEXT000000849880",
        "https://www.legifrance.gouv.fr/loda/id/JORFTEXT000039158679",
    ]
