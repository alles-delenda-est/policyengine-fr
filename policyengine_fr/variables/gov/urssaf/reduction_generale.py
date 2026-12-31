from policyengine_fr.model_api import *
from policyengine_fr.variables.gov.urssaf._presence import share_of_year_worked


class reduction_generale(Variable):
    value_type = float
    entity = Individu
    label = "Réduction générale dégressive des cotisations patronales (ex-Fillon)"
    unit = EUR
    documentation = (
        "Réduction générale dégressive des cotisations patronales sur les "
        "salaires (CSS art. L241-13 et D241-7, spec 0008). Jusqu'en 2025 "
        "(ex-Fillon, sortie à 1,6 SMIC, exposant 1,0, plancher 0) puis RGDU à "
        "compter du 1er janv. 2026 (Loi n° 2025-199 / Décret n° 2026-509, "
        "sortie à 3,0 SMIC, exposant 1,75, Tmin = 2 %, T = 0,3981 / 0,4021) :\n\n"
        "    ratio = min(1, max((seuil × SMIC_annuel / brut - 1) / (seuil - 1), 0))\n"
        "    C = Tmin + (T - Tmin) × ratio^P    (arrondi à 4 décimales)\n"
        "    reduction_generale = min(C × brut, cotisations_patronales)\n\n"
        "Le SMIC est réduit à proportion des `mois_travailles` (art. D241-7) ; "
        "le temps partiel n'est pas connu : un salaire inférieur au SMIC est "
        "traité comme un temps plein.\n\n"
        "Variable annuelle (`YEAR`) : les taux, le SMIC et les coefficients "
        "sont lus au 1er janvier de l'année simulée."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048770016"

    def formula(individu, period, parameters):
        brut = individu("salaire_brut", period)
        effectif = individu("effectif_entreprise", period)
        cotis_pat = individu("cotisations_patronales", period)

        rg = parameters(period).gov.urssaf.reduction_generale
        smic = parameters(period).gov.smic
        smic_annuel = (
            smic.horaire_brut
            * smic.heures_mensuelles
            * 12
            * share_of_year_worked(individu, period)
        )

        t_max = where(effectif < rg.seuil_effectif, rg.t_moins_50, rg.t_50_et_plus)
        t_min = rg.t_min
        t_delta = max_(t_max - t_min, 0.0)
        seuil = rg.seuil_sortie_smic
        brut_safe = max_(brut, 1.0)
        span = max_(seuil - 1.0, 1e-6)
        ratio = min_(
            1.0, max_((1.0 / span) * (seuil * smic_annuel / brut_safe - 1.0), 0.0)
        )
        coef = where(
            (brut > 0) & (brut < seuil * smic_annuel),
            min_(t_max, t_min + t_delta * (ratio**rg.exposant)),
            0.0,
        )
        # Arrondi réglementaire du coefficient à 4 décimales (CSS art. D241-7).
        coef = (coef * 10_000).round() / 10_000
        montant = coef * brut
        return min_(montant, cotis_pat)
