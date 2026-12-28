from policyengine_fr.model_api import *


class revenus_capital(Variable):
    value_type = float
    entity = Individu
    label = "Revenus de capitaux mobiliers et plus-values mobilières (assiette PFU)"
    unit = EUR
    documentation = (
        "Revenus financiers annuels bruts soumis de plein droit au prélèvement "
        "forfaitaire unique (PFU / flat tax : 12,8 % d'IR + 17,2 % de "
        "prélèvements sociaux = 30 %, CGI art. 200 A) : dividendes, intérêts "
        "et plus-values de cession de valeurs mobilières. Les produits soumis "
        "aux seuls prélèvements sociaux se saisissent dans "
        "`revenus_capital_exoneres_ir`."
    )
    definition_period = YEAR


class revenus_capital_exoneres_ir(Variable):
    value_type = float
    entity = Individu
    label = "Revenus du capital soumis aux seuls prélèvements sociaux dans l'année"
    unit = EUR
    documentation = (
        "Produits financiers annuels qui supportent les prélèvements sociaux "
        "mais, l'année où ils sont perçus, ni le PFU ni le barème. Exonérés "
        "d'IR : gains des PEA de plus de cinq ans (CGI art. 157, 5° bis), PEL "
        "et CEL ouverts avant 2018 (PEL : les douze premières années seulement, "
        "CGI art. 157, 9° bis), épargne salariale. IR différé jusqu'au "
        "retrait : intérêts des fonds en euros d'assurance-vie (CGI art. "
        "125-0 A), dont l'impôt au retrait n'est pas modélisé. Les livrets réglementés (livret A, LDDS, "
        "LEP), exonérés de tout prélèvement, n'y figurent pas. Ces revenus "
        "n'entrent ni dans `pfu_ir`, ni dans le revenu fiscal de référence."
    )
    definition_period = YEAR


