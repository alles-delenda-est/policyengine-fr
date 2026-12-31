from policyengine_fr.model_api import *


class majoration_vie_autonome(Variable):
    value_type = float
    entity = Individu
    label = "Majoration pour la vie autonome (MVA)"
    unit = EUR
    documentation = (
        "Montant mensuel fixe versé en plus de l'AAH (CSS art. L821-1-2) à une personne dont le "
        "taux d'incapacité est d'au moins 80 %, qui reçoit l'AAH à taux plein ou en complément "
        "d'une pension d'invalidité, reçoit une aide au logement et n'a pas de revenu "
        "d'activité. Exonérée d'impôt sur le revenu et de CSG.\n\n"
        "Simplifications : le logement indépendant est supposé dès lors que la famille reçoit "
        "l'APL ; l'AAH qui complète une pension de retraite ou une rente d'accident du travail, et l'allocation "
        "supplémentaire d'invalidité, n'ouvrent pas droit ici ; le complément de ressources "
        "(179,31 €, fermé aux nouveaux bénéficiaires depuis décembre 2019) n'est pas modélisé ; "
        "l'absence de revenu d'activité est jugée sur l'année, et non mois par mois, et sur les seuls "
        "salaires (le modèle n'a pas de revenu d'indépendant) ; l'APL n'est attribuée qu'à la famille de la "
        "personne de référence du ménage, donc un colocataire qui n'est pas cette personne n'a jamais la majoration ; "
        "elle compte dans les ressources du RSA et de la prime d'activité, pas dans celles de l'ASPA."
    )
    definition_period = MONTH
    reference = [
        "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000038834491",
        "https://www.service-public.gouv.fr/particuliers/vosdroits/F2914",
    ]

    def formula(individu, period, parameters):
        p = parameters(period).gov.cnaf.prestations.aah
        annee = period.this_year
        aah = individu("aah", period)
        # With a disability pension, any top-up counts: the full rate is asked of the others only
        pension = individu("pension_invalidite", annee) > 0
        taux_plein = (aah > 0) & (pension | (aah >= p.montant - 0.01))
        sans_activite = (
            individu("salaire_brut", annee) + individu("salaire_declare", annee) <= 0
        )
        aide_logement = (individu.famille("apl", period) > 0) & individu.has_role(
            Famille.PARENT
        )
        droit = (
            individu("incapacite_80_pour_cent", annee)
            & taux_plein
            & sans_activite
            & aide_logement
            & not_(individu("en_etablissement_60_jours", annee))
        )
        return where(droit, p.majoration_vie_autonome, 0)
