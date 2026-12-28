from policyengine_fr.model_api import *
from policyengine_fr.variables.gov.cnaf.prestations._forfait_logement import (
    forfait_logement_retenu,
)


class ppa_forfait_logement(Variable):
    value_type = float
    entity = Famille
    label = "Forfait logement de la prime d'activité"
    unit = EUR
    documentation = (
        "Forfait logement mensuel compté dans les ressources de la prime d'activité (CSS art. "
        "R844-3 et R844-4) : 12 % (1 personne), 16 % × 1,5 (2 personnes), ou 16,5 % × 1,8 "
        "(3 personnes et plus) du montant forfaitaire de base. Il est dû par les propriétaires "
        "sans emprunt et les familles logées gratuitement. Pour un locataire qui reçoit une aide "
        "au logement, c'est cette aide, dans la limite du forfait. Un locataire sans aide, ou un "
        "propriétaire qui rembourse encore son emprunt (`proprietaire_accedant`), n'a pas de forfait."
    )
    definition_period = MONTH
    reference = [
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048841687",
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038929265",
    ]

    def formula(famille, period, parameters):
        p = parameters(period).gov.cnaf.prestations
        return forfait_logement_retenu(
            famille, period, p.prime_activite.montant_de_base, p.rsa
        )
