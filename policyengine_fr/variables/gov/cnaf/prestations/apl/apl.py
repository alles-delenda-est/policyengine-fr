from policyengine_fr.model_api import *


class apl(Variable):
    value_type = float
    entity = Famille
    label = "Aide personnalisée au logement (APL)"
    unit = EUR
    documentation = (
        "Aide personnalisée au logement mensuelle en secteur locatif ordinaire "
        "(CCH art. L821-1, D823-16 et D823-17 ; arrêté du 27 septembre 2019 modifié) :\n\n"
        "    apl = max(L + C - (P_0 + T_p * max(R - R_0, 0)) - m_f, 0) * (1 - taux_crds)\n\n"
        "où L = min(loyer, L_plafond(zone, composition)), C est le forfait de charges, "
        "P_0 = max(plancher, taux * (L + C)), T_p = T_F + T_L(L / L_R), m_f = 5 €/mois, "
        "et R est la base ressources annuelle nette catégorielle.\n\n"
        "Simplifications MVP (documentées dans `modelled_policies.yaml`) : "
        "ressources lissées de l'année N (`apl_base_ressources`) au lieu des douze "
        "derniers mois réactualisés trimestriellement ; secteur locatif ordinaire en "
        "métropole uniquement (hors colocation, foyers/CROUS, accession sociale, DOM, "
        "plafond patrimonial de 30 000 € de l'art. R822-24, arrondi au centaine d'euros "
        "supérieure de R_p et réduction de loyer de solidarité HLM)."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038881213"

    def formula(famille, period, parameters):
        p = parameters(period).gov.cnaf.prestations.apl

        age = famille.members("age", period)
        est_enfant = famille.members.has_role(Famille.ENFANT)
        pac = est_enfant & (age >= 0) & (age < p.age_charge_maximum)
        nb_pac = famille.sum(pac)
        nb_parents = famille.nb_persons(Famille.PARENT)
        est_couple = (nb_parents >= 2) & (nb_pac == 0)

        loyer_mensuel = max_(famille.max(famille.members.menage("loyer", period)), 0.0)
        zone = famille.max(famille.members.menage("zone_apl", period.this_year))

        def _par_comp(noeud):
            base = where(
                nb_pac >= 1,
                noeud.une_personne_a_charge
                + (nb_pac - 1) * noeud.par_personne_supplementaire,
                where(est_couple, noeud.couple, noeud.seul),
            )
            return base

        plafond_z1 = _par_comp(p.plafond_loyer.zone_1)
        plafond_z2 = _par_comp(p.plafond_loyer.zone_2)
        plafond_z3 = _par_comp(p.plafond_loyer.zone_3)
        plafond_loyer = where(
            zone == 1,
            plafond_z1,
            where(zone == 3, plafond_z3, plafond_z2),
        )

        loyer_plafonne = min_(loyer_mensuel, plafond_loyer)
        forfait_charges = (
            p.forfait_charges.base + nb_pac * p.forfait_charges.par_personne_a_charge
        )

        l_plus_c = loyer_plafonne + forfait_charges
        p0 = max_(
            p.participation_minimale.plancher,
            p.participation_minimale.taux * l_plus_c,
        )

        # Loyer de référence L_R (arrêté du 27 sept. 2019, art. 14)
        loyer_ref = _par_comp(p.loyer_reference)
        rl = loyer_plafonne / max_(loyer_ref, 1.0)
        tl = where(
            rl <= p.taux_loyer.seuil_1,
            0.0,
            where(
                rl <= p.taux_loyer.seuil_2,
                p.taux_loyer.taux_tranche_1 * (rl - p.taux_loyer.seuil_1),
                p.taux_loyer.taux_tranche_1
                * (p.taux_loyer.seuil_2 - p.taux_loyer.seuil_1)
                + p.taux_loyer.taux_tranche_2 * (rl - p.taux_loyer.seuil_2),
            ),
        )

        # Taux famille T_F (arrêté du 27 sept. 2019, art. 14)
        tf_node = p.taux_famille
        tf = where(
            nb_pac == 0,
            where(est_couple, tf_node.couple, tf_node.seul),
            where(
                nb_pac == 1,
                tf_node.pac_1,
                where(
                    nb_pac == 2,
                    tf_node.pac_2,
                    where(
                        nb_pac == 3,
                        tf_node.pac_3,
                        where(
                            nb_pac == 4,
                            tf_node.pac_4,
                            where(
                                nb_pac == 5,
                                tf_node.pac_5,
                                tf_node.pac_6
                                + (nb_pac - 6) * tf_node.par_pac_supplementaire,
                            ),
                        ),
                    ),
                ),
            ),
        )
        tp = tf + tl

        # Abattement R_0 (arrêté du 27 sept. 2019, art. 15)
        r0_node = p.abattement_r0
        r0 = where(
            nb_pac == 0,
            where(est_couple, r0_node.couple, r0_node.seul),
            where(
                nb_pac == 1,
                r0_node.pac_1,
                where(
                    nb_pac == 2,
                    r0_node.pac_2,
                    where(
                        nb_pac == 3,
                        r0_node.pac_3,
                        where(
                            nb_pac == 4,
                            r0_node.pac_4,
                            where(
                                nb_pac == 5,
                                r0_node.pac_5,
                                r0_node.pac_6
                                + (nb_pac - 6) * r0_node.par_pac_supplementaire,
                            ),
                        ),
                    ),
                ),
            ),
        )

        ressources = famille("apl_base_ressources", period)
        rp = max_(ressources - r0, 0.0)
        pp = p0 + tp * rp

        apl_brut = max_(l_plus_c - pp - p.minoration_forfaitaire, 0.0)
        apl_net = apl_brut * (1.0 - p.taux_crds)
        return where(loyer_mensuel > 0.0, apl_net, 0.0)
