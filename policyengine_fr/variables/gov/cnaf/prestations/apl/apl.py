import numpy as np

from policyengine_fr.model_api import *


class apl(Variable):
    value_type = float
    entity = Famille
    label = "Aide personnalisée au logement (APL)"
    unit = EUR
    documentation = (
        "Aide personnalisée au logement mensuelle en secteur locatif ordinaire "
        "(CCH art. L821-1, D823-16 et D823-17 ; arrêté du 27 septembre 2019 modifié) :\n\n"
        "    apl = floor(max(max(L + C - (P_0 + T_p * max(ceil(R / 100) * 100 - R_0, 0)), 0) * c_deg - m_f, 0) * (1 - taux_crds))\n\n"
        "où L = min(loyer, L_plafond(zone, composition)), C est le forfait de charges, "
        "P_0 = max(plancher, taux * (L + C)), T_p = T_F + T_L(L / L_R), c_deg est le "
        "coefficient de dégressivité/suppression des hauts loyers (art. 10), m_f = 5 €/mois, "
        "et R est la base ressources annuelle nette catégorielle. Attribuée à la seule "
        "famille de la `personne_de_reference` du ménage pour éviter tout double compte "
        "lorsqu'un ménage héberge plusieurs familles.\n\n"
        "Simplifications MVP (documentées dans `modelled_policies.yaml`) : "
        "barèmes couvrant 2024–2025 jusqu'à la revalorisation du 1er octobre 2025 "
        "(la revalorisation du 1er octobre 2026 n'est pas modélisée) ; tout ménage "
        "locataire est traité comme occupant un logement conventionné ouvrant droit "
        "à l'APL (le seuil de versement de 10 € des ALS/ALF prévu à l'art. D823-16 "
        "du CCH et à l'arrêté du 27 septembre 2019 n'est pas appliqué) ; ressources "
        "lissées de l'année N (`apl_base_ressources`) au lieu des douze derniers mois "
        "réactualisés trimestriellement, sans neutralisation des ressources RSA / "
        "chômage non indemnisé ou ASS / congé parental (art. R822-15 et R822-17), "
        "sans abattement chômage indemnisé de 30 % (art. R822-14), forfait étudiant "
        "ni abattement double activité ; personnes "
        "à charge restreintes aux seuls enfants (`Famille.ENFANT`) de moins de 21 ans "
        "(hors ascendants ≥ 65 ans et parents invalides de l'art. R823-4) ; sans "
        "exonération de dégressivité pour bénéficiaires AAH/AEEH (art. D823-16) ; "
        "sans arrondis intermédiaires R_L (2 déc. en %) et T_L (3 déc. en %) ; secteur "
        "locatif ordinaire nu en métropole uniquement (toutes locations traitées "
        "comme non meublées sans abattement du 2/3 pour location meublée du décret "
        "n° 2020-17 ; hors femme enceinte isolée assimilée couple, colocation, "
        "foyers/CROUS, accession sociale, DOM, revenus propres des personnes à charge, "
        "patrimoine > 30 000 € de l'art. R822-24 et réduction de loyer de solidarité HLM) ; "
        "toute valeur de `zone_apl` hors {1, 2, 3} se replie vers la zone 2."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038878905"

    def formula(famille, period, parameters):
        p = parameters(period).gov.cnaf.prestations.apl

        age = famille.members("age", period)
        est_enfant = famille.members.has_role(Famille.ENFANT)
        pac = est_enfant & (age >= 0) & (age < p.age_charge_maximum)
        nb_pac = famille.sum(pac)
        nb_parents = famille.nb_persons(Famille.PARENT)
        est_couple = (nb_parents >= 2) & (nb_pac == 0)

        # Rattachement au logement via la personne de référence du ménage (zéro double compte multi-familles).
        est_ref_menage = famille.any(
            famille.members.has_role(Menage.PERSONNE_DE_REFERENCE)
        )
        loyer_mensuel = max_(famille.max(famille.members.menage("loyer", period)), 0.0)
        zone = famille.max(famille.members.menage("zone_apl", period.this_year))

        def _par_comp(noeud):
            return where(
                nb_pac >= 1,
                noeud.une_personne_a_charge
                + (nb_pac - 1) * noeud.par_personne_supplementaire,
                where(est_couple, noeud.couple, noeud.seul),
            )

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

        # Loyer de référence L_R et taux complémentaire T_L (arrêté du 27 sept. 2019, art. 14)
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

        # Abattement R_0 et arrondi des ressources à la centaine d'euros supérieure (art. 15)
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

        ressources_brutes = famille("apl_base_ressources", period)
        ressources_centimes = (
            np.round(np.asarray(max_(ressources_brutes, 0.0), dtype=np.float64) * 100.0)
            / 100.0
        )
        ressources_arrondies = np.ceil(ressources_centimes / 100.0) * 100.0
        rp = max_(ressources_arrondies - r0, 0.0)
        pp = p0 + tp * rp

        apl_avant_minoration = max_(l_plus_c - pp, 0.0)

        # Dégressivité et suppression des loyers excessifs (arrêté du 27 sept. 2019, art. 10)
        deg = p.degressivite
        coef_deg = where(
            zone == 1,
            deg.zone_1.seuil_degressivite,
            where(
                zone == 3, deg.zone_3.seuil_degressivite, deg.zone_2.seuil_degressivite
            ),
        )
        coef_sup = where(
            zone == 1,
            deg.zone_1.seuil_suppression,
            where(
                zone == 3, deg.zone_3.seuil_suppression, deg.zone_2.seuil_suppression
            ),
        )
        seuil_deg = (
            np.round(np.asarray(coef_deg * plafond_loyer, dtype=np.float64) * 100.0)
            / 100.0
        )
        seuil_sup = (
            np.round(np.asarray(coef_sup * plafond_loyer, dtype=np.float64) * 100.0)
            / 100.0
        )
        coef_maintien = where(
            loyer_mensuel <= seuil_deg,
            1.0,
            max_((seuil_sup - loyer_mensuel) / max_(seuil_sup - seuil_deg, 1.0), 0.0),
        )

        apl_brut = max_(
            apl_avant_minoration * coef_maintien - p.minoration_forfaitaire, 0.0
        )
        crds = np.floor(apl_brut * p.taux_crds * 100.0) / 100.0
        apl_net = np.floor(max_(0.0, apl_brut - crds))
        return where(est_ref_menage & (loyer_mensuel > 0.0), apl_net, 0.0)
