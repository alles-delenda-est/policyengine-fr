from policyengine_fr.model_api import *


def compute_revenu_net_imposable(
    foyer_fiscal,
    period,
    parameters,
    *,
    include_foncier: bool = True,
):
    """Shared taxable net income formula parameterized for baseline and LVT S3."""
    salaires = foyer_fiscal.sum(foyer_fiscal.members("salaire_imposable", period))
    pensions = foyer_fiscal("pensions_imposables", period)
    if include_foncier:
        foncier_net = foyer_fiscal("revenus_fonciers_nets", period)
        taux_csg_ded_pat = parameters(
            period
        ).gov.urssaf.patrimoine.csg_deductible_bareme
        foncier_imposable = foncier_net * (1 - taux_csg_ded_pat)
    else:
        foncier_imposable = 0
    pensions_versees = foyer_fiscal("pensions_alimentaires_versees", period)
    epargne = foyer_fiscal("versements_epargne_retraite", period)
    return max_(salaires + pensions + foncier_imposable - pensions_versees - epargne, 0)


class revenu_net_imposable(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Revenu net imposable du foyer fiscal"
    unit = EUR
    documentation = (
        "Revenu net global imposable au barème progressif de l'impôt sur le "
        "revenu : somme des salaires imposables, des pensions imposables "
        "(retraite + alimentaires perçues après abattement mutualisé de 10 %) "
        "et des revenus fonciers nets diminués de leur CSG déductible (6,8 %, "
        "CGI art. 154 quinquies II), sous déduction des pensions alimentaires "
        "versées et des `versements_epargne_retraite` (borné à zéro)."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000006302219"

    def formula(foyer_fiscal, period, parameters):
        return compute_revenu_net_imposable(foyer_fiscal, period, parameters)
