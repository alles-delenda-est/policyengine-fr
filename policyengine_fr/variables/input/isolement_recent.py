from policyengine_fr.model_api import *


class isolement_recent(Variable):
    value_type = bool
    default_value = False
    entity = Famille
    label = (
        "Séparation, veuvage ou prise en charge d'un enfant depuis moins de douze mois"
    )
    documentation = (
        "Vrai pendant les mois où un parent isolé garde la majoration pour isolement du RSA et "
        "de la prime d'activité alors que son plus jeune enfant a trois ans ou plus : douze mois, "
        "dans les dix-huit qui suivent la séparation, le veuvage ou la prise en charge de "
        "l'enfant. Faux par défaut : le modèle ne connaît pas la date de l'événement. Sans effet "
        "si un enfant a moins de trois ans (la majoration est alors due) ou sans enfant à charge."
    )
    definition_period = MONTH
    set_input = set_input_dispatch_by_period
    reference = [
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000020526227",
        "https://www.service-public.gouv.fr/particuliers/vosdroits/F24613",
    ]
