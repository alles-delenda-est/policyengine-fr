"""Part of the year covered by the job."""

from policyengine_fr.model_api import *


def share_of_year_worked(individu, period):
    """Whole months worked, 1 to 12, over 12 (``mois_travailles``, 12 by default).

    The ceilings of contributions (CSS art. R242-2) and the SMIC compared with pay in the
    reliefs (CSS art. D241-7) are reduced in proportion when someone is not employed all year."""
    return min_(max_(round_(individu("mois_travailles", period)), 1), 12) / 12
