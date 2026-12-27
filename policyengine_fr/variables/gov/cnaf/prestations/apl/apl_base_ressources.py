from policyengine_fr.model_api import *


class apl_base_ressources(Variable):
    value_type = float
    entity = Famille
    label = "Base ressources annuelle nette catégorielle des aides au logement"
    unit = EUR
    documentation = (
        "Ressources annuelles nettes catégorielles retenues pour le calcul des "
        "aides personnelles au logement (CCH art. R822-3 et R822-4) : somme des "
        "revenus imposables des conjoints/parents (`salaire_imposable` qui inclut "
        "l'ARE nette de CSG déductible après abattement de 10 %, `pensions_imposables` "
        "communes aux pensions de retraite et pensions alimentaires perçues, "
        "`revenus_capital`, `revenus_fonciers_nets`), sous déduction des pensions "
        "alimentaires versées, bornée à zéro ; les heures supplémentaires exonérées "
        "d'impôt y sont comptées.\n\n"
        "Simplifications MVP (documentées dans `modelled_policies.yaml`) : retient "
        "les revenus annuels de l'année courante (N) sur les seuls conjoints/parents "
        "(`Famille.PARENT`) en lieu et place de la fenêtre glissante des douze "
        "derniers mois réactualisée trimestriellement (art. R822-3) ; omet "
        "la neutralisation des revenus d'activité et d'indemnisation chômage en "
        "cas de perception du RSA, de chômage non indemnisé ou ASS > 2 mois ou "
        "de congé parental (art. R822-15 et R822-17), l'abattement de 30 % pour "
        "chômage indemnisé d'au moins 2 mois (art. R822-14), l'abattement double "
        "activité (`dar_1`), le forfait de ressources "
        "étudiant (`dar_4`), la prise en compte des revenus propres des personnes "
        "à charge au-delà de 1,25 × plafond ASPA et l'imputation du patrimoine "
        "supérieur à 30 000 € (art. R822-24)."
    )
    definition_period = MONTH
    reference = [
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000041419409",
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000041419188",
    ]

    def formula(famille, period, parameters):
        individus = famille.members
        est_parent = individus.has_role(Famille.PARENT)
        annee = period.this_year

        salaires = famille.sum(
            where(
                est_parent,
                individus("salaire_imposable", annee)
                + individus("heures_supplementaires_exonerees", annee),
                0,
            )
        )
        capital = famille.sum(where(est_parent, individus("revenus_capital", annee), 0))

        # Revenus de niveau FoyerFiscal répartis uniquement sur les parents du foyer
        # pour éviter toute division par les enfants à charge (cas couple multi-foyers).
        nb_parents_foyer = max_(individus.foyer_fiscal.sum(est_parent), 1)
        pensions_foyer = individus.foyer_fiscal("pensions_imposables", annee)
        foncier_foyer = individus.foyer_fiscal("revenus_fonciers_nets", annee)
        versees_foyer = individus.foyer_fiscal("pensions_alimentaires_versees", annee)

        pensions = famille.sum(where(est_parent, pensions_foyer / nb_parents_foyer, 0))
        foncier = famille.sum(where(est_parent, foncier_foyer / nb_parents_foyer, 0))
        versees = famille.sum(where(est_parent, versees_foyer / nb_parents_foyer, 0))

        return max_(salaires + pensions + capital + foncier - versees, 0)
