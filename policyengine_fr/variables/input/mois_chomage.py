from policyengine_fr.model_api import *


class mois_chomage(Variable):
    value_type = float
    default_value = 12.0
    entity = Individu
    label = "Nombre de mois d'indemnisation chômage (ARE) dans l'année"
    unit = "month"
    documentation = (
        "Nombre de mois équivalent temps plein au cours desquels l'allocataire "
        "perçoit l'ARE durant l'année simulée (vaut 12 par défaut). Permet de "
        "proratiser le plancher d'écrêtement au SMIC (CSS art. L136-1-2, II, 4°) "
        "pour les chômeurs indemnisés sur une fraction de l'année.\n\n"
        "Avertissement (défaut = 12) : si une population ou un scénario saisit une "
        "allocation perçue sur moins de 12 mois sans renseigner `mois_chomage`, "
        "le plancher reste égal au SMIC annuel (≈ 21 203 € en 2024) et exonère à "
        "tort les périodes courtes à allocation journalière élevée."
    )
    definition_period = YEAR
    reference = "https://www.unedic.org/indemnisation/fiches-thematiques/retenues-sociales-sur-les-allocations"
