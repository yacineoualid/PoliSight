"""Fixed wording of the reports, in English and French.

Nothing here is generated: a report built from these strings and from the findings needs
no language model. The wording is descriptive; a test rejects causal vocabulary.
"""

from __future__ import annotations

LANGUAGES = ("en", "fr")

STRINGS: dict[str, tuple[str, str]] = {
    "subtitle": ("Structure of the population covered by the scheme: descriptive report",
                 "Structure de la population couverte par le dispositif : rapport descriptif"),
    "withheld": ("withheld", "non communiqué"),
    "yes": ("yes", "oui"),
    "no": ("no", "non"),
    "all": ("all", "ensemble"),
    "partial_mark": ("partial", "partielle"),
    # ------------------------------------------------------------------ front matter
    "h_identity": ("About this report", "À propos de ce rapport"),
    "study": ("Study", "Étude"),
    "run": ("Run", "Exécution"),
    "mode": ("Mode", "Mode"),
    "units": ("Units analysed", "Unités analysées"),
    "pack_version": ("Study pack version", "Version du pack d'étude"),
    "code_version": ("Software version", "Version du logiciel"),
    "data_hash": ("Fingerprint of the input data", "Empreinte des données d'entrée"),
    "min_cell": ("Minimum cell size", "Taille minimale de cellule"),
    "item": ("Item", "Élément"),
    "status": ("Status", "Statut"),
    "value": ("Value", "Valeur"),
    "status_none_validated": (
        "Status: none of the results of this report has been reviewed by an expert. Each one "
        "is a candidate, to be confirmed, amended or rejected in review.",
        "Statut : aucun résultat de ce rapport n'a été examiné par un expert. Chaque résultat "
        "est un candidat, à confirmer, amender ou rejeter lors de l'examen."),
    "status_some_validated": (
        "Status: {validated} of {total} results have been accepted in expert review; the "
        "others are candidates.",
        "Statut : {validated} résultats sur {total} ont été acceptés lors de l'examen expert ; "
        "les autres sont des candidats."),
    "status_signed_off": (
        "Status: expert review completed and signed off by {reviewer} on {date}. {validated} of "
        "{total} results were accepted; rejected results are not shown.",
        "Statut : examen expert terminé et signé par {reviewer} le {date}. {validated} résultats "
        "sur {total} ont été acceptés ; les résultats rejetés ne sont pas présentés."),
    "same_person_all": (
        "Analysis and review by the same person: {name}. Nobody else has checked these results.",
        "Analyse et relecture par la même personne : {name}. Personne d'autre n'a vérifié ces résultats."),
    "same_person_some": (
        "Analysis and review by the same person ({name}) for {n} of the {total} accepted results. Nobody "
        "else has checked these: {ids}.",
        "Analyse et relecture par la même personne ({name}) pour {n} des {total} résultats acceptés. "
        "Personne d'autre n'a vérifié ceux-ci : {ids}."),
    "elsewhere": (
        "Reviewed by {name}, from another computer (code {code}): {n} results. The signature shows that the "
        "answer comes from that computer and was not changed. It does not show that this person is "
        "independent of the analysis.",
        "Relu par {name}, depuis un autre ordinateur (code {code}) : {n} résultats. La signature montre que "
        "la réponse vient de cet ordinateur et n'a pas été modifiée. Elle ne montre pas que cette personne "
        "est indépendante de l'analyse."),
    "h_texts": ("Texts accepted in review", "Textes acceptés lors de l'examen"),
    "texts_note": (
        "These texts were drafted by a language model running inside the organisation's network, "
        "from the accepted results only, and each was accepted by the reviewer. They are informed "
        "orientations, not prescriptions, and none states an effect of the policy.",
        "Ces textes ont été rédigés par un modèle de langue fonctionnant dans le réseau de "
        "l'organisation, à partir des seuls résultats acceptés, et chacun a été accepté par "
        "l'expert. Ce sont des orientations éclairées, non des prescriptions, et aucun n'énonce "
        "un effet de la politique."),
    "named": ("named “{name}” by the reviewer", "nommé « {name} » par l'expert"),
    "h_reading": ("How to read this report", "Comment lire ce rapport"),
    "read_descriptive": (
        "The report describes how the population is structured. It measures no effect of the "
        "policy: there is no comparison group.",
        "Le rapport décrit la structure de la population. Il ne mesure aucun effet de la "
        "politique : il n'y a pas de groupe de comparaison."),
    "read_segments": (
        "Segments are a reading grid built from the data. They are not administrative "
        "categories and assign no right or obligation to a unit.",
        "Les segments sont une grille de lecture construite à partir des données. Ce ne sont "
        "pas des catégories administratives et ils n'attribuent ni droit ni obligation à une "
        "unité."),
    "read_atypical": (
        "An atypical case is an attention point for expert review. Being atypical is neither "
        "a fault nor a failure.",
        "Un cas atypique est un point d'attention pour l'examen expert. Être atypique n'est "
        "ni une faute ni un échec."),
    "read_cells": (
        "No figure rests on fewer than {min_cell} units. Smaller cells are merged into a wider "
        "category or marked as withheld, together with any cell that subtraction would give "
        "back.",
        "Aucun chiffre ne repose sur moins de {min_cell} unités. Les cellules plus petites "
        "sont fusionnées dans une catégorie plus large ou marquées comme non communiquées, "
        "avec toute cellule que l'on pourrait retrouver par soustraction."),
    "read_text": (
        "The sentences of this report come from fixed templates filled with computed "
        "figures. No language model wrote them.",
        "Les phrases de ce rapport proviennent de gabarits fixes remplis avec des chiffres "
        "calculés. Aucun modèle de langue ne les a rédigées."),
    # ---------------------------------------------------------------------- findings
    "h_findings": ("Results by evaluation function", "Résultats par fonction d'évaluation"),
    "fn_allocation": ("Allocation: who receives what", "Allocation : qui reçoit quoi"),
    "fn_steering": ("Steering: what changes over time", "Pilotage : ce qui évolue dans le temps"),
    "fn_vigilance": ("Vigilance: what calls for attention",
                     "Vigilance : ce qui appelle l'attention"),
    "fn_accountability": ("Accountability: what the data can and cannot show",
                          "Redevabilité : ce que les données montrent ou non"),
    "st_candidate": ("candidate", "candidat"),
    "st_validated": ("accepted in review", "accepté à l'examen"),
    "st_rejected": ("not retained", "non retenu"),
    "st_not_credible": ("not credible", "non crédible"),
    "st_artefact": ("method artefact", "artefact de méthode"),
    "none": ("None.", "Aucun."),
    # --------------------------------------------------------------------- structure
    "h_structure": ("Structure of the population", "Structure de la population"),
    "no_structure": (
        "No segmentation passed the filters on these data, so no segment is described. The "
        "indices below show what was examined.",
        "Aucune segmentation n'a passé les filtres sur ces données ; aucun segment n'est donc "
        "décrit. Les indices ci-dessous montrent ce qui a été examiné."),
    "c_k_selection": ("Indices for each number of segments",
                      "Indices pour chaque nombre de segments"),
    "k": ("Segments (k)", "Segments (k)"),
    "inertia": ("Inertia", "Inertie"),
    "silhouette": ("Silhouette", "Silhouette"),
    "davies_bouldin": ("Davies-Bouldin", "Davies-Bouldin"),
    "calinski_harabasz": ("Calinski-Harabasz", "Calinski-Harabasz"),
    "c_stability": ("Stability under resampling, by candidate number of segments",
                    "Stabilité au rééchantillonnage, par nombre de segments candidat"),
    "ari_mean": ("Mean agreement (ARI)", "Accord moyen (ARI)"),
    "ari_sd": ("Standard deviation", "Écart type"),
    "held_out_mean": ("Agreement on held-out units", "Accord sur les unités mises de côté"),
    "resamples": ("Resamples", "Rééchantillonnages"),
    "fig_stability": ("Mean agreement between the partition and its resampled versions "
                      "(adjusted Rand index; 1 = identical)",
                      "Accord moyen entre la partition et ses versions rééchantillonnées "
                      "(indice de Rand ajusté ; 1 = identiques)"),
    "c_agreement": ("Agreement between methods", "Accord entre les méthodes"),
    "pair": ("Pair of methods", "Paire de méthodes"),
    "ari": ("Agreement (ARI)", "Accord (ARI)"),
    "matched": ("Units matched one to one", "Unités appariées une à une"),
    "n": ("Units", "Unités"),
    "c_sizes": ("Size of the segments", "Taille des segments"),
    "segment": ("Segment", "Segment"),
    "share_pct": ("Share (%)", "Part (%)"),
    "c_medians": ("Medians by segment", "Médianes par segment"),
    "c_rates": ("Rates by segment (%)", "Taux par segment (%)"),
    "c_shares": ("Composition by segment (%)", "Composition par segment (%)"),
    "variable": ("Variable", "Variable"),
    "category": ("Category", "Catégorie"),
    # --------------------------------------------------------------------- anomalies
    "h_atypical": ("Atypical cases", "Cas atypiques"),
    "c_atypical_segment": ("Units flagged by each detector and by at least two of them",
                           "Unités signalées par chaque détecteur et par au moins deux d'entre eux"),
    "dbscan": ("Density detector (DBSCAN)", "Détecteur de densité (DBSCAN)"),
    "iforest": ("Isolation Forest", "Isolation Forest"),
    "lof": ("Local outlier factor", "Facteur local d'atypie (LOF)"),
    "concordant": ("At least two detectors", "Au moins deux détecteurs"),
    "c_atypical_profile": ("Atypical cases against the other units",
                           "Cas atypiques face aux autres unités"),
    "statistic": ("Statistic", "Statistique"),
    "median": ("median", "médiane"),
    "rate": ("rate (%)", "taux (%)"),
    "atypical": ("Atypical", "Atypiques"),
    "rest": ("Others", "Autres"),
    "atypical_note": (
        "By construction, two of the three detectors flag a fixed share of each segment. "
        "The count is a property of the settings; the profile is what carries information.",
        "Par construction, deux des trois détecteurs signalent une part fixe de chaque "
        "segment. Le nombre relève des réglages ; c'est le profil qui porte l'information."),
    # ---------------------------------------------------------------------- dynamics
    "h_dynamics": ("Entry cohorts", "Cohortes d'entrée"),
    "c_cohorts": ("Composition of each entry cohort by segment (%)",
                  "Composition de chaque cohorte d'entrée par segment (%)"),
    "cohort": ("Cohort", "Cohorte"),
    "fig_cohorts": ("Share of each segment in each entry cohort",
                    "Part de chaque segment dans chaque cohorte d'entrée"),
    "c_survival": ("Signal by cohort", "Signal par cohorte"),
    "signal_n": ("Units with the signal", "Unités avec le signal"),
    "rate_pct": ("Rate (%)", "Taux (%)"),
    "at_term": ("Term reached", "Terme atteint"),
    "survival_note": (
        "Only cohorts that have reached their term can be read. A missing signal is not an "
        "exit.",
        "Seules les cohortes arrivées à terme sont lisibles. Une absence de signal n'est pas "
        "une sortie."),
    # -------------------------------------------------------------------------- text
    "h_text": ("Free-text descriptions", "Descriptions en texte libre"),
    "c_topics": ("Topics and their most characteristic terms",
                 "Thèmes et leurs termes les plus caractéristiques"),
    "topic": ("Topic", "Thème"),
    "terms": ("Terms", "Termes"),
    "c_topic_trends": ("Direction of each topic across complete cohorts",
                       "Sens d'évolution de chaque thème sur les cohortes complètes"),
    "direction": ("Direction", "Sens"),
    "rising": ("rising", "en hausse"),
    "falling": ("falling", "en baisse"),
    "flat": ("flat", "stable"),
    "rank_correlation": ("Rank correlation with cohort", "Corrélation de rang avec la cohorte"),
    "steady": ("Steady", "Régulier"),
    "c_nomenclature": ("Topics and the official list of categories",
                       "Thèmes et nomenclature officielle"),
    "documents": ("Documents", "Documents"),
    "top_category": ("Most frequent official category", "Catégorie officielle la plus fréquente"),
    "top_category_share": ("Its share (%)", "Sa part (%)"),
    "categories": ("Official categories present", "Catégories officielles présentes"),
    "c_topics_cohort": ("Share of each topic in each cohort (%)",
                        "Part de chaque thème dans chaque cohorte (%)"),
    # ---------------------------------------------------------------------- coverage
    "h_coverage": ("What the data cover", "Ce que couvrent les données"),
    "c_contrast": ("Coverage of the sub-population `{name}` by segment",
                   "Couverture de la sous-population « {name} » par segment"),
    "inside_n": ("Units covered", "Unités couvertes"),
    "coverage_pct": ("Coverage (%)", "Couverture (%)"),
    "share_sub": ("Share of the sub-population (%)", "Part de la sous-population (%)"),
    "share_pop": ("Share of the population (%)", "Part de la population (%)"),
    "c_enrichment": ("Units matched and not matched by each enrichment",
                     "Unités appariées et non appariées par chaque enrichissement"),
    "link": ("Enrichment", "Enrichissement"),
    "group": ("Group", "Groupe"),
    "matched_group": ("matched", "appariées"),
    "unmatched_group": ("not matched", "non appariées"),
    "coverage_note": (
        "Units reached by an enrichment are not a random sample. What is observed on them "
        "describes them, not the whole population. The full comparison is in the exported "
        "tables.",
        "Les unités atteintes par un enrichissement ne forment pas un échantillon aléatoire. "
        "Ce qui y est observé les décrit elles, non l'ensemble de la population. La "
        "comparaison complète figure dans les tableaux exportés."),
    # ------------------------------------------------------------------------ limits
    "h_limits": ("Limits", "Limites"),
    "family": ("Family", "Famille"),
    "limit": ("Limit", "Limite"),
    "fam_data": ("data", "données"),
    "fam_method": ("method", "méthode"),
    "fam_scope": ("scope", "périmètre"),
    "fam_documents": ("documents", "documents"),
    "fam_qualitative": ("contributions", "contributions"),
    "h_rejected": ("Structures examined and not retained",
                   "Structures examinées et non retenues"),
    "rejected_intro": (
        "Results that failed a filter and method artefacts are kept on record with their "
        "reason.",
        "Les résultats qui ont échoué à un filtre et les artefacts de méthode sont conservés "
        "avec leur motif."),
    "reason": ("Reason", "Motif"),
    # ------------------------------------------------------------------------- annex
    "h_annex": ("Methods annex", "Annexe méthodologique"),
    "h_filters": ("The four filters", "Les quatre filtres"),
    "filter_statistical": (
        "Statistical validity: the result rests on enough units and on a partition whose "
        "quality indices are reported.",
        "Validité statistique : le résultat repose sur assez d'unités et sur une partition "
        "dont les indices de qualité sont rapportés."),
    "filter_robustness": (
        "Robustness: the structure holds under resampling, across three methods and on "
        "principal components.",
        "Robustesse : la structure tient au rééchantillonnage, entre trois méthodes et sur "
        "les composantes principales."),
    "filter_interpretability": (
        "Interpretability: each segment departs from the population on variables that can be "
        "named.",
        "Interprétabilité : chaque segment se distingue de la population sur des variables "
        "que l'on peut nommer."),
    "filter_expert": (
        "Expert review: a person who knows the scheme accepts, amends or rejects the result. "
        "Until then it stays a candidate.",
        "Examen expert : une personne qui connaît le dispositif accepte, amende ou rejette le "
        "résultat. D'ici là, il reste un candidat."),
    "c_filters": ("Filters of each result", "Filtres de chaque résultat"),
    "finding": ("Result", "Résultat"),
    "f_statistical": ("Statistical", "Statistique"),
    "f_robustness": ("Robustness", "Robustesse"),
    "f_interpretability": ("Interpretability", "Interprétabilité"),
    "f_expert": ("Expert", "Expert"),
    "fs_pass": ("passed", "passé"),
    "fs_fail": ("failed", "échoué"),
    "fs_pending": ("pending", "en attente"),
    "fs_not_assessed": ("not assessed", "non évalué"),
    "fs_accepted": ("accepted", "accepté"),
    "fs_amended": ("amended", "amendé"),
    "fs_rejected": ("rejected", "rejeté"),
    "h_parameters": ("Settings", "Réglages"),
    "c_parameters": ("Settings of the analysis", "Réglages de l'analyse"),
    "parameter": ("Setting", "Réglage"),
    "h_steps": ("Recorded steps", "Étapes enregistrées"),
    "c_steps": ("Operations written in the journal, by step",
                "Opérations inscrites au journal, par étape"),
    "step": ("Step", "Étape"),
    "operations": ("Operations", "Opérations"),
    "h_quality": ("Data quality audit", "Audit de qualité des données"),
    "c_quality": ("Checkpoints of the preparation", "Points de contrôle de la préparation"),
    "checkpoint": ("Checkpoint", "Point de contrôle"),
    "count": ("Count", "Nombre"),
    "h_disclosure": ("Disclosure control", "Contrôle de divulgation"),
    "disclosure_text": (
        "Every table of this report passed the disclosure gate. {merged} small categories "
        "were merged and {withheld} cells were withheld across {tables} tables. Extremes of "
        "a variable are never shown, and a median is shown only when it rests on at least "
        "{double} units.",
        "Chaque tableau de ce rapport est passé par le contrôle de divulgation. {merged} "
        "petites catégories ont été fusionnées et {withheld} cellules n'ont pas été "
        "communiquées, sur {tables} tableaux. Les valeurs extrêmes d'une variable ne sont "
        "jamais montrées, et une médiane n'est montrée que si elle repose sur au moins "
        "{double} unités."),
    "h_software": ("Software", "Logiciels"),
    "c_software": ("Versions used for this run", "Versions utilisées pour cette exécution"),
    "component": ("Component", "Composant"),
    "version": ("Version", "Version"),
    "mode_product": ("product", "produit"),
    "mode_replication": ("replication of the reference scripts",
                         "réplication des scripts de référence"),
    "other_category": ("other (aggregated)", "autres (regroupées)"),
}

# Reasons recorded by the pipeline, for the French report.
REASONS_FR = {
    "not the most stable candidate": "n'est pas le candidat le plus stable",
    "another k is fixed by the study configuration":
        "un autre k est fixé par la configuration de l'étude",
    "method artefact: full covariance on a space with many indicator columns":
        "artefact de méthode : covariance complète sur un espace à nombreuses colonnes indicatrices",
    "method artefact: implausible share flagged by one detector":
        "artefact de méthode : part invraisemblable signalée par un détecteur",
}


def text(key: str, lang: str, **values: object) -> str:
    """The wording of `key` in `lang`, with its placeholders filled."""
    sentence = STRINGS[key][LANGUAGES.index(lang)]
    return sentence.format(**values) if values else sentence
