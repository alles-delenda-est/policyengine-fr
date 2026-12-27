from policyengine_fr.model_api import *


class pensions_brutes(Variable):
    value_type = float
    entity = Individu
    label = "Pensions de retraite et d'invalidité brutes"
    unit = EUR
    documentation = (
        "Somme de `pension_retraite` et de `pension_invalidite`, que l'impôt et les "
        "prélèvements sociaux traitent de la même façon (CGI art. 158, 5, a ; CSS art. "
        "L136-1-2 et L136-8). `csg_retraite`, `crds_retraite`, `casa_retraite` et "
        "`pension_retraite_nette` portent sur cette somme."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048768785"

    def formula(individu, period, parameters):
        return individu("pension_retraite", period) + individu(
            "pension_invalidite", period
        )
