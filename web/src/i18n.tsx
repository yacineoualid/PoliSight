import { createContext, useContext } from "react";
import type { Lang, Localised } from "./api";

const en = {
  appTagline: "Evidence from programme data, validated before it is read",
  signIn: "Sign in", signOut: "Sign out", username: "User name", password: "Password",
  signInFailed: "Wrong user name or password.", language: "Language",
  onPremise: "This application runs inside your organisation's network. Nothing is sent outside.",
  role_administrator: "Administrator", role_analyst: "Analyst", role_reviewer: "Reviewer",
  role_decision_maker: "Decision-maker",
  studies: "Studies", administration: "Administration", newStudy: "New study", title: "Title",
  studyPack: "Study pack", dataDirectory: "Data directory on the server",
  dataDirectoryHelp: "An absolute path inside a directory the administrator declared. Files are read in place and never uploaded through the browser.",
  create: "Create", cancel: "Cancel", startRun: "Start a run", seed: "Seed (optional)",
  noStudies: "No study yet.", noStudiesDecider: "No run has been signed off by a reviewer yet.",
  runs: "Runs", run: "Run", open: "Open", units: "Units", segments: "Segments", findings: "Findings",
  withheldCells: "Withheld cells", status: "Status", createdBy: "Created by", createdAt: "Created",
  signedOff: "Signed off", notSignedOff: "Review open", running: "running", queued: "queued",
  done: "done", failed: "failed", step: "Step", step_prepare: "Preparing the data",
  step_analyse: "Analysing", step_report: "Writing protected exports and reports", step_draft: "Drafting",
  step_: "Waiting", runFailed: "The run failed", noStableStructure: "no stable segmentation",
  tab_overview: "Overview", tab_quality: "Data quality", tab_structure: "Structure",
  tab_atypical: "Atypical cases", tab_dynamics: "Dynamics", tab_text: "Text", tab_findings: "Findings and review",
  tab_insights: "Insights and recommendations", tab_reports: "Reports", tab_compare: "Compare runs",
  minCellNote: "Every figure shown here passed the disclosure gate: no cell describes fewer than {n} units. A withheld cell is shown as “withheld”.",
  withheld: "withheld", showAll: "Show all {n} rows", rows: "{n} rows", noData: "Nothing to show.",
  limitsRegister: "Limits of this run", runRecord: "Run record", mode: "Mode", codeVersion: "Code version",
  findingsByStatus: "Findings by status", st_candidate: "Candidate", st_validated: "Validated",
  st_rejected: "Rejected", st_artefact: "Artefact",
  journal: "Preparation journal", journalNote: "Operations applied to the data, with counts. No value of a row is recorded.",
  segmentShares: "Share of units in each segment", segmentSharesSub: "Percent of units, retained segmentation",
  kSelection: "Mean silhouette by number of segments", kSelectionSub: "Higher is better separated; values near 0 mean overlap",
  stabilityChart: "Stability under resampling by number of segments", stabilityChartSub: "Mean adjusted Rand index over resamples (1 = identical partitions)",
  segmentsNotCategories: "Segments are a reading grid of the population. They are not administrative categories and carry no rights.",
  atypicalNote: "An atypical case is a unit whose profile is unusual among its peers on the variables used. It is a prompt for examination by someone who knows the field, never a judgement on the unit.",
  cohortComposition: "Segment composition of each cohort", cohortCompositionSub: "Percent of the cohort's units",
  survivalSignal: "Survival signal by cohort", survivalSignalSub: "Percent of the cohort with the signal; hollow bars: observation window not complete",
  notAtTerm: "window not complete", atTerm: "window complete",
  dynamicsNote: "Differences between cohorts describe composition. Nothing here measures an effect of the policy.",
  topicsByCohort: "Topics by cohort", topicsByCohortSub: "Percent of the cohort's documents", topicTerms: "Most characteristic terms of each topic",
  topic: "Topic", cohort: "Cohort", segment: "Segment", tableView: "Table", otherTables: "Other tables",
  all: "All", awaiting: "{n} findings await a decision", reviewComplete: "Every finding has a decision.",
  signOff: "Sign off the review", signedOffBy: "Signed off by {who} on {when}",
  signOffHelp: "Signing off opens validated findings to decision-makers. A later decision reopens the review.",
  filter_statistical: "Statistical", filter_robustness: "Robustness", filter_interpretability: "Interpretability",
  filter_expert: "Expert", evidence: "Evidence", statistics: "Figures", expertQuestions: "Questions for the reviewer",
  limits: "Limits", reason: "Reason", decision: "Decision", nameIt: "Name given by the reviewer",
  comment: "Comment", accept: "Accept", amend: "Accept with amendment", reject: "Reject",
  lastDecision: "{decision} by {who}", dec_accepted: "Accepted", dec_amended: "Amended", dec_rejected: "Rejected",
  notReviewable: "Kept and shown with its reason; it cannot be validated.",
  details: "Details", value: "Value", of: "of",
  draftBanner: "Texts below were written by a language model running inside your network, from validated findings only. A text is a draft until a reviewer accepts it.",
  acceptedBanner: "Texts accepted by a reviewer. They are informed orientations, not prescriptions, and none states an effect of the policy.",
  noLlm: "No model server is configured. An administrator can declare one; the platform works fully without it.",
  generate: "Generate drafts", generating: "Generating", tasks: "Texts to draft", draftLanguage: "Language of the drafts",
  noDrafts: "No text yet.", draft: "Draft", accepted: "Accepted", edited: "Edited", rejected: "Rejected",
  fallback: "template (no model text kept)", model: "model", cites: "Rests on",
  horizon1: "Horizon 1 · possible now", horizon2: "Horizon 2 · adjustment of instruments",
  horizon3: "Horizon 3 · structural change", actor: "Actor", feasibility: "Cost and legal feasibility",
  equity: "Equity incidence", robustnessOf: "Robustness of the finding", aggregateView: "Aggregate view",
  structuralView: "Structural view", readings: "Possible readings",
  kind_segment_naming: "Proposed segment names", kind_narration: "Narration of findings", kind_contrast: "Aggregate and structural views",
  kind_implications: "Implications", kind_recommendations: "Recommendations", kind_limits: "Limits in plain words",
  kind_expert_questions: "Questions for the expert review", kind_qa: "Answers",
  reportsNote: "Reports are generated from the same protected exports. Each download is recorded in the audit log with the file's checksum.",
  download: "Download", compareWith: "Compare with run", compareNone: "This study has no other finished run.",
  earlier: "A (earlier)", later: "B (later)", sameData: "Same source data", samePack: "Same pack version",
  yes: "yes", no: "no", stability: "Stability", silhouette: "Silhouette", agreement: "Agreement of the two segmentations",
  agreementNote: "Computed on the units present in both runs, through each run's vault, in memory. Only the indices are shown.",
  commonUnits: "Units in both runs", ari: "Adjusted Rand index", sameSegment: "Units kept together (%)",
  agreementUnavailable: "Not available", change: "Change", users: "Users", auditLog: "Audit log", languageModel: "Language model",
  role: "Role", active: "Active", addUser: "Add a user", deactivate: "Deactivate", activate: "Activate",
  passwordRule: "12 characters or more", when: "When", who: "Who", action: "Action", detail: "Detail", study: "Study",
  auditNote: "Append-only. Entries hold identifiers and counts, never content.", newer: "Newer", older: "Older",
  llmNote: "The server must be inside the organisation's network: loopback, private or link-local addresses only. Hosted model tags are refused.",
  baseUrl: "Server address (OpenAI-compatible)", modelTag: "Model", save: "Save", remove: "Remove", check: "Check",
  usable: "Usable", notUsable: "Not usable", notConfigured: "Not configured", loading: "Loading",
  errorPrefix: "Error", adminNoContent: "Administrators manage accounts and settings and do not see study content.",
};

