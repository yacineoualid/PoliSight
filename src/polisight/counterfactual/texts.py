"""Wording of the counterfactual-readiness module, in English and French.

This is the only place of PoliSight where the vocabulary of effects is allowed, and every
sentence ties it to its assumptions. None of these strings is used by the reports of the
analysis or sent to a language model.
"""

from __future__ import annotations

LABEL = {
    "en": "Preparation of an impact evaluation. Separate from the exploratory findings: nothing below "
          "is a finding of the analysis, and no figure below is an established effect of the policy.",
    "fr": "Préparation d'une évaluation d'impact. Séparée des constats exploratoires : rien de ce qui "
          "suit n'est un constat de l'analyse, et aucun chiffre ci-dessous n'est un effet établi de la "
          "politique.",
}

CONDITIONS = {
    "stratification": {
        "en": "A segmentation that passed its filters, to stratify comparisons",
        "fr": "Une segmentation ayant passé ses filtres, pour stratifier les comparaisons"},
    "calendar": {
        "en": "A calendar of entry cohorts",
        "fr": "Un calendrier des cohortes d'entrée"},
    "comparison": {
        "en": "A comparison pool: units that applied and did not enter",
        "fr": "Un vivier de comparaison : des unités candidates qui ne sont pas entrées"},
    "outcome": {
        "en": "An outcome observed after entry, for both groups",
        "fr": "Un résultat observé après l'entrée, pour les deux groupes"},
    "baseline": {
        "en": "The same outcome observed before entry, for both groups",
        "fr": "Le même résultat observé avant l'entrée, pour les deux groupes"},
    "support": {
        "en": "Participants who have comparable units in the pool",
        "fr": "Des participants ayant des unités comparables dans le vivier"},
}

STATUS = {
    "met": {"en": "met", "fr": "remplie"},
    "partial": {"en": "partly met", "fr": "partiellement remplie"},
    "not_met": {"en": "not met", "fr": "non remplie"},
}

REASONS = {
    "no_segmentation": {"en": "no segmentation was retained in this run",
                        "fr": "aucune segmentation n'a été retenue dans cette exécution"},
    "no_cohort": {"en": "the study pack declares no entry cohort",
                  "fr": "le dossier d'étude ne déclare pas de cohorte d'entrée"},
    "not_declared": {"en": "the study pack declares none",
                     "fr": "le dossier d'étude n'en déclare pas"},
    "no_data_dir": {"en": "declared, but no data directory was given to read it",
                    "fr": "déclaré, mais aucun répertoire de données n'a été fourni pour le lire"},
    "file_missing": {"en": "declared, but its file is not in the data directory",
                     "fr": "déclaré, mais son fichier est absent du répertoire de données"},
    "too_few": {"en": "too few units with the information",
                "fr": "trop peu d'unités disposant de l'information"},
    "needs_comparison": {"en": "needs a comparison pool first",
                         "fr": "suppose d'abord un vivier de comparaison"},
}

ESTIMATORS = {
    "raw_difference": {
        "en": "Raw difference of means (shown for reference; it mixes any effect with the differences "
              "between the two groups)",
        "fr": "Différence brute des moyennes (pour référence ; elle confond un éventuel effet avec les "
              "différences entre les deux groupes)"},
    "matched": {
        "en": "Matched comparison: difference inside cells of identical characteristics",
        "fr": "Comparaison appariée : différence au sein de cellules de caractéristiques identiques"},
    "did": {
        "en": "Difference in differences: change after entry, participants minus comparison",
        "fr": "Différence de différences : évolution après l'entrée, participants moins comparaison"},
    "matched_did": {
        "en": "Difference in differences inside the matched cells",
        "fr": "Différence de différences au sein des cellules appariées"},
}

ASSUMPTIONS = {
    "selection_on_observables": {
        "en": "Inside a cell, participants and comparison units would have had the same outcome on "
              "average without the programme. Any difference that the declared characteristics do not "
              "capture (motivation, a selection interview, an informal criterion) biases the figure.",
        "fr": "Au sein d'une cellule, participants et unités de comparaison auraient eu en moyenne le "
              "même résultat sans le programme. Toute différence que les caractéristiques déclarées ne "
              "saisissent pas (motivation, entretien de sélection, critère informel) biaise le chiffre."},
    "common_support": {
        "en": "The figure describes only the participants who have comparable units in the pool; it "
              "says nothing about the others.",
        "fr": "Le chiffre ne décrit que les participants ayant des unités comparables dans le vivier ; "
              "il ne dit rien des autres."},
    "parallel_trends": {
        "en": "Without the programme, the outcome of the two groups would have changed by the same "
              "amount. One period before entry cannot test this; several would be needed.",
        "fr": "Sans le programme, le résultat des deux groupes aurait évolué du même montant. Une seule "
              "période avant l'entrée ne permet pas de le tester ; il en faudrait plusieurs."},
    "no_interference": {
        "en": "The programme does not change the outcome of the units that did not enter (no "
              "displacement, no spill-over).",
        "fr": "Le programme ne modifie pas le résultat des unités qui ne sont pas entrées (ni éviction "
              "ni effet d'entraînement)."},
    "same_measure": {
        "en": "The outcome is measured in the same way, at the same distance from the application, "
              "for both groups.",
        "fr": "Le résultat est mesuré de la même façon, à la même distance de la candidature, pour les "
              "deux groupes."},
    "segments_descriptive": {
        "en": "Segments come from the exploratory analysis of the participants. Figures by segment are "
              "comparisons of sub-groups, less precise than the overall figure, and a difference "
              "between two segments is not tested here.",
        "fr": "Les segments proviennent de l'analyse exploratoire des participants. Les chiffres par "
              "segment sont des comparaisons de sous-groupes, moins précises que le chiffre d'ensemble, "
              "et un écart entre deux segments n'est pas testé ici."},
}
REQUIRES = {
    "raw_difference": ["same_measure"],
    "matched": ["selection_on_observables", "common_support", "no_interference", "same_measure"],
    "did": ["parallel_trends", "no_interference", "same_measure"],
    "matched_did": ["parallel_trends", "common_support", "no_interference", "same_measure"],
}

