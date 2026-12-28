from policyengine_fr.model_api import *


class proprietaire_accedant(Variable):
    value_type = bool
    default_value = False
    entity = Menage
    label = "Propriétaire qui rembourse encore l'emprunt de sa résidence principale"
    documentation = (
        "Le forfait logement du RSA et de la prime d'activité n'est pas appliqué aux "
        "propriétaires qui n'ont pas fini de rembourser leur emprunt (réponse du Gouvernement à "
        "la question orale n° 1642, Assemblée nationale, JO du 1er février 2017). Faux par défaut. "
        "Sans effet pour un locataire (`loyer` positif)."
    )
    definition_period = YEAR
    reference = (
        "https://www.assemblee-nationale.fr/dyn/14/questions/QANR5L14QOSD1642.pdf"
    )
