from policyengine_fr.model_api import *
from policyengine_fr.variables.gov.dgfip.ir.salaire_imposable import (
    compute_salaire_taxable,
)


class aah(Variable):
    value_type = float
    entity = Individu
    label = "Allocation aux adultes handicapés (AAH)"
    unit = EUR
    documentation = (
        "AAH mensuelle (CSS art. L821-1 et s.) : complète les ressources de la personne "
        "jusqu'à un plafond, égal au montant maximal et relevé de moitié par enfant à "
        "charge (CSS art. D821-2), sans dépasser le montant maximal ni, avec une pension "
        "d'invalidité, la différence entre les deux. Individuelle depuis le 1er octobre 2023 : les revenus "
        "du conjoint ne comptent plus. Les revenus d'activité imposables (sans les heures "
        "supplémentaires ni les rémunérations exonérées d'impôt) sont retenus pour 20 % "
        "jusqu'à 0,3 SMIC brut et pour 60 % au-delà (CSS art. D821-9) ; les pensions, "
        "l'allocation chômage et les revenus du capital et fonciers imposables le sont en "
        "entier, moins les pensions alimentaires versées. Exonérée d'impôt sur le revenu et de CSG.\n\n"
        "Simplifications : revenus de l'année en cours ÷ 12, au lieu de l'avant-dernière "
        "année ou des trois derniers mois ; majoration pour la vie autonome à part "
        "(`majoration_vie_autonome`), complément de ressources non modélisé ; fin de l'AAH à l'âge de la retraite pour une incapacité de 50 à 79 % non modélisée, ni l'ouverture du droit dès 16 ans ; revenus avant la déduction de 10 % ; allocation chômage sans les abattements des revenus d'activité, qu'openfisca lui applique ; abattements propres aux ESAT et ancien calcul avec les revenus du conjoint non modélisés."
    )
    definition_period = MONTH
    reference = [
        "https://www.legifrance.gouv.fr/codes/id/LEGIARTI000006739685/",
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000023097737/2010-11-17/",
    ]

    def formula(individu, period, parameters):
        p = parameters(period).gov.cnaf.prestations.aah
        smic = parameters(period.this_year.start).gov.smic
        annee = period.this_year

        # Pay that is on the tax return only
        activite = compute_salaire_taxable(individu, annee) / 12
        seuil = p.abattement_activite.seuil_smic * smic.horaire_brut
        seuil = seuil * smic.heures_mensuelles
        sous_seuil = min_(activite, seuil)
        activite_retenue = (1 - p.abattement_activite.taux_sous_seuil) * sous_seuil + (
            1 - p.abattement_activite.taux_au_dela
        ) * (activite - sous_seuil)

        nb_declarants = individu.foyer_fiscal.nb_persons(FoyerFiscal.DECLARANT)
        foyer = where(
            individu.has_role(FoyerFiscal.DECLARANT),
            (
                individu.foyer_fiscal("revenus_fonciers_nets", annee)
                - individu.foyer_fiscal("pensions_alimentaires_versees", annee)
            )
            / max_(nb_declarants, 1),
            0,
        )
        autres = (
            individu("pension_retraite_declaree", annee)
            + individu("allocation_chomage_declaree", annee)
            + individu("pensions_alimentaires_percues", annee)
            + individu("revenus_capital", annee)
            + foyer
        ) / 12

        # The ceiling rises with the children of the recipient, not the amount
        famille = individu.famille
        age_enfants = famille.members("age", period)
        limite = parameters(period).gov.cnaf.prestations.af.age_limite
        enfants = famille.sum(
            famille.members.has_role(Famille.ENFANT)
            & (age_enfants >= 0)
            & (age_enfants < limite)
        )
        enfants = where(individu.has_role(Famille.PARENT), enfants, 0)
        plafond = p.montant * (1 + p.majoration_enfant * enfants)
        invalidite = individu("pension_invalidite", annee) / 12
        montant = min_(
            max_(plafond - activite_retenue - autres, 0),
            max_(p.montant - invalidite, 0),
        )
        en_etablissement = individu("en_etablissement_60_jours", annee)
        # A cap at 30 % of the full amount, not 30 % of what is due
        reduit = min_(montant, p.taux_en_etablissement * p.montant)
        montant = where(en_etablissement, reduit, montant)
        age_ok = individu("age", period) >= p.age_minimum
        return where(individu("handicap_aah", annee) & age_ok, montant, 0)
