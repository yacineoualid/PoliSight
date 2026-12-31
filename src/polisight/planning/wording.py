"""Fixed words of the protocol and of what is said of it later, in English and French."""

from __future__ import annotations

import math

T: dict[str, tuple[str, str]] = {
    "subtitle": ("Evaluation protocol, written before the data", "Protocole d'évaluation, rédigé avant les "
                                                                 "données"),
    "draft": ("Draft: this protocol is not sealed.", "Projet : ce protocole n'est pas scellé."),
    "sealed": ("Sealed on {at} by {by}. Number {number}. Fingerprint: {hash}.",
               "Scellé le {at} par {by}. Numéro {number}. Empreinte : {hash}."),
    "amends": ("It amends protocol number {number}. Reason: {reason}",
               "Il modifie le protocole numéro {number}. Raison : {reason}"),
    "clock": ("The date is that of the computer that sealed it: it does not prove anything to others. A "
              "public "
              "register of studies does.",
              "La date est celle de l'ordinateur qui l'a scellé : elle ne prouve rien à autrui. Un registre "
              "public d'études le fait."),
    "projection": ("Every figure of this protocol is a projection. None is a result.",
                   "Tous les chiffres de ce protocole sont des projections. Aucun n'est un résultat."),
    "h_questions": ("Questions and outcomes", "Questions et résultats étudiés"),
    "h_design": ("How each question will be answered", "Comment il sera répondu à chaque question"),
    "h_others": ("Other versions considered", "Autres versions envisagées"),
    "h_size": ("Size of the study", "Taille de l'étude"),
    "h_data": ("Data to collect", "Données à recueillir"),
    "h_analyses": ("Analyses planned", "Analyses prévues"),
    "h_calendar": ("Calendar", "Calendrier"),
    "h_protection": ("Protection of the data and of people", "Protection des données et des personnes"),
    "h_cannot": ("What this study will not be able to conclude", "Ce que cette étude ne pourra pas conclure"),
    "h_open": ("Still to be settled", "Points encore ouverts"),
    "question": ("Question", "Question"), "criterion": ("Criterion", "Critère"),
    "primary": ("Main outcome", "Résultat principal"), "secondary": ("Other outcomes", "Autres résultats"),
    "groups": ("Groups looked at", "Groupes étudiés"), "design": ("Design", "Plan d'évaluation"),
    "verdict": ("If the data are as described", "Si les données sont telles que décrites"),
    "why": ("Why", "Pourquoi"), "none": ("none", "aucun"), "version": ("Version", "Version"),
    "retained": ("retained", "retenue"), "no_design": ("no design can answer", "aucun plan ne peut répondre"),
    "on_links": ("evidence placed on the links of the theory of change",
                 "des éléments placés sur les liens de la théorie du changement"),
    "on_links_why": ("No design estimates a link. Accepted results will be placed on each one, and it will "
                     "be "
                     "said which are documented.",
                     "Aucun plan d'évaluation n'estime un lien. Des résultats acceptés seront placés sur "
                     "chacun, et il sera dit lesquels sont étayés."),
    "not_chosen": ("not chosen yet", "pas encore choisi"),
    "outcome": ("Outcome", "Résultat étudié"), "smallest": ("Smallest effect that could be detected",
                                                            "Plus petit effet détectable"),
    "matters": ("Effect that matters", "Effet qui compte"), "needed": ("Size needed", "Taille nécessaire"),
    "enough": ("Enough?", "Suffisant ?"), "yes": ("yes", "oui"), "no": ("no", "non"),
    "depends": ("depends on the figures entered", "selon les chiffres saisis"),
    "size_note": ("At 80 % power and a 5 % level: a study of this size would find an effect as large as "
                  "this one "
                  "four times in five.",
                  "À une puissance de 80 % et un seuil de 5 % : une étude de cette taille trouverait un "
                  "effet de "
                  "cette ampleur quatre fois sur cinq."),
    "c_size": ("What the size allows", "Ce que permet la taille"),
    "c_figures": ("Figures entered, and where each comes from", "Chiffres saisis, et d'où vient chacun"),
    "figure": ("Figure", "Chiffre"), "value": ("Value", "Valeur"), "source": ("Source", "Source"),
    "points": ("points", "points"), "to": ("{low} to {high}", "{low} à {high}"),
    "inside": ("inside the policy", "dans la politique"), "outside": ("outside it", "hors d'elle"),
    "groups_inside": ("groups inside", "groupes dans la politique"),
    "groups_outside": ("groups outside", "groupes hors d'elle"), "near": ("close to the threshold", "près "
                                                                                                    "du "
                                                                                                    "seuil"),
    "before": ("periods before", "périodes avant"), "after": ("periods after", "périodes après"),
    "waves": ("dates of entry", "dates d'entrée"),
    "level": ("Share without the policy", "Part sans la politique"),
    "spread": ("Standard deviation between units", "Écart-type entre unités"),
    "take_up": ("Share who take part", "Part de ceux qui participent"),
    "loss": ("Share lost before the outcome is measured", "Part perdue avant la mesure du résultat"),
    "alike_in_group": ("How alike two units of a group are (0 to 1)",
                       "Ressemblance de deux unités d'un même groupe (0 à 1)"),
    "alike_next": ("How alike a unit is one period later (0 to 1)",
                   "Ressemblance d'une unité avec elle-même une période plus tard (0 à 1)"),
    "alike_far": ("How alike a unit is many periods later (0 to 1)",
                  "Ressemblance d'une unité avec elle-même bien plus tard (0 à 1)"),
    "file": ("File", "Fichier"), "holds": ("What it holds", "Ce qu'il contient"),
    "expected": ("Expected", "Attendu"), "holder": ("Provided by", "Fourni par"),
    "available": ("Available", "Disponible"), "c_files": ("Files expected", "Fichiers attendus"),
    "c_records": ("{file}: what to record", "{file} : ce qu'il faut enregistrer"),
    "record": ("To record", "À enregistrer"), "when": ("When", "Quand"), "whom": ("For whom", "Pour qui"),
    "fails": ("Without it, no answer to", "Sans cela, pas de réponse à"),
    "both_sides": ("units inside and outside", "unités dans la politique et hors d'elle"),
    "one_side": ("units inside", "unités dans la politique"),
    "w_before": ("before the policy", "avant la politique"), "w_policy": ("by the policy", "par la "
                                                                                           "politique"),
    "w_after": ("after", "après"), "w_both": ("before and after", "avant et après"),
    "missing": ("Missing from the list for question {questions}: {roles}.",
                "Manque à la liste pour la question {questions} : {roles}."),
    "or": (" or ", " ou "),
    "c_analyses": ("One line by analysis", "Une ligne par analyse"),
    "level_of": ("Level", "Seuil"), "several": ("Several tests", "Tests multiples"),
    "holm": ("corrected (Holm)", "corrigés (Holm)"), "bh": ("corrected (Benjamini-Hochberg)",
                                                            "corrigés (Benjamini-Hochberg)"),
    "lock_note": ("These analyses will be locked in an analysis plan once the files are there and before any "
                  "outcome is analysed. No effect is estimated without that plan.",
                  "Ces analyses seront verrouillées dans un plan d'analyse une fois les fichiers reçus, "
                  "avant "
                  "l'analyse de tout résultat. Aucun effet n'est estimé sans ce plan."),
    "nothing_said": ("Nothing is declared yet.", "Rien n'est encore déclaré."),
    "engine": ("PoliSight replaces identifiers by pseudonyms and gives no figure that rests on fewer than "
               "five "
               "units.",
               "PoliSight remplace les identifiants par des pseudonymes et ne donne aucun chiffre qui "
               "repose sur "
               "moins de cinq unités."),
    "no_answer": ("{question}: no answer. {reasons}", "{question} : pas de réponse. {reasons}"),
    "may_miss": ("{question}: an effect smaller than {value} could go unseen. Finding none would not mean "
                 "that "
                 "there is none.",
                 "{question} : un effet plus petit que {value} pourrait passer inaperçu. Ne pas en trouver "
                 "ne "
                 "voudrait pas dire qu'il n'y en a pas."),
    "s_register": ("one row by unit", "une ligne par unité"),
    "s_survey": ("a survey: one row by respondent", "une enquête : une ligne par répondant"),
    "s_unit_panel": ("units followed over time", "des unités suivies dans le temps"),
    "s_place_panel": ("places followed over time", "des lieux suivis dans le temps"),
    "s_time_series": ("one series over time", "une série dans le temps"),
    "s_contributions": ("written contributions", "des contributions écrites"),
    "s_documents": ("documents", "des documents"),
    # Once the data are there.
    "h_since": ("What changed since the protocol", "Ce qui a changé depuis le protocole"),
    "since_note": ("A protocol was sealed before the data: number {number}, on {at}, by {by} (fingerprint "
                   "{hash}).",
                   "Un protocole a été scellé avant les données : numéro {number}, le {at}, par {by} "
                   "(empreinte "
                   "{hash})."),
    "amended": ("Amended on {at}: {reason}", "Modifié le {at} : {reason}"),
    "c_found": ("Expected and found", "Attendu et constaté"),
    "found": ("Found", "Constaté"), "not_arrived": ("this file did not arrive", "ce fichier n'est pas "
                                                                                "arrivé"),
    "c_designs": ("The design of each question, then and now", "Le plan de chaque question, avant et "
                                                               "maintenant"),
    "then": ("Expected verdict", "Verdict attendu"), "now": ("Verdict with the data", "Verdict avec les "
                                                                                      "données"),
    "smallest_then": ("Smallest effect, expected", "Plus petit effet, attendu"),
    "smallest_now": ("Smallest effect, with the data", "Plus petit effet, avec les données"),
    "c_changed": ("The analyses planned, and those of the locked plan",
                  "Les analyses prévues, et celles du plan verrouillé"),
    "change": ("Difference", "Différence"), "removed": ("not kept", "abandonnée"),
    "added": ("added", "ajoutée"),
    "changed": ("changed: {fields}", "modifiée : {fields}"),
    "as_planned": ("The locked plan holds the analyses of the protocol, unchanged.",
                   "Le plan verrouillé contient les analyses du protocole, sans changement."),
    "not_locked": ("No analysis plan is locked yet.", "Aucun plan d'analyse n'est encore verrouillé."),
    "f_dataset": ("file", "fichier"), "f_primary_outcome": ("main outcome", "résultat principal"),
    "f_secondary_outcomes": ("other outcomes", "autres résultats"), "f_subgroups": ("groups", "groupes"),
    "f_parameters": ("settings", "réglages"), "f_alpha": ("level", "seuil"),
    "f_multiplicity": ("several tests", "tests multiples"),
}
FIGURES = ("level", "spread", "matters", "take_up", "loss", "alike_in_group", "alike_next", "alike_far")
ROLES: dict[str, tuple[str, str]] = {
    "treatment": ("who is inside the policy", "qui est dans la politique"),
    "treatment_received": ("who really took part", "qui a réellement participé"),
    "treatment_start": ("when each one entered", "quand chacun est entré"),
    "outcome": ("the outcome", "le résultat étudié"),
    "covariate": ("a characteristic", "une caractéristique"),
    "equity_dimension": ("a group to look at", "un groupe à étudier"),
    "running_variable": ("the score compared with the threshold", "le score comparé au seuil"),
    "cluster": ("the group of each unit", "le groupe de chaque unité"),
    "stratum": ("the stratum of the draw", "la strate du tirage"),
    "unit_id": ("an identifier that stays the same over time", "un identifiant stable dans le temps"),
    "place_id": ("the name or code of the place", "le nom ou le code du lieu"),
    "period": ("the period", "la période"),
    "entry_period": ("the period of entry", "la période d'entrée"),
}


def t(key: str, lang: str, **values: object) -> str:
    found = T[key][0 if lang == "en" else 1]
    return found.format(**values) if values else found


def semicolon(lang: str) -> str:
    return "; " if lang == "en" else " ; "


def moment(at: str) -> str:
    """2027-01-10T09:30:00+00:00, for a reader."""
    return f"{at[:10]} {at[11:16]} UTC"


def role_in_words(role: str, lang: str) -> str:
    pair = ROLES.get(role)
    return pair[0 if lang == "en" else 1] if pair else role.replace("_", " ")


def number(value: float, lang: str) -> str:
    """Two significant figures under 100, then whole numbers: these are projections."""
    if value == int(value):
        return f"{int(value):,}" if lang == "en" else f"{int(value):,}".replace(",", "\u202f")
    digits = max(0, 1 - math.floor(math.log10(abs(value))))
    text = f"{value:,.{digits}f}"
    return text if lang == "en" else text.replace(",", "\u202f").replace(".", ",")
