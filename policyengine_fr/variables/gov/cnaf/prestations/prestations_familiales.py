"""Income-tested family benefits other than the allocations familiales."""

from policyengine_fr.model_api import *


class ressources_prestations_familiales(Variable):
    value_type = float
    entity = Famille
    label = "Ressources retenues pour les prestations familiales"
    unit = EUR
    documentation = (
        "Ressources annuelles de l'allocataire et de son conjoint retenues pour les "
        "prestations familiales (CSS art. R532-3) : salaires et allocation chômage "
        "imposables, heures supplémentaires exonérées comprises, pensions, revenus du "
        "capital et fonciers imposables, moins les pensions alimentaires versées. Revenus "
        "de l'année en cours au lieu de l'avant-dernière ; revenus des enfants et "
        "plus-values non comptés."
    )
    definition_period = YEAR
    reference = "https://www.service-public.fr/particuliers/vosdroits/F13213"

    def formula(famille, period, parameters):
        individus = famille.members
        est_parent = individus.has_role(Famille.PARENT)
        salaires = famille.sum(
            where(
                est_parent,
                individus("salaire_imposable", period)
                + individus("heures_supplementaires_exonerees", period),
                0,
            )
        )
        # `pensions_imposables` est calculé au niveau du foyer fiscal (abattement
        # de 10 % plafonné par foyer) : il est réparti à parts égales entre les
        # seuls parents *déclarants* de ce foyer, de sorte qu'un couple marié/pacsé
        # compte la pension une fois, et que ni des enfants (déclarants par défaut
        # quand aucun foyer n'est saisi) ni des grands-parents ne diluent ou
        # n'ajoutent de part.
        pensions_foyer = individus.foyer_fiscal("pensions_imposables", period)
        parent_declarant = est_parent & individus.has_role(FoyerFiscal.DECLARANT)
        nb_parents_declarants = max_(individus.foyer_fiscal.sum(parent_declarant), 1)
        par_foyer = (
            pensions_foyer
            + individus.foyer_fiscal("revenus_fonciers_nets", period)
            - individus.foyer_fiscal("pensions_alimentaires_versees", period)
        ) / nb_parents_declarants
        capital = famille.sum(
            where(est_parent, individus("revenus_capital", period), 0)
        )
        return max_(
            salaires + capital + famille.sum(where(parent_declarant, par_foyer, 0)), 0
        )


