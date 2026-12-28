from policyengine_fr.model_api import *


def forfait_logement_retenu(famille, period, montant_de_base, rsa):
    """Part of the housing deduction that applies, for the RSA and the in-work benefit.

    The full amount (12, 16 or 16.5 % of the basic amount for one, two, three people or more) is
    the ceiling of the housing benefit counted as income (CASF art. R262-10, CSS art. R844-4), and
    the value given to a home owned or lent for free (CASF art. R262-9, CSS art. R844-3):

    - housing benefit received: that benefit, up to the full amount;
    - rent paid without housing benefit, or a home loan still being repaid: nothing
      (the articles do not name the loan: the Government confirmed it in its answer to oral
      question n° 1642, 2017);
    - owner without a loan, or family housed by others: the full amount.

    A family that includes neither the household's reference person nor their partner is taken as
    housed for free. Housing benefit goes to the reference person's family: a partner in another
    family has neither benefit nor deduction. Dependants of 21 to 24 count as people here, but not
    for housing benefit.
    """
    age = famille.members("age", period)
    est_enfant = famille.members.has_role(Famille.ENFANT)
    enfant_a_charge = est_enfant & (age >= 0) & (age < rsa.age_charge_maximum)
    nb_personnes = famille.nb_persons(Famille.PARENT) + famille.sum(enfant_a_charge)

    maj2 = rsa.majoration_taille.deuxieme_personne
    maj3 = rsa.majoration_taille.troisieme_personne
    taux = rsa.forfait_logement
    forfait = montant_de_base * where(
        nb_personnes <= 1,
        taux.une_personne,
        where(
            nb_personnes == 2,
            taux.deux_personnes * (1 + maj2),
            taux.trois_personnes_et_plus * (1 + maj2 + maj3),
        ),
    )

    membres = famille.members
    occupe_en_titre = famille.any(
        membres.has_role(Menage.PERSONNE_DE_REFERENCE)
        | membres.has_role(Menage.CONJOINT)
    )
    loyer = famille.max(membres.menage("loyer", period))
    accedant = famille.any(membres.menage("proprietaire_accedant", period.this_year))
    paie_son_logement = occupe_en_titre & ((loyer > 0) | accedant)

    apl = famille("apl", period)
    return where(apl > 0, min_(apl, forfait), where(paie_son_logement, 0, forfait))