type Key = keyof typeof en;

const fr: Record<Key, string> = {
  appTagline: "Des constats tirés des données de programme, validés avant d'être lus",
  signIn: "Se connecter", signOut: "Se déconnecter", username: "Nom d'utilisateur", password: "Mot de passe",
  signInFailed: "Nom d'utilisateur ou mot de passe incorrect.", language: "Langue",
  onPremise: "Cette application fonctionne à l'intérieur du réseau de votre organisation. Rien n'est envoyé à l'extérieur.",
  role_administrator: "Administrateur", role_analyst: "Analyste", role_reviewer: "Expert relecteur",
  role_decision_maker: "Décideur",
  studies: "Études", administration: "Administration", newStudy: "Nouvelle étude", title: "Titre",
  studyPack: "Pack d'étude", dataDirectory: "Répertoire des données sur le serveur",
  dataDirectoryHelp: "Un chemin absolu situé dans un répertoire déclaré par l'administrateur. Les fichiers sont lus sur place et ne transitent jamais par le navigateur.",
  create: "Créer", cancel: "Annuler", startRun: "Lancer une exécution", seed: "Graine (facultatif)",
  noStudies: "Aucune étude pour l'instant.", noStudiesDecider: "Aucune exécution n'a encore été validée par un expert.",
  runs: "Exécutions", run: "Exécution", open: "Ouvrir", units: "Unités", segments: "Segments", findings: "Constats",
  withheldCells: "Cellules masquées", status: "État", createdBy: "Créée par", createdAt: "Créée le",
  signedOff: "Revue signée", notSignedOff: "Revue en cours", running: "en cours", queued: "en attente",
  done: "terminée", failed: "échec", step: "Étape", step_prepare: "Préparation des données",
  step_analyse: "Analyse", step_report: "Écriture des exports protégés et des rapports", step_draft: "Rédaction",
  step_: "En attente", runFailed: "L'exécution a échoué", noStableStructure: "pas de segmentation stable",
  tab_overview: "Vue d'ensemble", tab_quality: "Qualité des données", tab_structure: "Structure",
  tab_atypical: "Cas atypiques", tab_dynamics: "Dynamiques", tab_text: "Texte", tab_findings: "Constats et revue",
  tab_insights: "Enseignements et recommandations", tab_reports: "Rapports", tab_compare: "Comparer des exécutions",
  minCellNote: "Chaque chiffre affiché a franchi le contrôle de divulgation : aucune cellule ne décrit moins de {n} unités. Une cellule masquée est affichée « masqué ».",
  withheld: "masqué", showAll: "Afficher les {n} lignes", rows: "{n} lignes", noData: "Rien à afficher.",
  limitsRegister: "Limites de cette exécution", runRecord: "Fiche de l'exécution", mode: "Mode", codeVersion: "Version du code",
  findingsByStatus: "Constats par statut", st_candidate: "Candidat", st_validated: "Validé",
  st_rejected: "Rejeté", st_artefact: "Artefact",
  journal: "Journal de préparation", journalNote: "Opérations appliquées aux données, avec leurs effectifs. Aucune valeur de ligne n'est consignée.",
  segmentShares: "Part des unités dans chaque segment", segmentSharesSub: "En pourcentage des unités, segmentation retenue",
  kSelection: "Silhouette moyenne selon le nombre de segments", kSelectionSub: "Plus élevée : segments mieux séparés ; proche de 0 : recouvrement",
  stabilityChart: "Stabilité au rééchantillonnage selon le nombre de segments", stabilityChartSub: "Indice de Rand ajusté moyen sur les rééchantillonnages (1 = partitions identiques)",
  segmentsNotCategories: "Les segments sont une grille de lecture de la population. Ce ne sont pas des catégories administratives et ils n'ouvrent aucun droit.",
  atypicalNote: "Un cas atypique est une unité dont le profil est inhabituel parmi ses pairs sur les variables utilisées. C'est une invitation à l'examen par une personne qui connaît le terrain, jamais un jugement sur l'unité.",
  cohortComposition: "Composition en segments de chaque cohorte", cohortCompositionSub: "En pourcentage des unités de la cohorte",
  survivalSignal: "Signal de survie par cohorte", survivalSignalSub: "Pourcentage de la cohorte présentant le signal ; barres creuses : fenêtre d'observation incomplète",
  notAtTerm: "fenêtre incomplète", atTerm: "fenêtre complète",
  dynamicsNote: "Les écarts entre cohortes décrivent une composition. Rien ici ne mesure un effet de la politique.",
  topicsByCohort: "Thèmes par cohorte", topicsByCohortSub: "En pourcentage des documents de la cohorte", topicTerms: "Termes les plus caractéristiques de chaque thème",
  topic: "Thème", cohort: "Cohorte", segment: "Segment", tableView: "Tableau", otherTables: "Autres tableaux",
  all: "Tous", awaiting: "{n} constats attendent une décision", reviewComplete: "Chaque constat a reçu une décision.",
  signOff: "Signer la revue", signedOffBy: "Revue signée par {who} le {when}",
  signOffHelp: "La signature ouvre les constats validés aux décideurs. Une décision ultérieure rouvre la revue.",
  filter_statistical: "Statistique", filter_robustness: "Robustesse", filter_interpretability: "Interprétabilité",
  filter_expert: "Expert", evidence: "Éléments", statistics: "Chiffres", expertQuestions: "Questions pour l'expert",
  limits: "Limites", reason: "Motif", decision: "Décision", nameIt: "Nom donné par l'expert",
  comment: "Commentaire", accept: "Accepter", amend: "Accepter avec amendement", reject: "Rejeter",
  lastDecision: "{decision} par {who}", dec_accepted: "Accepté", dec_amended: "Amendé", dec_rejected: "Rejeté",
  notReviewable: "Conservé et affiché avec son motif ; il ne peut pas être validé.",
  details: "Détails", value: "Valeur", of: "sur",
  draftBanner: "Les textes ci-dessous ont été rédigés par un modèle de langue fonctionnant dans votre réseau, à partir des seuls constats validés. Un texte reste un brouillon tant qu'un expert ne l'a pas accepté.",
  acceptedBanner: "Textes acceptés par un expert. Ce sont des orientations éclairées, non des prescriptions, et aucun n'énonce un effet de la politique.",
  noLlm: "Aucun serveur de modèle n'est configuré. Un administrateur peut en déclarer un ; la plateforme fonctionne entièrement sans lui.",
  generate: "Générer des brouillons", generating: "Génération", tasks: "Textes à rédiger", draftLanguage: "Langue des brouillons",
  noDrafts: "Aucun texte pour l'instant.", draft: "Brouillon", accepted: "Accepté", edited: "Modifié", rejected: "Rejeté",
  fallback: "gabarit (aucun texte du modèle conservé)", model: "modèle", cites: "Repose sur",
  horizon1: "Horizon 1 · possible dès maintenant", horizon2: "Horizon 2 · ajustement des instruments",
  horizon3: "Horizon 3 · changement structurel", actor: "Acteur", feasibility: "Coût et faisabilité juridique",
  equity: "Incidence en équité", robustnessOf: "Robustesse du constat", aggregateView: "Lecture agrégée",
  structuralView: "Lecture structurelle", readings: "Lectures possibles",
  kind_segment_naming: "Noms de segments proposés", kind_narration: "Narration des constats", kind_contrast: "Lectures agrégée et structurelle",
  kind_implications: "Implications", kind_recommendations: "Recommandations", kind_limits: "Limites en langage clair",
  kind_expert_questions: "Questions pour la revue experte", kind_qa: "Réponses",
  reportsNote: "Les rapports sont produits à partir des mêmes exports protégés. Chaque téléchargement est consigné dans le journal d'audit avec l'empreinte du fichier.",
  download: "Télécharger", compareWith: "Comparer avec l'exécution", compareNone: "Cette étude n'a pas d'autre exécution terminée.",
  earlier: "A (antérieure)", later: "B (postérieure)", sameData: "Mêmes données sources", samePack: "Même version du pack",
  yes: "oui", no: "non", stability: "Stabilité", silhouette: "Silhouette", agreement: "Accord entre les deux segmentations",
  agreementNote: "Calculé sur les unités présentes dans les deux exécutions, au travers du coffre de chacune, en mémoire. Seuls les indices sont affichés.",
  commonUnits: "Unités communes", ari: "Indice de Rand ajusté", sameSegment: "Unités restées ensemble (%)",
  agreementUnavailable: "Non disponible", change: "Écart", users: "Utilisateurs", auditLog: "Journal d'audit", languageModel: "Modèle de langue",
  role: "Rôle", active: "Actif", addUser: "Ajouter un utilisateur", deactivate: "Désactiver", activate: "Activer",
  passwordRule: "12 caractères ou plus", when: "Quand", who: "Qui", action: "Action", detail: "Détail", study: "Étude",
  auditNote: "En ajout seul. Les entrées contiennent des identifiants et des effectifs, jamais de contenu.", newer: "Plus récents", older: "Plus anciens",
  llmNote: "Le serveur doit se trouver dans le réseau de l'organisation : adresses de bouclage, privées ou de lien local uniquement. Les modèles hébergés sont refusés.",
  baseUrl: "Adresse du serveur (compatible OpenAI)", modelTag: "Modèle", save: "Enregistrer", remove: "Retirer", check: "Vérifier",
  usable: "Utilisable", notUsable: "Non utilisable", notConfigured: "Non configuré", loading: "Chargement",
  errorPrefix: "Erreur", adminNoContent: "Les administrateurs gèrent les comptes et les réglages et ne voient pas le contenu des études.",
};

