from policyengine_fr.model_api import *


class mois_travailles(Variable):
    value_type = float
    default_value = 12.0
    entity = Individu
    label = "Nombre de mois travaillés dans l'année"
    unit = "month"
    documentation = (
        "Nombre de mois, de 1 à 12, au prorata desquels sont pris les plafonds de cotisations et le "
        "SMIC des allègements (CSS art. R242-2 et D241-7), et sur lesquels `salaire_net` est réparti pour le RSA et "
        "la prime d'activité, qui dépendent des ressources des derniers mois et non de "
        "l'année. Les mois travaillés sont les premiers de l'année ; l'allocation chômage "
        "tombe sur les autres. Vaut 12 par défaut : salaire et allocation sont alors "
        "étalés sur toute l'année."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000051258442/2025-03-01/"
