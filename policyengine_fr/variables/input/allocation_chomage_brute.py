from policyengine_fr.model_api import *


class allocation_chomage_brute(Variable):
    value_type = float
    entity = Individu
    label = "Allocation chômage brute annuelle (ARE)"
    unit = EUR
    documentation = (
        "Allocation d'aide au retour à l'emploi (ARE) annuelle brute perçue par "
        "la personne avant prélèvements sociaux (CSG, CRDS) et impôt sur le "
        "revenu (CGI art. 79 et CSS art. L136-2)."
    )
    definition_period = YEAR
    reference = "https://www.unedic.org/indemnisation/fiches-thematiques/retenues-sociales-sur-les-allocations"