NOTE = {
    "title": {"en": "Impact evaluation: readiness and design",
              "fr": "Évaluation d'impact : préparation et plan"},
    "h_ready": {"en": "What an impact evaluation needs, and what this study has",
                "fr": "Ce qu'exige une évaluation d'impact, et ce dont dispose cette étude"},
    "h_strata": {"en": "Stratification: segments of the participants",
                 "fr": "Stratification : segments des participants"},
    "h_calendar": {"en": "Calendar by entry cohort", "fr": "Calendrier par cohorte d'entrée"},
    "h_balance": {"en": "Balance of the two groups", "fr": "Équilibre des deux groupes"},
    "h_estimates": {"en": "Estimates under stated assumptions",
                    "fr": "Estimations sous hypothèses explicites"},
    "h_segments": {"en": "Matched estimates by segment", "fr": "Estimations appariées par segment"},
    "h_assumptions": {"en": "Assumptions", "fr": "Hypothèses"},
    "no_estimate": {
        "en": "No estimate is produced: a comparison pool and an outcome observed after entry are both "
              "required. The tables above say what to collect.",
        "fr": "Aucune estimation n'est produite : un vivier de comparaison et un résultat observé après "
              "l'entrée sont tous deux nécessaires. Les tableaux ci-dessus indiquent ce qu'il faut "
              "collecter."},
    "estimate_note": {
        "en": "Each line holds only if the assumptions listed for it hold. They cannot be verified with "
              "these data. Read the lines together: where they disagree, at least one assumption fails.",
        "fr": "Chaque ligne ne vaut que si les hypothèses qui lui sont associées sont vérifiées. Ces "
              "données ne permettent pas de les vérifier. Lisez les lignes ensemble : là où elles "
              "divergent, une hypothèse au moins est en défaut."},
    "balance_note": {
        "en": "Standardised difference of means (participants minus comparison, in standard deviations "
              "of the participants). Under 0.1 in absolute value is usually read as balanced.",
        "fr": "Différence standardisée des moyennes (participants moins comparaison, en écarts-types "
              "des participants). En valeur absolue, moins de 0,1 est habituellement lu comme équilibré."},
    "withheld": {"en": "withheld", "fr": "masqué"},
    "condition": {"en": "Condition", "fr": "Condition"}, "status": {"en": "Status", "fr": "État"},
    "detail": {"en": "Detail", "fr": "Précision"},
    "segment": {"en": "Segment", "fr": "Segment"}, "units": {"en": "Participants", "fr": "Participants"},
    "cohort": {"en": "Cohort", "fr": "Cohorte"}, "comparison": {"en": "Comparison", "fr": "Comparaison"},
    "observed_p": {"en": "Outcome observed, participants", "fr": "Résultat observé, participants"},
    "observed_c": {"en": "Outcome observed, comparison", "fr": "Résultat observé, comparaison"},
    "window": {"en": "Observation window", "fr": "Fenêtre d'observation"},
    "complete": {"en": "complete", "fr": "complète"}, "open": {"en": "still open", "fr": "encore ouverte"},
    "variable": {"en": "Variable", "fr": "Variable"},
    "before": {"en": "Before matching", "fr": "Avant appariement"},
    "after": {"en": "After matching", "fr": "Après appariement"},
    "estimator": {"en": "Design", "fr": "Plan"}, "estimate": {"en": "Estimate", "fr": "Estimation"},
    "interval": {"en": "95 % interval", "fr": "Intervalle à 95 %"},
    "needs": {"en": "Holds only if", "fr": "Ne vaut que si"},
    "outcome": {"en": "Outcome", "fr": "Résultat"},
    "pool": {"en": "Comparison pool", "fr": "Vivier de comparaison"},
    "baseline_row": {"en": "outcome before entry", "fr": "résultat avant l'entrée"},
}