const STRINGS: Record<Lang, Record<Key, string>> = { en, fr };
// Writing direction per language: a right-to-left language only needs an entry here,
// the style sheet uses logical properties throughout.
export const DIRECTION: Record<Lang, "ltr" | "rtl"> = { en: "ltr", fr: "ltr" };
export const LANGS: Lang[] = ["en", "fr"];

export interface I18n {
  lang: Lang;
  t: (key: Key, values?: Record<string, string | number>) => string;
  /** A key built at run time (a status, a role); falls back to the raw word. */
  tk: (prefix: string, word: string) => string;
  pick: (text: Localised | undefined) => string;
  num: (value: number, digits?: number) => string;
  date: (iso: string | null | undefined) => string;
}

export function makeI18n(lang: Lang): I18n {
  const strings = STRINGS[lang];
  const t: I18n["t"] = (key, values) =>
    strings[key].replace(/\{(\w+)\}/g, (_, name: string) => String(values?.[name] ?? ""));
  return {
    lang, t,
    tk: (prefix, word) => (strings as Record<string, string>)[`${prefix}${word}`] ?? word.replace(/_/g, " "),
    pick: (text) => text?.[lang] ?? text?.en ?? "",
    num: (value, digits = 1) =>
      new Intl.NumberFormat(lang, { maximumFractionDigits: Number.isInteger(value) ? 0 : digits }).format(value),
    date: (iso) => (iso ? new Intl.DateTimeFormat(lang, { dateStyle: "medium", timeStyle: "short" })
      .format(new Date(iso)) : ""),
  };
}

export const I18nContext = createContext<I18n>(makeI18n("en"));
export const useI18n = (): I18n => useContext(I18nContext);