class parent_isole_ou_biactif(Variable):
    value_type = bool
    entity = Famille
    label = "Parent isolé ou couple avec deux revenus professionnels"
    documentation = (
        "Vrai pour un parent seul, ou pour un couple dont chaque membre a un revenu "
        "professionnel net imposable d'au moins 13,6 % du plafond annuel de la sécurité "
        "sociale (CSS art. R522-2 ; le seuil de 12 fois la BMAF ne vaut plus depuis novembre "
        "2011). L'allocation chômage est comptée. Relève les plafonds de ressources."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000046499019"

    def formula(famille, period, parameters):
        p = parameters(period).gov
        seuil = (
            p.cnaf.prestations.plafonds_familiaux.seuil_biactivite_pass
            * p.urssaf.plafond_securite_sociale
        )
        actifs = famille.members("salaire_imposable", period) >= seuil
        actifs = famille.sum(actifs & famille.members.has_role(Famille.PARENT))
        return (famille.nb_persons(Famille.PARENT) <= 1) | (actifs >= 2)


def _plafond(famille, period, p, nb_enfants, base, majoration):
    """Income ceiling (CSS art. R522-2)."""
    enfants = p.majoration_enfants_1_2 * min_(
        nb_enfants, 2
    ) + p.majoration_enfants_3_plus * max_(nb_enfants - 2, 0)
    deux_revenus = famille("parent_isole_ou_biactif", period.this_year)
    return base * (1 + enfants) + where(deux_revenus, majoration, 0)


def _enfants(famille, period, debut, fin):
    """Children of the family aged ``debut`` to ``fin`` - 1."""
    age = famille.members("age", period)
    est_enfant = famille.members.has_role(Famille.ENFANT)
    return famille.sum(est_enfant & (age >= debut) & (age < fin))


class complement_familial_non_majore(Variable):
    value_type = float
    entity = Famille
    label = "Complément familial, avant majoration"
    unit = EUR
    documentation = (
        "Complément familial au taux de base : trois enfants à charge ou plus, tous âgés "
        "de 3 à 20 ans, sous un plafond de ressources (CSS art. L522-1, R522-1 et "
        "R522-2), avec un montant différentiel juste au-dessus. C'est ce montant, sans "
        "la majoration, que comptent le RSA et la prime d'activité. Un enfant de moins de "
        "3 ans l'exclut toujours (lettre de l'art. L522-1) ; openfisca ne l'exclut que si "
        "la PAJE est versée."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000046499019"

    def formula(famille, period, parameters):
        p = parameters(period).gov.cnaf
        cf, plafonds = (
            p.prestations.complement_familial,
            p.prestations.plafonds_familiaux,
        )
        eligible = (
            _enfants(famille, period, cf.age_minimum, cf.age_limite)
            >= cf.nombre_enfants_minimum
        ) & (_enfants(famille, period, 0, cf.age_minimum) == 0)
        plafond = _plafond(
            famille,
            period,
            plafonds,
            _enfants(famille, period, 0, cf.age_limite),
            plafonds.base,
            plafonds.biactif_isole,
        )
        montant = p.bmaf * cf.taux
        ressources = famille("ressources_prestations_familiales", period.this_year)
        montant = montant - max_(ressources - plafond, 0) / 12
        return where(eligible, max_(montant, 0), 0)


class complement_familial(Variable):
    value_type = float
    entity = Famille
    label = "Complément familial"
    unit = EUR
    documentation = (
        "`complement_familial_non_majore`, porté au taux majoré quand les ressources ne "
        "dépassent pas la moitié du plafond (CSS art. L522-3 et D522-2)."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038249420/2022-09-27/"

    def formula(famille, period, parameters):
        p = parameters(period).gov.cnaf
        cf, plafonds = (
            p.prestations.complement_familial,
            p.prestations.plafonds_familiaux,
        )
        base = famille("complement_familial_non_majore", period)
        plafond = _plafond(
            famille,
            period,
            plafonds,
            _enfants(famille, period, 0, cf.age_limite),
            plafonds.base,
            plafonds.biactif_isole,
        )
        ressources = famille("ressources_prestations_familiales", period.this_year)
        majore = (base > 0) & (ressources <= cf.part_plafond_majore * plafond)
        return where(majore, p.bmaf * cf.taux_majore, base)


class paje_base(Variable):
    value_type = float
    entity = Famille
    label = "Allocation de base de la PAJE"
    unit = EUR
    documentation = (
        "Allocation de base de la prestation d'accueil du jeune enfant : une par famille "
        "ayant un enfant de moins de 3 ans, à taux plein ou partiel selon les ressources "
        "(CSS art. L531-3 et D531-3). Les plafonds sont ceux des enfants nés depuis avril "
        "2018. Prime à la naissance, complément de garde et PreParE non modélisés."
    )
    definition_period = MONTH
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000036852559/2018-04-01/"

    def formula(famille, period, parameters):
        p = parameters(period).gov.cnaf
        paje, plafonds = p.prestations.paje_base, p.prestations.plafonds_familiaux
        enfants = _enfants(famille, period, 0, p.prestations.af.age_limite)
        plein = _plafond(
            famille, period, plafonds, enfants, plafonds.base, plafonds.biactif_isole
        )
        partiel = _plafond(
            famille,
            period,
            plafonds,
            enfants,
            plafonds.paje_partiel_base,
            plafonds.paje_partiel_biactif_isole,
        )
        ressources = famille("ressources_prestations_familiales", period.this_year)
        taux = where(
            ressources <= plein,
            paje.taux_plein,
            where(ressources <= partiel, paje.taux_partiel, 0),
        )
        return where(
            _enfants(famille, period, 0, paje.age_limite) >= 1, p.bmaf * taux, 0
        )


class allocation_rentree_scolaire(Variable):
    value_type = float
    entity = Famille
    label = "Allocation de rentrée scolaire (ARS)"
    unit = EUR
    documentation = (
        "Allocation versée chaque année en août pour chaque enfant scolarisé de 6 à 17 "
        "ans, sous un plafond de ressources, avec un montant différentiel juste au-dessus "
        "(CSS art. L543-1, R543-2 et D543-1). Âges au 31 décembre, sauf la limite de 18 ans, "
        "appréciée en septembre. Tous les enfants de ces âges sont pris comme scolarisés ; "
        "ceux qui ont 6 ans en janvier suivant ne sont pas comptés."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000026087214"

    def formula(famille, period, parameters):
        rentree = period.first_month.offset(7, "month")
        decembre = period.first_month.offset(11, "month")
        p = parameters(rentree).gov.cnaf
        ars = p.prestations.ars
        # Due until 18, reached after 15 September
        septembre = period.first_month.offset(8, "month")
        membres = famille.members
        lyceens = famille.sum(
            membres.has_role(Famille.ENFANT)
            & (membres("age", decembre) >= ars.age_lycee)
            & (membres("age", septembre) < ars.age_limite)
        )
        montant = p.bmaf * (
            ars.taux_primaire
            * _enfants(famille, decembre, ars.age_primaire, ars.age_college)
            + ars.taux_college
            * _enfants(famille, decembre, ars.age_college, ars.age_lycee)
            + ars.taux_lycee * lyceens
        )
        enfants = _enfants(famille, decembre, 0, p.prestations.af.age_limite)
        plafond = ars.plafond * (1 + ars.majoration_enfant * enfants)
        ressources = famille("ressources_prestations_familiales", period)
        montant = max_(montant - max_(ressources - plafond, 0), 0)
        return where(montant >= ars.montant_minimum_verse, montant, 0)
