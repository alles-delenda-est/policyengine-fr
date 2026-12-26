from policyengine_fr.model_api import *


class allocations_familiales(Variable):
    value_type = float
    entity = Famille
    label = "Allocations familiales"
    unit = EUR
    documentation = (
        "Allocations familiales mensuelles versées par la CAF/MSA à partir de "
        "deux enfants à charge (CSS art. L521-1 et s.). Le montant à taux plein "
        "vaut 0,32 BMAF pour deux enfants, majoré de 0,41 BMAF par enfant "
        "supplémentaire, plus une majoration de 0,16 BMAF par enfant ayant "
        "atteint 14 ans (l'aîné d'une famille de deux enfants n'y ouvre pas "
        "droit). Le montant est ensuite modulé selon les ressources annuelles "
        "(taux plein, moitié ou quart) en fonction de deux plafonds croissant "
        "avec le nombre d'enfants, avec application du complément dégressif "
        "(CSS art. D521-1, al. 3) lorsque le dépassement du plafond est "
        "inférieur à douze fois le montant mensuel modulé.\n\n"
        "Simplifications MVP: les ressources prises en compte sont la somme des "
        "salaires imposables et des pensions imposables (retraite + pensions "
        "alimentaires perçues après abattement de 10 %) de l'année courante (N) "
        "de l'allocataire et de son conjoint (revenus des enfants exclus), moins "
        "les `autres_deductions_ir` saisies, en "
        "lieu et place de la base ressources N-2 réelle "
        "(revenu net catégoriel de l'année N-2, art. R532-3 CSS). Les deux "
        "coïncident pour un revenu stable mais divergent pour tout ménage dont "
        "le revenu a changé d'une année sur l'autre. Métropole uniquement; "
        "garde alternée, forfait des 20 ans et plancher de versement non "
        "modélisés. La majoration pour âge est accordée dès le mois du "
        "quatorzième anniversaire, alors que le droit ne s'ouvre qu'à compter "
        "du mois suivant (un mois de majoration de trop par enfant, une seule "
        "fois)."
    )
    definition_period = MONTH
    reference = "https://www.service-public.fr/particuliers/vosdroits/F13213"

    def formula(famille, period, parameters):
        af = parameters(period).gov.cnaf.prestations.af
        bmaf = parameters(period).gov.cnaf.bmaf

        age = famille.members("age", period)
        est_enfant = famille.members.has_role(Famille.ENFANT)
        ouvre_droit = est_enfant & (age >= 0) & (age < af.age_limite)
        nb_enfants = famille.sum(ouvre_droit)

        # Montant de base (en BMAF): nul pour 1 enfant en droit en vigueur
        # (af.taux.enfant_1 = 0), 0,32 pour 2 enfants, + 0,41 par enfant au-delà.
        enfants_au_dela_de_deux = max_(nb_enfants - 2, 0)
        taux_2_et_plus = (
            af.taux.enfant_2 + af.taux.enfant_supplementaire * enfants_au_dela_de_deux
        )
        taux_base = where(nb_enfants == 1, af.taux.enfant_1, taux_2_et_plus)
        montant_base = bmaf * taux_base

        # Majoration pour âge (0,16 BMAF par enfant ayant atteint 14 ans).
        # Dans une famille de 2 enfants (ou d'1 seul enfant sous réforme 1er enfant),
        # l'aîné n'ouvre pas droit à la majoration: on en retire un.
        enfant_majore = ouvre_droit & (age >= af.majoration_age.age)
        nb_majores = famille.sum(enfant_majore)
        nb_majores = where(nb_enfants <= 2, max_(nb_majores - 1, 0), nb_majores)
        montant_majoration = bmaf * af.majoration_age.taux * nb_majores

        montant_plein = montant_base + montant_majoration

        # Modulation selon les ressources annuelles de l'allocataire et de son
        # conjoint uniquement (CSS art. R532-3 / D553-1) : les revenus propres
        # des enfants à charge sont exclus de la base ressources.
        individus = famille.members
        est_parent = individus.has_role(Famille.PARENT)
        salaires = famille.sum(
            where(est_parent, individus("salaire_imposable", period.this_year), 0)
        )
        # `pensions_imposables` est calculé au niveau du foyer fiscal (abattement
        # de 10 % plafonné par foyer) : il est réparti à parts égales entre les
        # seuls parents *déclarants* de ce foyer, de sorte qu'un couple marié/pacsé
        # compte la pension une fois, et que ni des enfants (déclarants par défaut
        # quand aucun foyer n'est saisi) ni des grands-parents ne diluent ou
        # n'ajoutent de part.
        pensions_foyer = individus.foyer_fiscal("pensions_imposables", period.this_year)
        parent_declarant = est_parent & individus.has_role(FoyerFiscal.DECLARANT)
        nb_parents_declarants = max_(individus.foyer_fiscal.sum(parent_declarant), 1)
        pensions = famille.sum(
            where(parent_declarant, pensions_foyer / nb_parents_declarants, 0)
        )
        autres_deductions = famille.sum(
            where(
                parent_declarant,
                individus.foyer_fiscal("autres_deductions_ir", period.this_year)
                / nb_parents_declarants,
                0,
            )
        )
        ressources = max_(salaires + pensions - autres_deductions, 0)
        plafond_1 = (
            af.plafonds.tranche_1_base + af.plafonds.majoration_par_enfant * nb_enfants
        )
        plafond_2 = (
            af.plafonds.tranche_2_base + af.plafonds.majoration_par_enfant * nb_enfants
        )
        coefficient = where(
            ressources <= plafond_1,
            af.modulation.tranche_1,
            where(
                ressources <= plafond_2,
                af.modulation.tranche_2,
                af.modulation.tranche_3,
            ),
        )
        montant_module = montant_plein * coefficient

        # Complément dégressif (CSS art. D521-1, al. 3) : lorsque les ressources
        # excèdent le plafond franchi d'un montant inférieur à 12 × montant_module,
        # un complément mensuel égal à (plafond + 12 × montant_module − ressources) / 12
        # lisse continûment le passage de taux plein → moitié et moitié → quart.
        depassement = where(
            ressources <= plafond_1,
            0,
            where(
                ressources <= plafond_2,
                ressources - plafond_1,
                ressources - plafond_2,
            ),
        )
        complement_degressif = where(
            (depassement > 0) & (coefficient < af.modulation.tranche_1),
            max_(montant_module - depassement / 12, 0),
            0,
        )

        # Versées uniquement à partir du nombre d'enfants minimum (2).
        eligible = nb_enfants >= af.nombre_enfants_minimum
        return where(eligible, montant_module + complement_degressif, 0)
