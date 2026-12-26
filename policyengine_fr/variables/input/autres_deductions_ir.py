from policyengine_fr.model_api import *


class autres_deductions_ir(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Rémunérations exonérées et frais réels non modélisés"
    unit = EUR
    documentation = (
        "Part des salaires du foyer qui n'entre ni dans le revenu net imposable ni "
        "dans le revenu fiscal de référence, et que le modèle ne calcule pas : frais "
        "professionnels réels au-delà de l'abattement de 10 % (CGI art. 83, 3°), "
        "intéressement et participation placés (CGI art. 81, 18° bis)... Montant "
        "**après** l'abattement de 10 % : 1 000 € d'intéressement exonéré comptent "
        "pour 900 €. Déduit aussi des ressources des allocations familiales et de "
        "l'APL. Le revenu disponible n'est pas modifié. Vaut 0 par défaut ; dans la "
        "population, montant d'équilibre qui ramène le total des revenus de "
        "référence à celui des déclarations (docs/ASSUMPTIONS.md §4.11)."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/id/LEGISCTA000006179577/"
