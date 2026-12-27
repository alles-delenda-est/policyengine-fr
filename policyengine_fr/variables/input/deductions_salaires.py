from policyengine_fr.model_api import *


class heures_supplementaires(Variable):
    value_type = float
    entity = Individu
    label = "Heures supplémentaires et jours de RTT rachetés"
    unit = EUR
    documentation = (
        "Part du salaire déclaré (`salaire_declare`) qui rémunère des heures "
        "supplémentaires ou complémentaires, ou des jours de repos rachetés (cases 1GH "
        "à 1JH). Exonérée d'impôt sur le revenu dans la limite de 7 500 € par an (CGI "
        "art. 81 quater), mais comptée dans le revenu fiscal de référence (CGI art. "
        "1417, IV) et dans les ressources des allocations familiales et de l'APL. Déjà "
        "comprise dans `salaire_brut`. Vaut 0 par défaut."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/id/LEGISCTA000006179577/"


class remunerations_exonerees_ir(Variable):
    value_type = float
    entity = Individu
    label = "Rémunérations soumises à la CSG mais non déclarées à l'impôt"
    unit = EUR
    documentation = (
        "Part du salaire (`salaire_declare`) qui supporte la CSG sans figurer dans les "
        "salaires imposables : intéressement et participation placés sur un plan "
        "d'épargne (CGI art. 81, 18° bis), abondement de l'employeur, prime de partage "
        "de la valeur exonérée... Ni imposée, ni comptée dans le revenu fiscal de "
        "référence (la prime de partage de la valeur devrait l'être). Déjà comprise "
        "dans `salaire_brut` ; `revenu_disponible` n'est pas modifié. Vaut 0 par défaut."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/id/LEGISCTA000006179577/"


class frais_reels(Variable):
    value_type = float
    entity = Individu
    label = "Frais professionnels réels"
    unit = EUR
    documentation = (
        "Frais professionnels qu'un salarié peut déduire pour leur montant réel (cases "
        "1AK à 1DK) à la place de la déduction forfaitaire de 10 % (CGI art. 83, 3°). Le "
        "modèle retient la plus avantageuse des deux. Vaut 0 par défaut."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000032701943"


class versements_epargne_retraite(Variable):
    value_type = float
    entity = FoyerFiscal
    label = "Versements déductibles sur un plan d'épargne retraite"
    unit = EUR
    documentation = (
        "Versements volontaires sur un plan d'épargne retraite (cases 6NS à 6NU, 6RS à "
        "6RU), déduits du revenu imposable (CGI art. 163 quatervicies) mais réintégrés "
        "dans le revenu fiscal de référence (CGI art. 1417, IV, 1°, a). Pris comme déjà "
        "plafonnés. L'épargne n'est pas retranchée de `revenu_disponible`. Vaut 0 par "
        "défaut."
    )
    definition_period = YEAR
    reference = "https://www.legifrance.gouv.fr/codes/article_lc/LEGIARTI000048769395"
