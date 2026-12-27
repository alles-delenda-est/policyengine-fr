from policyengine_fr.model_api import *


class cehr(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Contribution exceptionnelle sur les hauts revenus (CEHR)"
    unit = EUR
    documentation = (
        "Contribution exceptionnelle sur les hauts revenus (CGI art. 223 "
        "sexies, alignée sur le coin marginal supérieur de `budget_fr_sim_test` "
        "`src/engine/ir-tranches.js`) : barème progressif appliqué au revenu "
        "fiscal de référence — 3 % de 250 k€ à 500 k€ et 4 % au-delà pour un "
        "déclarant seul ; 3 % de 500 k€ à 1 M€ et 4 % au-delà pour un couple "
        "soumis à imposition commune. Hors lissage interannuel (II de l'art. "
        "223 sexies, modèle statique mono-période)."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000025049309"

    def formula(foyer_fiscal, period, parameters):
        rfr = foyer_fiscal("revenu_fiscal_de_reference", period)
        nb_declarants = foyer_fiscal.nb_persons(FoyerFiscal.DECLARANT)
        p = parameters(period).gov.dgfip.cehr
        return where(
            nb_declarants >= 2,
            p.bareme_couple.calc(rfr),
            p.bareme_celibataire.calc(rfr),
        )


class pfu_ir(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Prélèvement forfaitaire unique — part impôt sur le revenu (12,8 %)"
    unit = EUR
    documentation = (
        "Part impôt sur le revenu (12,8 %, CGI art. 200 A) du prélèvement "
        "forfaitaire unique sur les revenus de capitaux mobiliers et "
        "plus-values mobilières (`revenus_capital`). Les produits exonérés "
        "d'impôt sur le revenu (`revenus_capital_exoneres_ir`) n'entrent pas "
        "dans cette assiette. Les prélèvements sociaux "
        "de 17,2 % sont comptabilisés dans `prelevements_sociaux_patrimoine`."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000036386538"

    def formula(foyer_fiscal, period, parameters):
        capital = foyer_fiscal.sum(foyer_fiscal.members("revenus_capital", period))
        taux = parameters(period).gov.dgfip.pfu.taux_ir
        return capital * taux


class plus_values_immobilieres_base_ps(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Plus-values immobilières soumises aux prélèvements sociaux (après abattement PS)"
    unit = EUR
    documentation = (
        "Assiette des prélèvements sociaux sur les plus-values immobilières : "
        "plus-value brute × (1 − abattement pour durée de détention propre aux "
        "prélèvements sociaux, exonération totale après 30 ans contre 22 ans "
        "pour l'IR ; CGI art. 150 VC). Si seule la plus-value nette "
        "(`plus_values_immobilieres`) est saisie, sans brute, elle sert "
        "d'assiette (simplification : l'abattement PS, plus lent, est alors "
        "assimilé à l'abattement IR)."
    )
    definition_period = YEAR

    def formula(foyer_fiscal, period, parameters):
        brute = max_(foyer_fiscal("plus_value_immobiliere_brute", period), 0)
        duree = max_(foyer_fiscal("duree_detention_plus_value", period), 0)
        pv = parameters(period).gov.dgfip.plus_values_immobilieres
        abattement = min_(pv.abattement_duree_ps.calc(duree), 1)
        net_saisie = foyer_fiscal("plus_values_immobilieres", period)
        return where(brute > 0, brute * (1 - abattement), net_saisie)


class plus_value_immobiliere_realisee(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Plus-value immobilière effectivement encaissée (revenu du ménage)"
    unit = EUR
    documentation = (
        "Montant de plus-value immobilière ajouté au revenu disponible : la "
        "plus-value brute si elle est saisie (gain réellement encaissé, quelle "
        "que soit la part exonérée par l'abattement), sinon la plus-value nette "
        "saisie (`plus_values_immobilieres`)."
    )
    definition_period = YEAR

    def formula(foyer_fiscal, period, parameters):
        brute = max_(foyer_fiscal("plus_value_immobiliere_brute", period), 0)
        return where(brute > 0, brute, foyer_fiscal("plus_values_immobilieres", period))


class surtaxe_plus_values_immobilieres(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Taxe sur les plus-values immobilières élevées (CGI art. 1609 nonies G)"
    unit = EUR
    documentation = (
        "Surtaxe due lorsque la plus-value imposable à l'IR (après abattement "
        "pour durée de détention) dépasse 50 000 € : 2 % à 6 % de la totalité "
        "de la plus-value selon la tranche, avec lissage dans les 10 000 "
        "premiers euros de chaque tranche (taux × PV − (seuil + 10 000 − PV) × "
        "coefficient). Le seuil s'apprécie par cédant : la plus-value du foyer "
        "est répartie à parts égales entre ses déclarants (BOFiP "
        "BOI-RFPI-TPVIE-20, § 40 : un couple marié dont la plus-value est de "
        "90 000 € n'est pas redevable). Simplifications : une cession par an ; "
        "quotes-parts égales même pour un bien propre d'un seul époux (surtaxe "
        "alors sous-estimée) ; pas de distinction des terrains à bâtir, que "
        "l'art. 1609 nonies G exclut de la surtaxe."
    )
    definition_period = YEAR
    reference = "https://bofip.impots.gouv.fr/bofip/8597-PGP.html/identifiant=BOI-RFPI-TPVIE-20-20230718"

    def formula(foyer_fiscal, period, parameters):
        s = parameters(period).gov.dgfip.plus_values_immobilieres.surtaxe
        nb_declarants = max_(foyer_fiscal.nb_persons(FoyerFiscal.DECLARANT), 1)
        part = foyer_fiscal("plus_values_immobilieres", period) / nb_declarants

        taux = part * 0
        coefficient = part * 0
        seuil = part * 0
        for t, r, c in zip(
            s.taux.thresholds, s.taux.amounts, s.coefficient_lissage.amounts
        ):
            dans_tranche = part > t
            taux = where(dans_tranche, r, taux)
            coefficient = where(dans_tranche, c, coefficient)
            seuil = where(dans_tranche, t, seuil)
        fin_lissage = seuil + s.largeur_lissage
        lissage = where(part <= fin_lissage, (fin_lissage - part) * coefficient, 0)
        surtaxe_part = where(taux > 0, max_(taux * part - lissage, 0), 0)
        return surtaxe_part * nb_declarants


class impot_plus_values_immobilieres(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Impôt sur le revenu sur les plus-values immobilières (19 % + surtaxe)"
    unit = EUR
    documentation = (
        "Impôt sur le revenu forfaitaire au taux de 19 % (CGI art. 200 B ; "
        "ligne `gains_ir` du scénario S2 de LVTShift) sur les plus-values "
        "immobilières imposables des particuliers, majoré de la taxe sur les "
        "plus-values immobilières élevées (`surtaxe_plus_values_immobilieres`, "
        "CGI art. 1609 nonies G)."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000025049174"

    def formula(foyer_fiscal, period, parameters):
        pv = foyer_fiscal("plus_values_immobilieres", period)
        taux = parameters(period).gov.dgfip.plus_values_immobilieres.taux_ir
        surtaxe = foyer_fiscal("surtaxe_plus_values_immobilieres", period)
        return pv * taux + surtaxe


class prelevements_sociaux_patrimoine(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Prélèvements sociaux sur les revenus du patrimoine et du capital"
    unit = EUR
    documentation = (
        "Prélèvements sociaux sur les revenus du capital financier, les revenus "
        "fonciers nets et les plus-values immobilières imposables (CSS art. "
        "L136-6 à L136-8 et CGI art. 235 ter ; lignes `gains_ps` et "
        "`rents_ps + rents_csg` de LVTShift). Taux global de 17,2 % (CSG 9,2 % "
        "+ CRDS 0,5 % + prélèvement de solidarité 7,5 %) de 2018 à 2025 ; à "
        "compter du 1er janvier 2026 (LFSS 2026, loi n° 2025-1403 art. 12), "
        "porté à 18,6 % (CSG 10,6 %) sur les produits de placement financier "
        "(`revenus_capital`), tandis que les revenus fonciers nus et les "
        "plus-values immobilières demeurent à 17,2 % (`taux_immobilier`). Les "
        "produits exonérés d'IR (`revenus_capital_exoneres_ir`) restent aussi à "
        "17,2 % (`taux_epargne_exoneree_ir`) : c'est la règle pour l'assurance-vie, le PEL et le CEL ; les "
        "gains de PEA et d'épargne salariale, relevés à 18,6 % en 2026, sont "
        "donc légèrement sous-taxés à partir de cette date."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000053265282"

    def formula(foyer_fiscal, period, parameters):
        capital = foyer_fiscal.sum(foyer_fiscal.members("revenus_capital", period))
        exonere_ir = foyer_fiscal.sum(
            foyer_fiscal.members("revenus_capital_exoneres_ir", period)
        )
        foncier = foyer_fiscal("revenus_fonciers_nets", period)
        # Assiette PS propre (abattement pour durée de détention plus lent que l'IR).
        pv = foyer_fiscal("plus_values_immobilieres_base_ps", period)
        p = parameters(period).gov.urssaf.patrimoine
        return (
            capital * p.taux_global
            + exonere_ir * p.taux_epargne_exoneree_ir
            + (foncier + pv) * p.taux_immobilier
        )


def ifi_due(assiette, p):
    """IFI dû sur une assiette nette taxable (`p` : paramètres `gov.dgfip.ifi`)."""
    brut = p.bareme.calc(assiette)
    decote = where(
        (assiette > p.seuil_imposition) & (assiette < p.decote_seuil),
        max_(p.decote_base - p.decote_taux * assiette, 0),
        0,
    )
    return where(assiette > p.seuil_imposition, max_(brut - decote, 0), 0)


class ifi(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Impôt sur la fortune immobilière (IFI)"
    unit = EUR
    documentation = (
        "Impôt sur la fortune immobilière (CGI art. 964 à 977 ; ligne `ifi` "
        "des scénarios S2_IFI et S3_IFI de LVTShift). Assiette égale à la "
        "résidence principale après abattement de 30 % (art. 973 I) augmentée "
        "des autres biens immobiliers nets, moins les `dettes_immobilieres` saisies "
        "(art. 974) et corrigée de `ecart_assiette_ifi` ; assujettissement lorsque l'assiette "
        "excède strictement 1 300 000 € (art. 964), barème progressif dès "
        "800 000 € (0,50 % à 1,50 %), et décote `17 500 − 1,25 % × assiette` "
        "entre 1,3 M€ (exclu) et 1,4 M€ (art. 977 II). Hors plafonnement IFI à "
        "75 % des revenus (art. 979)."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000036385056"

    def formula(foyer_fiscal, period, parameters):
        rp = foyer_fiscal("patrimoine_immobilier_residence_principale", period)
        autre = foyer_fiscal("patrimoine_immobilier_autre", period)
        p = parameters(period).gov.dgfip.ifi

        dettes = foyer_fiscal("dettes_immobilieres", period)
        ecart = foyer_fiscal("ecart_assiette_ifi", period)
        assiette = max_(
            rp * (1 - p.abattement_residence_principale) + autre - dettes + ecart, 0
        )
        return ifi_due(assiette, p)
