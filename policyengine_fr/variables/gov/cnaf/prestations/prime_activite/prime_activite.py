from policyengine_fr.model_api import *


class prime_activite(Variable):
    value_type = float
    entity = Famille
    label = "Prime d'activité"
    unit = EUR
    documentation = (
        "Prime d'activité mensuelle (CSS art. L841-1 à L845-3, D843-1 à D843-3, D846-2) :\n\n"
        "    montant_base = max(ppa_montant_forfaitaire + taux × revenus_activite\n"
        "                       + bonifications − ressources − ppa_forfait_logement, 0)\n"
        "    ppa_non_bonifiee = max(ppa_montant_forfaitaire − ressources\n"
        "                           − ppa_forfait_logement, 0)\n"
        "    prime_activite = max(montant_base − ppa_non_bonifiee, 0)\n\n"
        "où taux = `taux_cumul_activite` (61 % ; 59,85 % depuis le 1er avril 2025, "
        "décret n° 2025-292).\n\n"
        "Versée si au moins un parent a 18 ans ou plus et si le montant atteint "
        "15 €/mois (CSS art. D846-2). La soustraction de `ppa_non_bonifiee` "
        "(art. L842-3) garantit qu'un foyer sans revenu d'activité perçoit 0 € "
        "de prime d'activité (couvert par le RSA) et évite tout double compte "
        "du socle forfaitaire lorsque RSA et prime d'activité se cumulent.\n\n"
        "Simplifications MVP : salaires du mois et autres revenus annuels ÷ 12, au lieu de "
        "la moyenne trimestrielle, incluant les revenus de capitaux mobiliers "
        "(`revenus_capital`) et revenus fonciers nets (`revenus_fonciers_nets`) "
        "via `rsa_base_ressources`, moins `revenus_capital_exoneres_ir` : "
        "la prime d'activité ne compte que les revenus soumis à l'impôt sur le "
        "revenu (CSS art. L842-4) (hors taxation forfaitaire de 3 % de "
        "l'épargne non productrice) ; forfait logement toujours appliqué ; "
        "exclusion étudiants/apprentis sous seuil de 0,78 SMIC non modélisée ; "
        "l'AAH compte comme un revenu d'activité à partir de 29 SMIC horaires de salaire "
        "mensuel (CSS art. D843-4) ; "
        "RSA déduit implicitement via `ppa_non_bonifiee` ; métropole uniquement."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038009897"

    def formula(famille, period, parameters):
        ppa = parameters(period).gov.cnaf.prestations.prime_activite
        forfaitaire = famille("ppa_montant_forfaitaire", period)
        forfait_logement = famille("ppa_forfait_logement", period)
        capital_exonere_ir = famille.sum(
            famille.members("revenus_capital_exoneres_ir", period.this_year)
        )
        ressources = famille("rsa_base_ressources", period) - capital_exonere_ir / 12

        # From 29 hours at the minimum wage, the AAH counts as earned income (CSS D843-4)
        salaires = famille.members("salaire_net_mensuel", period)
        smic_horaire = parameters(period.this_year).gov.smic.horaire_brut
        aah = famille.members("aah", period)
        revenus_activite = famille.sum(
            salaires + where(salaires >= ppa.seuil_aah_activite * smic_horaire, aah, 0)
        )
        bonifications = famille.sum(famille.members("ppa_bonification", period))

        montant_base = max_(
            forfaitaire
            + ppa.taux_cumul_activite * revenus_activite
            + bonifications
            - ressources
            - forfait_logement,
            0,
        )
        ppa_non_bonifiee = max_(forfaitaire - ressources - forfait_logement, 0)
        montant = max_(montant_base - ppa_non_bonifiee, 0)
        montant = where(montant >= ppa.montant_minimum_verse, montant, 0)

        age = famille.members("age", period)
        est_parent = famille.members.has_role(Famille.PARENT)
        eligible = famille.sum(est_parent & (age >= ppa.age_minimum)) >= 1
        recours = famille("recours_prime_activite", period)
        return where(eligible & recours, montant, 0)
