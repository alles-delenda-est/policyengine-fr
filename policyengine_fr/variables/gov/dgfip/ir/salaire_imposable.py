from policyengine_fr.model_api import *


def compute_salaire_imposable_from_declare(declare, p):
    """Apply statutory 10% employment/ARE allowance with floor and cap (CGI art. 83, 3°)."""
    abattement = min_(
        declare,
        min_(p.plafond, max_(p.taux * declare, p.plancher)),
    )
    abattement = where(declare > 0, abattement, 0)
    return declare - abattement


class salaire_imposable(Variable):
    value_type = float
    entity = Individu
    label = "Salaire imposable après abattement de 10%"
    unit = EUR
    documentation = (
        "Salaire net imposable d'une personne: somme du salaire déclaré (case 1AJ) "
        "et de l'allocation chômage déclarée (`allocation_chomage_declaree`), "
        "diminuée de la déduction forfaitaire de 10% pour frais professionnels, "
        "bornée par un plancher et un plafond annuels et limitée au montant déclaré. "
        "Simplification (documentée dans `modelled_policies.yaml`) : l'abattement "
        "applique le plancher général (`abattement_salaires.plancher`, CGI art. 83, 3°) "
        "sans modéliser le plancher majoré des demandeurs d'emploi inscrits depuis "
        "plus d'un an."
    )
    definition_period = YEAR
    reference = "https://www.service-public.gouv.fr/particuliers/vosdroits/F1989"

    def formula(individu, period, parameters):
        salaire_declare = individu("salaire_declare", period)
        alloc_declaree = individu("allocation_chomage_declaree", period)
        p = parameters(period).gov.dgfip.ir.abattement_salaires
        return compute_salaire_imposable_from_declare(
            salaire_declare + alloc_declaree, p
        )
