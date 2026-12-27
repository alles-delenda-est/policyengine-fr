from policyengine_fr.model_api import *


def compute_salaire_imposable_from_declare(declare, p, frais_reels=0):
    """Deduct the better of the 10 % allowance, with its floor and cap, and actual work
    expenses (CGI art. 83, 3°)."""
    abattement = min_(
        declare,
        min_(p.plafond, max_(p.taux * declare, p.plancher)),
    )
    abattement = where(declare > 0, abattement, 0)
    return declare - max_(abattement, min_(frais_reels, declare))


def compute_salaire_taxable(individu, period):
    """Declared pay without exempt overtime and without pay left out of tax returns."""
    return max_(
        individu("salaire_declare", period)
        - individu("heures_supplementaires_exonerees", period)
        - individu("remunerations_exonerees_ir", period),
        0,
    )


class salaire_imposable(Variable):
    value_type = float
    entity = Individu
    label = "Salaire imposable après abattement de 10%"
    unit = EUR
    documentation = (
        "Salaire net imposable d'une personne: somme du salaire déclaré (case 1AJ) "
        "et de l'allocation chômage déclarée (`allocation_chomage_declaree`), "
        "sans les heures supplémentaires exonérées ni les `remunerations_exonerees_ir`, "
        "diminuée de la déduction forfaitaire de 10% pour frais professionnels, "
        "bornée par un plancher et un plafond annuels et limitée au montant déclaré, ou "
        "des `frais_reels` s'ils sont plus élevés. "
        "Simplification (documentée dans `modelled_policies.yaml`) : l'abattement "
        "applique le plancher général (`abattement_salaires.plancher`, CGI art. 83, 3°) "
        "sans modéliser le plancher majoré des demandeurs d'emploi inscrits depuis "
        "plus d'un an."
    )
    definition_period = YEAR
    reference = "https://www.service-public.gouv.fr/particuliers/vosdroits/F1989"

    def formula(individu, period, parameters):
        alloc_declaree = individu("allocation_chomage_declaree", period)
        p = parameters(period).gov.dgfip.ir.abattement_salaires
        return compute_salaire_imposable_from_declare(
            compute_salaire_taxable(individu, period) + alloc_declaree,
            p,
            individu("frais_reels", period),
        )
