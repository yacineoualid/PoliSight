"""The advisor's decision table (docs/SPEC_PHASE2.md, section 8.2).

Each row is a condition on `Facts`, a verdict and a reason. For one design, the
verdict is the most severe among the rows that match (not feasible, then feasible on
conditions, then feasible); every other matching row is listed as a condition. A row
marked `otherwise` applies only when no earlier row found the design not feasible.

Verdicts: F feasible; C feasible on conditions; N not feasible.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal

from polisight.advisor.facts import Facts
from polisight.advisor.thresholds import Thresholds

Verdict = Literal["F", "C", "N"]
Text = dict[str, str]
SEVERITY = {"F": 0, "C": 1, "N": 2}
PANELS = ("unit_panel", "place_panel")


@dataclass(frozen=True)
class Row:
    id: str
    when: Callable[[Facts, Thresholds], bool]
    verdict: Verdict
    reason: Text
    remedy: Text = field(default_factory=dict)  # the data or the fact that would change it
    otherwise: bool = False
    # A row that states plain feasibility: it applies only when no other row matched.
    only_if_none: bool = False


@dataclass(frozen=True)
class Design:
    id: str
    title: Text
    answers: frozenset[str]
    shapes: tuple[str, ...]
    rank: int  # order of preference: strength of the assignment argument
    rows: tuple[Row, ...]


def _t(en: str, fr: str) -> Text:
    return {"en": en, "fr": fr}


def _always(f: Facts, t: Thresholds) -> bool:
    return True


EFFECT = frozenset({"effect_on_outcome", "effect_heterogeneity", "persistence"})

EXPERIMENT = (
    Row(
        "E1",
        lambda f, t: f.mechanism != "randomised",
        "N",
        _t("Assignment was not declared as random.", "L'affectation n'a pas été déclarée aléatoire."),
        _t(
            "Only a randomised pilot or phase, decided before roll-out, would change this.",
            "Seule une phase ou un pilote tiré au sort, décidé avant le déploiement, changerait cela.",
        ),
    ),
    Row(
        "E2",
        lambda f, t: not f.outcome_after,
        "N",
        _t(
            "No outcome is recorded after the start for both arms.",
            "Aucun résultat n'est enregistré après le début pour les deux groupes.",
        ),
        _t(
            "The outcome after the start, for assigned and non-assigned units.",
            "Le résultat après le début, pour les unités affectées et non affectées.",
        ),
    ),
    Row(
        "E3",
        lambda f, t: (
            f.randomisation_level == "cluster"
            and min(f.clusters_treated, f.clusters_comparison) < t.min_clusters_arm
        ),
        "C",
        _t(
            "Few clusters were randomised: inference by randomisation test only, and the smallest "
            "detectable effect is likely large.",
            "Peu de grappes ont été tirées au sort : inférence par test de randomisation seulement, et le "
            "plus petit effet détectable est probablement grand.",
        ),
    ),
    Row(
        "E4",
        lambda f, t: f.randomisation_level == "unit" and min(f.n_treated, f.n_comparison) < t.min_arm,
        "N",
        _t(
            "Too few units in an arm for an estimate.",
            "Trop peu d'unités dans un groupe pour une estimation.",
        ),
        _t("More units in each arm.", "Davantage d'unités dans chaque groupe."),
    ),
    Row(
        "E5",
        lambda f, t: f.compliance == "partial" and not f.treatment_received_recorded,
        "C",
        _t(
            "Treatment actually received is not recorded: only the effect of being assigned can be "
            "estimated.",
            "Le traitement réellement reçu n'est pas enregistré : seul l'effet de l'affectation peut être "
            "estimé.",
        ),
    ),
    Row(
        "E6",
        _always,
        "F",
        _t(
            "Random assignment, with the outcome recorded for both arms.",
            "Affectation aléatoire, avec le résultat enregistré pour les deux groupes.",
        ),
        otherwise=True,
        only_if_none=True,
    ),
)

MATCHING = (
    Row(
        "M1",
        lambda f, t: f.mechanism == "universal" or not f.comparison_units,
        "N",
        _t(
            "Nobody to compare with: no unit outside the policy is recorded.",
            "Personne à qui comparer : aucune unité hors du dispositif n'est enregistrée.",
        ),
        _t(
            "Records of units that did not enter: applicants not selected, a waiting list, an eligible "
            "population.",
            "Des enregistrements d'unités non entrées : candidats non retenus, liste d'attente, population "
            "éligible.",
        ),
    ),
    Row(
        "M2",
        lambda f, t: f.covariates_before == 0,
        "N",
        _t(
            "No characteristic recorded before entry is declared for both groups.",
            "Aucune caractéristique enregistrée avant l'entrée n'est déclarée pour les deux groupes.",
        ),
        _t(
            "Characteristics measured before entry, for both groups.",
            "Des caractéristiques mesurées avant l'entrée, pour les deux groupes.",
        ),
    ),
    Row(
        "M3",
        lambda f, t: not f.outcome_after,
        "N",
        _t(
            "No outcome is recorded after entry for both groups.",
            "Aucun résultat n'est enregistré après l'entrée pour les deux groupes.",
        ),
        _t("The outcome after entry, for both groups.", "Le résultat après l'entrée, pour les deux groupes."),
    ),
    Row(
        "M4",
        lambda f, t: min(f.n_treated, f.n_comparison) < t.min_arm,
        "N",
        _t(
            "Too few units in a group for an estimate.",
            "Trop peu d'unités dans un groupe pour une estimation.",
        ),
        _t("More units in each group.", "Davantage d'unités dans chaque groupe."),
    ),
    Row(
        "M5",
        lambda f, t: f.mechanism == "threshold" and f.running_variable,
        "C",
        _t(
            "The rule has a cut-off and its score is recorded: a regression discontinuity uses the rule "
            "itself and is preferred.",
            "La règle a un seuil et son score est enregistré : une régression sur discontinuité utilise la "
            "règle elle-même et lui est préférée.",
        ),
    ),
    Row(
        "M6",
        lambda f, t: f.mechanism == "application_and_selection" and not f.criteria_recorded,
        "C",
        _t(
            "Selection used information that the data do not hold: the main assumption is doubtful, and "
            "the sensitivity analysis is decisive.",
            "La sélection a utilisé une information absente des données : l'hypothèse principale est "
            "douteuse, et l'analyse de sensibilité est décisive.",
        ),
    ),
    Row(
        "M7",
        _always,
        "C",
        _t(
            "Always on condition: selection on recorded characteristics cannot be tested.",
            "Toujours sous condition : la sélection sur caractéristiques enregistrées ne peut pas être "
            "testée.",
        ),
        otherwise=True,
    ),
)

DID = (
    Row(
        "D1",
        lambda f, t: f.mechanism == "universal" or not f.comparison_units,
        "N",
        _t(
            "No unit or place outside the policy is observed over the same periods.",
            "Aucune unité ni aucun lieu hors du dispositif n'est observé sur les mêmes périodes.",
        ),
        _t(
            "Units or places not covered, observed before and after.",
            "Des unités ou des lieux non couverts, observés avant et après.",
        ),
    ),
    Row(
        "D2",
        lambda f, t: not (f.outcome_before and f.outcome_after),
        "N",
        _t(
            "The same outcome is not recorded both before and after the start.",
            "Le même résultat n'est pas enregistré à la fois avant et après le début.",
        ),
        _t(
            "The same outcome before and after, for both groups.",
            "Le même résultat avant et après, pour les deux groupes.",
        ),
    ),
    Row(
        "D3",
        lambda f, t: f.reversals > 0,
        "N",
        _t(
            "Treatment switches off for some units; the design assumes it does not.",
            "Le traitement s'interrompt pour certaines unités ; le plan suppose que non.",
        ),
    ),
    Row(
        "D4",
        lambda f, t: f.entry_dates > 1,
        "N",
        _t(
            "Units enter at several dates: the staggered-entry design applies.",
            "Les unités entrent à plusieurs dates : c'est le plan à entrées échelonnées qui s'applique.",
        ),
    ),
    Row(
        "D5",
        lambda f, t: f.pre_periods == 1,
        "C",
        _t(
            "One period before the start: parallel trends cannot be probed.",
            "Une seule période avant le début : les tendances parallèles ne peuvent pas être examinées.",
        ),
        _t("More periods before the start.", "Davantage de périodes avant le début."),
    ),
    Row(
        "D6",
        lambda f, t: (
            f.cluster_role
            and (
                f.clusters_treated < t.min_treated_clusters
                or f.clusters_treated + f.clusters_comparison < t.min_clusters
            )
        ),
        "C",
        _t(
            "Few groups were assigned: inference by wild cluster bootstrap or randomisation test, named in "
            "the output.",
            "Peu de groupes ont été affectés : inférence par bootstrap sauvage par grappes ou test de "
            "randomisation, nommée dans la sortie.",
        ),
    ),
    Row(
        "D7",
        lambda f, t: f.shape == "place_panel" and f.treated_places == 1,
        "N",
        _t(
            "One treated place: the synthetic control applies.",
            "Un seul lieu traité : c'est le contrôle synthétique qui s'applique.",
        ),
    ),
    Row(
        "D8",
        lambda f, t: f.announced_before_start,
        "C",
        _t(
            "The policy was announced before it started: periods between announcement and start are left "
            "out of the reference, unless anticipation is declared absent.",
            "Le dispositif a été annoncé avant son début : les périodes entre l'annonce et le début sont "
            "exclues de la référence, sauf si l'anticipation est déclarée absente.",
        ),
    ),
    Row(
        "D9",
        _always,
        "C",
        _t(
            "Always on condition: parallel trends is an assumption; a passed pre-trend test does not "
            "prove it.",
            "Toujours sous condition : les tendances parallèles sont une hypothèse ; un test de tendance "
            "préalable réussi ne la prouve pas.",
        ),
        otherwise=True,
    ),
)

STAGGERED = (
    Row(
        "G1",
        lambda f, t: f.entry_dates < 2,
        "N",
        _t(
            "Fewer than two entry dates: difference in differences applies.",
            "Moins de deux dates d'entrée : c'est la différence de différences qui s'applique.",
        ),
    ),
    Row(
        "G2",
        lambda f, t: f.shape not in PANELS,
        "N",
        _t(
            "No panel with each unit's first treated period.",
            "Pas de panel indiquant la première période traitée de chaque unité.",
        ),
        _t(
            "Outcomes by period and the first treated period of each unit.",
            "Les résultats par période et la première période traitée de chaque unité.",
        ),
    ),
    Row(
        "G3",
        lambda f, t: f.reversals > 0,
        "N",
        _t(
            "Treatment switches off for some units; the design assumes it does not.",
            "Le traitement s'interrompt pour certaines unités ; le plan suppose que non.",
        ),
    ),
    Row(
        "G4",
        lambda f, t: not f.untreated_while_others_treated,
        "N",
        _t(
            "No untreated comparison exists at any time.",
            "Aucune comparaison non traitée n'existe à aucun moment.",
        ),
    ),
    Row(
        "G5",
        lambda f, t: f.never_treated == 0,
        "C",
        _t(
            "Every unit is treated in the end: effects are identified only until the last cohort enters.",
            "Toutes les unités finissent traitées : les effets ne sont identifiés que jusqu'à l'entrée de la "
            "dernière cohorte.",
        ),
    ),
    Row(
        "G6",
        lambda f, t: f.rollout_order == "lottery",
        "C",
        _t(
            "The order of entry was drawn by lot: the stronger basis, stated with the result.",
            "L'ordre d'entrée a été tiré au sort : la base la plus solide, indiquée avec le résultat.",
        ),
    ),
    Row(
        "G7",
        lambda f, t: f.rollout_order in ("criteria", "convenience", "unknown"),
        "C",
        _t(
            "The order of entry was not random: early and late entrants may differ in trends; the periods "
            "before entry are the check.",
            "L'ordre d'entrée n'était pas aléatoire : les premiers et les derniers entrants peuvent différer "
            "en tendance ; les périodes avant l'entrée en sont le contrôle.",
        ),
    ),
    Row(
        "G8",
        _always,
        "C",
        _t(
            "Always on condition: parallel trends is an assumption; a passed pre-trend test does not "
            "prove it.",
            "Toujours sous condition : les tendances parallèles sont une hypothèse ; un test de tendance "
            "préalable réussi ne la prouve pas.",
        ),
        otherwise=True,
    ),
)

DISCONTINUITY = (
    Row(
        "R1",
        lambda f, t: f.mechanism != "threshold" or not f.running_variable,
        "N",
        _t(
            "No rule with a cut-off is declared, or the score compared with it is not recorded.",
            "Aucune règle à seuil n'est déclarée, ou le score comparé au seuil n'est pas enregistré.",
        ),
        _t(
            "The score that decided eligibility, for units on both sides of the cut-off.",
            "Le score qui a décidé de l'éligibilité, pour des unités des deux côtés du seuil.",
        ),
    ),
    Row(
        "R2",
        lambda f, t: f.n_each_side < t.min_side,
        "N",
        _t("Too few units near the cut-off on one side.", "Trop peu d'unités près du seuil d'un côté."),
        _t("More units close to the cut-off.", "Davantage d'unités proches du seuil."),
    ),
    Row(
        "R3",
        lambda f, t: f.compliance == "full",
        "C",
        _t(
            "Sharp design. The effect is local to units near the cut-off.",
            "Plan net. L'effet est local, pour les unités proches du seuil.",
        ),
    ),
    Row(
        "R4",
        lambda f, t: f.compliance == "partial" and f.treatment_received_recorded,
        "C",
        _t(
            "Fuzzy design: effect for units whose treatment follows the rule, near the cut-off.",
            "Plan flou : effet pour les unités dont le traitement suit la règle, près du seuil.",
        ),
    ),
    Row(
        "R5",
        lambda f, t: f.compliance == "partial" and not f.treatment_received_recorded,
        "C",
        _t(
            "Treatment received is not recorded: only the effect of eligibility at the cut-off.",
            "Le traitement reçu n'est pas enregistré : seul l'effet de l'éligibilité au seuil.",
        ),
    ),
    Row(
        "R6",
        lambda f, t: f.running_values_each_side < t.min_running_values,
        "C",
        _t(
            "The score takes few values near the cut-off: local randomisation in a window replaces the "
            "local linear fit.",
            "Le score prend peu de valeurs près du seuil : une randomisation locale dans une fenêtre "
            "remplace l'ajustement linéaire local.",
        ),
    ),
    Row(
        "R7",
        lambda f, t: f.shared_cutoff,
        "C",
        _t(
            "Another rule changes at the same cut-off: the estimate is the joint effect of all of them.",
            "Une autre règle change au même seuil : l'estimation est l'effet conjoint de l'ensemble.",
        ),
    ),
)

SYNTHETIC = (
    Row(
        "S1",
        lambda f, t: f.shape != "place_panel",
        "N",
        _t(
            "The outcome is not recorded by place and period.",
            "Le résultat n'est pas enregistré par lieu et par période.",
        ),
        _t(
            "The outcome by place and period, for treated and untreated places.",
            "Le résultat par lieu et par période, pour des lieux traités et non traités.",
        ),
    ),
    Row(
        "S2",
        lambda f, t: f.treated_places == 0 or f.mechanism == "universal",
        "N",
        _t(
            "No place is recorded as treated while others are not.",
            "Aucun lieu n'est enregistré comme traité alors que d'autres ne le sont pas.",
        ),
    ),
    Row(
        "S2d",
        lambda f, t: f.entry_dates > 1,
        "N",
        _t(
            "Places start at several dates: the staggered-entry design applies.",
            "Les lieux commencent à plusieurs dates : le plan à entrées échelonnées s'applique.",
        ),
    ),
    Row(
        "S3",
        lambda f, t: f.donor_places < t.min_donors,
        "N",
        _t(
            "Too few untreated places with a complete series to build a comparison.",
            "Trop peu de lieux non traités à série complète pour construire une comparaison.",
        ),
        _t(
            "More untreated places observed over the whole window.",
            "Davantage de lieux non traités observés sur toute la fenêtre.",
        ),
    ),
    Row(
        "S4",
        lambda f, t: f.pre_periods < t.min_pre_periods_synthetic,
        "N",
        _t(
            "Too few periods before the start to judge the fit.",
            "Trop peu de périodes avant le début pour juger de l'ajustement.",
        ),
        _t("A longer series before the start.", "Une série plus longue avant le début."),
    ),
    Row(
        "S5",
        lambda f, t: f.donor_places < t.donors_for_p05,
        "C",
        _t(
            "With this many untreated places, a placebo p-value under 0.05 cannot be reached; the rank is "
            "reported as it is.",
            "Avec ce nombre de lieux non traités, une valeur p de placebo inférieure à 0,05 est hors "
            "d'atteinte ; le rang est rapporté tel quel.",
        ),
    ),
    Row(
        "S6",
        lambda f, t: f.treated_places > t.max_treated_places_synthetic,
        "C",
        _t(
            "Many places are treated: difference in differences on places is the main design; the "
            "synthetic control is run place by place as a complement.",
            "De nombreux lieux sont traités : la différence de différences sur les lieux est le plan "
            "principal ; le contrôle synthétique est mené lieu par lieu en complément.",
        ),
    ),
    Row(
        "S7",
        _always,
        "C",
        _t(
            "Always on condition: no interference with the untreated places, and no other shock specific "
            "to the treated place.",
            "Toujours sous condition : pas d'interférence avec les lieux non traités, et pas d'autre choc "
            "propre au lieu traité.",
        ),
        otherwise=True,
    ),
)

SERIES = (
    Row(
        "I1",
        lambda f, t: f.shape not in ("time_series", "place_panel") or not f.start_declared,
        "N",
        _t(
            "No series of the outcome at regular intervals around a declared start date.",
            "Pas de série du résultat à intervalles réguliers autour d'une date de début déclarée.",
        ),
        _t(
            "The outcome at regular intervals before and after, and the start date.",
            "Le résultat à intervalles réguliers avant et après, et la date de début.",
        ),
    ),
    Row(
        "I2",
        lambda f, t: (
            f.shape == "time_series"
            and (f.series_points_before < t.min_points_before or f.series_points_after < t.min_points_after)
        ),
        "N",
        _t("Too few points before or after the change.", "Trop peu de points avant ou après le changement."),
        _t("A longer series on both sides of the change.", "Une série plus longue de part et d'autre."),
    ),
    Row(
        "I2p",
        lambda f, t: (
            f.shape == "place_panel"
            and (f.pre_periods < t.min_points_before or f.post_periods < t.min_points_after)
        ),
        "N",
        _t(
            "Too few periods before or after the change.",
            "Trop peu de périodes avant ou après le changement.",
        ),
        _t("A longer series on both sides of the change.", "Une série plus longue de part et d'autre."),
    ),
    Row(
        "I3",
        lambda f, t: f.seasonal and f.full_cycles_before < t.min_cycles_before,
        "C",
        _t(
            "Fewer than two full seasonal cycles before the change: seasonality cannot be modelled.",
            "Moins de deux cycles saisonniers complets avant le changement : la saisonnalité ne peut pas "
            "être modélisée.",
        ),
    ),
    Row(
        "I4",
        lambda f, t: f.concurrent_events > 0,
        "C",
        _t(
            "Other events are declared in the window and cannot be separated; each is listed with the "
            "result.",
            "D'autres événements sont déclarés dans la fenêtre et ne peuvent pas être séparés ; chacun est "
            "listé avec le résultat.",
        ),
    ),
    Row(
        "I5",
        lambda f, t: f.comparison_series,
        "C",
        _t(
            "A comparison series is declared: the controlled design is preferred, it absorbs common shocks.",
            "Une série de comparaison est déclarée : le plan contrôlé est préféré, il absorbe les chocs "
            "communs.",
        ),
    ),
    Row(
        "I6",
        _always,
        "C",
        _t(
            "Always on condition: nothing else changed at that date, and the earlier trend would have "
            "continued.",
            "Toujours sous condition : rien d'autre n'a changé à cette date, et la tendance antérieure se "
            "serait poursuivie.",
        ),
        otherwise=True,
    ),
)

STRUCTURE = (
    Row(
        "X1n",
        lambda f, t: not f.unit_registry or f.shape != "unit_cross_section",
        "N",
        _t("No unit-level registry.", "Pas de registre au niveau des unités."),
        _t(
            "A list of the units reached, with their characteristics.",
            "Une liste des unités atteintes, avec leurs caractéristiques.",
        ),
    ),
    Row(
        "X1",
        _always,
        "F",
        _t("A unit registry is declared.", "Un registre d'unités est déclaré."),
        otherwise=True,
        only_if_none=True,
    ),
)

SIMULATION = (
    Row(
        "X2n",
        lambda f, t: not f.rule_variables_recorded,
        "N",
        _t(
            "The rule is not declared as data, or a variable it uses is not recorded.",
            "La règle n'est pas déclarée sous forme de données, ou une variable qu'elle utilise n'est pas "
            "enregistrée.",
        ),
        _t(
            "The eligibility rule declared in the intake, and every variable it uses.",
            "La règle d'éligibilité déclarée dans la fiche, et chaque variable qu'elle utilise.",
        ),
    ),
    Row(
        "X2c",
        lambda f, t: not f.covers_non_beneficiaries,
        "C",
        _t(
            "The data hold current beneficiaries only: who would leave can be answered, who would enter "
            "cannot.",
            "Les données ne contiennent que les bénéficiaires actuels : on peut dire qui sortirait, pas qui "
            "entrerait.",
        ),
        _t(
            "A population wider than current beneficiaries: applicants, a register of the eligible "
            "population, a survey.",
            "Une population plus large que les bénéficiaires actuels : candidats, registre de la population "
            "éligible, enquête.",
        ),
    ),
    Row(
        "X2",
        _always,
        "F",
        _t(
            "The rule and its variables are recorded for a population wider than current beneficiaries.",
            "La règle et ses variables sont enregistrées pour une population plus large que les "
            "bénéficiaires actuels.",
        ),
        otherwise=True,
        only_if_none=True,
    ),
)

COST_EFFECTIVENESS = (
    Row(
        "X3n",
        lambda f, t: not f.costs_declared,
        "N",
        _t("No cost is declared in the intake.", "Aucun coût n'est déclaré dans la fiche."),
        _t("Costs by year, each with its source.", "Les coûts par année, chacun avec sa source."),
    ),
    Row(
        "X3c",
        lambda f, t: not f.validated_impact_finding,
        "C",
        _t(
            "No validated impact finding exists for the outcome: the effect would be an entered "
            "assumption, and the result a scenario.",
            "Aucun constat d'impact validé n'existe pour ce résultat : l'effet serait une hypothèse saisie, "
            "et le résultat un scénario.",
        ),
    ),
    Row(
        "X3",
        _always,
        "F",
        _t(
            "Costs are declared and a validated impact finding gives the effect.",
            "Les coûts sont déclarés et un constat d'impact validé donne l'effet.",
        ),
        otherwise=True,
        only_if_none=True,
    ),
)

COST_BENEFIT = (
    *COST_EFFECTIVENESS[:1],
    Row(
        "X4n",
        lambda f, t: not f.outcome_value_declared,
        "N",
        _t(
            "No monetary value of the outcome is declared.",
            "Aucune valeur monétaire du résultat n'est déclarée.",
        ),
        _t(
            "A monetary value per unit of outcome, with its source.",
            "Une valeur monétaire par unité de résultat, avec sa source.",
        ),
    ),
    *COST_EFFECTIVENESS[1:],
)

DOCUMENTS = (
    Row(
        "X5n",
        lambda f, t: f.documents == 0,
        "N",
        _t("No document is declared or found.", "Aucun document n'est déclaré ou trouvé."),
        _t(
            "The texts of the policy: law, decree, programme rules, past evaluations.",
            "Les textes du dispositif : loi, décret, règlement, évaluations passées.",
        ),
    ),
    Row(
        "X5", _always, "F", _t("Documents are available.", "Des documents sont disponibles."), otherwise=True,
        only_if_none=True
    ),
)

THEMES = (
    Row(
        "X6n",
        lambda f, t: f.contributions < 5 or not f.codebook_approved,
        "N",
        _t(
            "Too few contributions, or no approved codebook.",
            "Trop peu de contributions, ou pas de grille de codage approuvée.",
        ),
        _t(
            "Contributions at or above the minimum cell and a codebook approved by a person.",
            "Des contributions en nombre au moins égal à la cellule minimale et une grille de codage "
            "approuvée par une personne.",
        ),
    ),
    Row(
        "X6c",
        lambda f, t: not f.agreement_sample_coded,
        "C",
        _t(
            "The sample coded by a person is missing: agreement with the model's coding is not assessed.",
            "L'échantillon codé par une personne manque : l'accord avec le codage du modèle n'est pas "
            "évalué.",
        ),
    ),
    Row(
        "X6",
        _always,
        "F",
        _t(
            "An approved codebook and a human-coded sample exist.",
            "Une grille approuvée et un échantillon codé par une personne existent.",
        ),
        otherwise=True,
        only_if_none=True,
    ),
)

CROSS = ("unit_cross_section", "survey")
DESIGNS: tuple[Design, ...] = (
    Design(
        "impact.experiment",
        _t("Randomised experiment", "Expérience randomisée"),
        EFFECT,
        (*CROSS, "unit_panel"),
        1,
        EXPERIMENT,
    ),
    Design(
        "impact.rd",
        _t("Regression discontinuity", "Régression sur discontinuité"),
        EFFECT,
        CROSS,
        2,
        DISCONTINUITY,
    ),
    Design("impact.staggered", _t("Staggered entry", "Entrées échelonnées"), EFFECT, PANELS, 3, STAGGERED),
    Design(
        "impact.did",
        _t("Difference in differences", "Différence de différences"),
        EFFECT,
        (*CROSS, *PANELS),
        4,
        DID,
    ),
    Design(
        "impact.synthetic_control",
        _t("Synthetic control", "Contrôle synthétique"),
        EFFECT,
        ("place_panel",),
        5,
        SYNTHETIC,
    ),
    Design(
        "impact.matching",
        _t("Matching and weighting", "Appariement et pondération"),
        EFFECT,
        CROSS,
        7,
        MATCHING,
    ),
    Design(
        "impact.its",
        _t("Interrupted time series", "Série chronologique interrompue"),
        EFFECT,
        ("time_series", "place_panel"),
        8,
        SERIES,
    ),
    Design(
        "structure.exploratory",
        _t("Structure of the population reached", "Structure de la population atteinte"),
        frozenset({"reach_and_structure", "targeting"}),
        ("unit_cross_section",),
        0,
        STRUCTURE,
    ),
    Design(
        "simulation.rule_change",
        _t("What-if simulation of a rule change", "Simulation d'un changement de règle"),
        frozenset({"rule_change", "targeting"}),
        CROSS,
        0,
        SIMULATION,
    ),
    Design(
        "economics.cost_effectiveness",
        _t("Cost-effectiveness", "Coût-efficacité"),
        frozenset({"value_for_money"}),
        (),
        0,
        COST_EFFECTIVENESS,
    ),
    Design(
        "economics.cost_benefit",
        _t("Cost-benefit", "Coûts-avantages"),
        frozenset({"value_for_money"}),
        (),
        0,
        COST_BENEFIT,
    ),
    Design(
        "library.documents",
        _t("Answers from the documents", "Réponses tirées des documents"),
        frozenset({"consistency_with_rules", "implementation"}),
        ("document_corpus",),
        0,
        DOCUMENTS,
    ),
    Design(
        "qualitative.themes",
        _t("Themes in qualitative material", "Thèmes du matériau qualitatif"),
        frozenset({"perception_and_experience", "implementation"}),
        ("qualitative_corpus",),
        0,
        THEMES,
    ),
)


def rows() -> dict[str, tuple[str, Row]]:
    """Every row of the table by identifier, with its design (a row shared by two designs once)."""
    found: dict[str, tuple[str, Row]] = {}
    for design in DESIGNS:
        for row in design.rows:
            found.setdefault(row.id, (design.id, row))
    return found


@dataclass(frozen=True)
class Judgement:
    design: str
    dataset: str
    verdict: Verdict
    row: str  # the row that decides
    reason: Text
    remedy: Text
    conditions: tuple[tuple[str, Text], ...]  # other rows that match, with their wording


def judge(design: Design, facts: Facts, thresholds: Thresholds | None = None) -> Judgement:
    """Verdict of one design on one set of facts."""
    limits = thresholds or Thresholds()
    matched: list[Row] = []
    blocked = False
    for row in design.rows:
        if (row.otherwise and blocked) or (row.only_if_none and matched):
            continue
        if row.when(facts, limits):
            matched.append(row)
            blocked = blocked or row.verdict == "N"
    worst = max(SEVERITY[row.verdict] for row in matched)
    decisive = next(row for row in matched if SEVERITY[row.verdict] == worst)
    # A design that is not feasible lists every reason that blocks it, and nothing else.
    others = [row for row in matched if row is not decisive and (worst < 2 or row.verdict == "N")]
    return Judgement(
        design.id,
        facts.dataset,
        decisive.verdict,
        decisive.id,
        decisive.reason,
        decisive.remedy,
        tuple((row.id, row.reason) for row in others),
    )


# Rows whose remedy has a time: a draw by lot is decided before the policy starts, and what describes the
# situation before the start is collected then, unless a file already holds it.
WINDOW: dict[str, Literal["draw", "baseline"]] = {
    "E1": "draw", "M2": "baseline", "D2": "baseline", "D5": "baseline", "S4": "baseline", "I2": "baseline",
    "I2p": "baseline"}
