from policyengine_fr.model_api import *
from policyengine_fr.variables.gov.cnaf.prestations._forfait_logement import (
    forfait_logement_retenu,
)


class rsa_forfait_logement(Variable):
    value_type = float
    entity = Famille
    label = "Forfait logement déduit du RSA"
    unit = EUR
    documentation = (
        "Forfait logement du RSA (CASF art. R262-9 et R262-10), ajouté aux ressources, donc "
        "déduit du RSA : 12 % du montant forfaitaire non majoré pour une personne, 16 % pour "
        "deux, 16,5 % pour trois et plus (base plafonnée à trois personnes). Il est dû par les "
        "propriétaires sans emprunt et les familles logées gratuitement. Pour un locataire qui "
        "reçoit une aide au logement, c'est cette aide, dans la limite du forfait. Un locataire "
        "sans aide, ou un propriétaire qui rembourse encore son emprunt "
        "(`proprietaire_accedant`), n'a pas de forfait. Métropole uniquement."
    )
    definition_period = MONTH
    # CASF art. R262-9; IPP's table names it with art. R262-10, for families with housing benefit
    reference = [
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000020526192",
        "https://www.ipp.eu/baremes-ipp/prestations-sociales/prestations_sociales.solidarite_insertion.minima_sociaux.rsa.rsa_fl/table",
    ]

    def formula(famille, period, parameters):
        rsa = parameters(period).gov.cnaf.prestations.rsa
        return forfait_logement_retenu(famille, period, rsa.montant_forfaitaire, rsa)
