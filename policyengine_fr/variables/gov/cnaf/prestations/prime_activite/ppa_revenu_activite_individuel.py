from policyengine_fr.model_api import *


class ppa_revenu_activite_individuel(Variable):
    value_type = float
    entity = Individu
    label = "Revenu d'activité individuel retenu pour la prime d'activité"
    unit = EUR
    documentation = (
        "Salaire net du mois, plus l'AAH quand ce salaire atteint 29 SMIC horaires bruts "
        "(CSS art. L842-8 et D843-4). Sert à la fois à la part des revenus d'activité et à "
        "la bonification individuelle. Les pensions d'invalidité, traitées comme l'AAH par "
        "l'article L842-8, restent ici d'autres ressources."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038009897"

    def formula(individu, period, parameters):
        ppa = parameters(period).gov.cnaf.prestations.prime_activite
        smic_horaire = parameters(period.this_year).gov.smic.horaire_brut
        salaire = individu("salaire_net_mensuel", period)
        aah_comptee = salaire >= ppa.seuil_aah_activite * smic_horaire
        return salaire + where(aah_comptee, individu("aah", period), 0)