class revenus_fonciers_bruts(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Revenus fonciers bruts (loyers hors charges)"
    unit = EUR
    documentation = (
        "Recettes locatives annuelles brutes issues de la location nue du "
        "foyer fiscal (CGI art. 14 à 33 quinquies ; périmètre S3 de LVTShift)."
    )
    definition_period = YEAR


class charges_foncieres_reelles(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Charges foncières déductibles au régime réel"
    unit = EUR
    documentation = (
        "Charges foncières déductibles au régime réel d'imposition des revenus "
        "fonciers (CGI art. 31 : travaux, frais de gestion, intérêts d'emprunt, "
        "taxe foncière)."
    )
    definition_period = YEAR


class regime_micro_foncier(Variable):
    value_type = bool
    entity = FoyerFiscal
    label = "Application du régime micro-foncier (abattement de 30 % jusqu'à 15 000 €)"
    default_value = True
    documentation = (
        "Indique si le foyer relève de plein droit du régime micro-foncier "
        "(abattement forfaitaire de 30 % lorsque les recettes locatives brutes "
        "n'excèdent pas 15 000 €, CGI art. 32), sauf option pour le régime réel."
    )
    definition_period = YEAR


class plus_value_immobiliere_brute(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Plus-value immobilière brute (avant abattement pour durée de détention)"
    unit = EUR
    documentation = (
        "Plus-value immobilière brute réalisée par le foyer fiscal hors résidence "
        "principale (prix de cession − prix d'acquisition majoré, CGI art. 150 V "
        "à 150 VB), avant abattement pour durée de détention. Saisie avec "
        "`duree_detention_plus_value`, elle permet de calculer séparément les "
        "bases IR et prélèvements sociaux (CGI art. 150 VC). Si elle est nulle, "
        "le modèle utilise directement `plus_values_immobilieres` saisie nette."
    )
    definition_period = YEAR


class duree_detention_plus_value(Variable):
    value_type = int
    entity = FoyerFiscal
    label = "Durée de détention du bien cédé (années pleines)"
    unit = "year"
    documentation = (
        "Nombre d'années pleines de détention du bien cédé, décomptées par "
        "périodes de douze mois de la date d'acquisition à la date de cession "
        "(BOFiP BOI-RFPI-PVI-20-20)."
    )
    definition_period = YEAR


class plus_values_immobilieres(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Plus-values immobilières imposables à l'IR (nettes d'abattement pour durée de détention)"
    unit = EUR
    documentation = (
        "Plus-values immobilières nettes imposables à l'impôt sur le revenu "
        "réalisées par le foyer fiscal hors résidence principale (CGI art. 150 U "
        "à 150 VH ; périmètre S2 de LVTShift), soumises au taux forfaitaire d'IR "
        "de 19 % et à la surtaxe de l'art. 1609 nonies G. Calculée à partir de "
        "`plus_value_immobiliere_brute` × (1 − abattement IR pour durée de "
        "détention) ; peut aussi être saisie directement (montant net), auquel "
        "cas elle sert aussi d'assiette aux prélèvements sociaux faute de brute. "
        "Saisir l'une OU l'autre : si les deux sont saisies, l'IR utilise la "
        "nette saisie mais les prélèvements sociaux et le revenu disponible "
        "utilisent la brute."
    )
    definition_period = YEAR

    def formula(foyer_fiscal, period, parameters):
        brute = foyer_fiscal("plus_value_immobiliere_brute", period)
        duree = foyer_fiscal("duree_detention_plus_value", period)
        pv = parameters(period).gov.dgfip.plus_values_immobilieres
        abattement = min_(pv.abattement_duree_ir.calc(max_(duree, 0)), 1)
        return max_(brute, 0) * (1 - abattement)


class patrimoine_immobilier_residence_principale(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Valeur vénale nette de la résidence principale (assiette IFI avant abattement de 30 %)"
    unit = EUR
    documentation = (
        "Valeur vénale nette (dettes déductibles retranchées) de la résidence "
        "principale du foyer au 1er janvier, avant application de l'abattement "
        "légal de 30 % de l'article 973 I du CGI."
    )
    definition_period = YEAR


class patrimoine_immobilier_autre(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Autre patrimoine immobilier net imposable à l'IFI"
    unit = EUR
    documentation = (
        "Valeur nette taxable au 1er janvier des biens et droits immobiliers "
        "du foyer autres que la résidence principale (CGI art. 965)."
    )
    definition_period = YEAR


class dettes_immobilieres(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Dettes immobilières déductibles de l'IFI"
    unit = EUR
    documentation = (
        "Capital restant dû au 1er janvier sur les emprunts qui ont financé les "
        "biens immobiliers du foyer, déductible de l'assiette de l'IFI (CGI art. "
        "974). À saisir seulement si les valeurs de patrimoine immobilier sont "
        "brutes de ces emprunts. Les limites de l'art. 974 (prêts in fine, prêts "
        "familiaux, patrimoines de plus de 5 M€) ne sont pas appliquées. Vaut 0 par défaut ; les impôts locaux et les "
        "droits de mutation, assis sur la valeur brute, n'en dépendent pas."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/id/LEGISCTA000036385052/"


class ecart_assiette_ifi(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Écart d'assiette de l'IFI (calage de la population seulement)"
    unit = EUR
    documentation = (
        "Montant, positif ou négatif, ajouté à l'assiette de l'IFI seule. Sert à la "
        "population de ménages, dont les assiettes sont mises au niveau publié par "
        "tranche (DGFiP) sans modifier les valeurs qui portent les impôts locaux et les "
        "droits de mutation. Sans base légale. L'impôt publié étant net des dons (CGI "
        "art. 978) et du plafonnement (art. 979), l'écart les absorbe ; il reste fixe en "
        "euros dans une réforme. Vaut 0 par défaut : ne pas saisir pour un cas type."
    )
    definition_period = YEAR


class taxe_fonciere_locale(Variable):
    value_type = float
    entity = Menage
    label = "Taxe foncière locale (parts commune, EPCI et syndicats, hors frais d'État)"
    unit = EUR
    documentation = (
        "Montant annuel des cotisations locales de taxe foncière (TFPB/TFPNB : "
        "commune, intercommunalité, syndicats, GEMAPI) acquittées par le "
        "ménage propriétaire avant application des frais de gestion de l'État "
        "de 3 % (CGI art. 1641 ; périmètre S1 de LVTShift)."
    )
    definition_period = YEAR


class thrs_locale(Variable):
    value_type = float
    entity = Menage
    label = "Taxe d'habitation sur les résidences secondaires (parts locales, hors frais d'État)"
    unit = EUR
    documentation = (
        "Montant annuel local de la taxe d'habitation sur les résidences "
        "secondaires (commune, EPCI, majoration zone tendue art. 1407 ter CGI) "
        "avant les frais de gestion de l'État de 3 % (périmètre S1 de LVTShift)."
    )
    definition_period = YEAR


class valeur_terrain_imposable(Variable):
    value_type = float
    entity = Menage
    label = "Valeur vénale du terrain nu imposable du ménage (assiette LVT / TVTN)"
    unit = EUR
    documentation = (
        "Valeur vénale du foncier bâti et constructible détenu par le ménage "
        "(hors terres agricoles et naturelles exonérées, décision D6 de "
        "LVTShift). Sert d'assiette à `taxe_valeur_sol` dans les réformes de "
        "remplacement à rendement égal S1 à S3_IFI."
    )
    definition_period = YEAR
