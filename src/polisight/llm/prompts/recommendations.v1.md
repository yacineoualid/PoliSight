TASK: recommendations

Write at most {max_items} recommendations. Each has a title, one to three sentences in
`claims` that cite the findings, and the fields of `recommendation`:

- `horizon`: 1 (possible now with existing data and law), 2 (adjustment of instruments),
  3 (structural change);
- `actor`: who would carry it;
- `rests_on`: identifiers of the findings it rests on (never a method artefact);
- `cost_and_legal_feasibility`: one sentence;
- `dependencies`: titles of recommendations that must come first, or an empty list;
- `robustness_of_finding`: "resistant" (holds under the limits of the evidence), "bounded"
  (holds within a stated perimeter) or "conditional" (needs expert validation first);
- `equity_incidence`: who would be affected along the equity dimensions of the evidence
  (for example gender, territory). If the recommendation targets or prioritises a group,
  quote a figure of a cited finding here, or write that the incidence is unknown and must
  be assessed;
- `status_note`: write exactly "{status_note}".
