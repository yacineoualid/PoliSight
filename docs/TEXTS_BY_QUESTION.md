# Texts by evaluation question

Written by `python tools/build_readings_doc.py` from `src/polisight/readings/`. Change the YAML files there,
not this page.

**Submitted to the author.** The scale of certainty and the points by kind of policy are evaluation practice
more than software. They are not final before the author has read them.

## The sections

| Section | In French | Written by |
|---|---|---|
| Where this question stands | Où en est cette question | PoliSight, always |
| Answer in brief | Réponse en bref | PoliSight, or a local model once a reviewer accepted its text |
| What was observed | Ce qui a été observé | PoliSight, or a local model once a reviewer accepted its text |
| How sure we are | Quelle confiance accorder à ce résultat | PoliSight, always |
| What cannot be concluded | Ce qui ne peut pas être conclu | PoliSight, always |
| What to look at next | Ce qu'il faut regarder ensuite | PoliSight, or a local model once a reviewer accepted its text |

"Where this question stands" replaces the others when a question has no accepted answer. The method, the
interval and the identifier of a result are written after each sentence by PoliSight, whoever wrote the
sentence.

## The scale: how sure we are

It speaks of the evidence behind an answer, never of the policy nor of a unit. When several reasons apply, the
lowest step is kept. A cost is never surer than the effect it rests on.

| Step | In French | When |
|---|---|---|
| Solid | Solide | an effect was detected by a design that the way of assigning the policy allows, every check passed, and the analysis was planned; or the groups of a population are stable and do not overlap |
| With reservations | Avec des réserves | the method rests on assumptions that the data cannot prove; or a check gave a warning; or no effect was detected; or groups overlap; or the answer is a simulation, a cost with figures entered by hand, a document, or contributions coded with an agreement of at least 0.80 |
| Fragile | Fragile | the analysis was not planned; or several methods disagree; or no stable group was found; or the data hold only today's beneficiaries; or the effect is an entered assumption; or the agreement on the contributions is under 0.80 |

A question whose results all failed a decisive check, or were refused by the reviewer, has no step: "No
credible result".

## What cannot be concluded

PoliSight derives it from the results: checks that failed, effects that were not detected, analyses outside
the plan, and the limits of the methods. The template adds one sentence.

| Template | Method | Sentence | In French |
|---|---|---|---|
| Effect of the policy | `impact.experiment` | The result holds for the units that were drawn, in the conditions of the trial. | Le résultat vaut pour les unités tirées au sort, dans les conditions de l'essai. |
| Effect of the policy | `impact.matching` | Units are compared on what the files record. A difference that no file records can explain part of the result. | Les unités sont comparées sur ce que les fichiers enregistrent. Une différence qu'aucun fichier n'enregistre peut expliquer une partie du résultat. |
| Effect of the policy | `impact.did` | Nobody can observe how the units covered would have evolved without the policy. The comparison takes the place of that evolution. | Personne ne peut observer comment les unités couvertes auraient évolué sans la politique. La comparaison tient lieu de cette évolution. |
| Effect of the policy | `impact.staggered` | Nobody can observe how the units covered would have evolved without the policy. Those not covered yet take the place of that evolution. | Personne ne peut observer comment les unités couvertes auraient évolué sans la politique. Celles qui ne sont pas encore couvertes tiennent lieu de cette évolution. |
| Effect of the policy | `impact.synthetic_control` | The result holds for the places studied. It cannot be extended to others. | Le résultat vaut pour les lieux étudiés. Il ne peut pas être étendu à d'autres. |
| Effect of the policy | `impact.its` | Anything else that changed at the same date is mixed with the policy. | Tout ce qui a changé à la même date se confond avec la politique. |
| Effect of the policy | any other | An effect on the outcomes that were measured says nothing of the others. | Un effet sur les résultats mesurés ne dit rien des autres. |
| How it works | any other | This describes how well each step is documented. It does not measure an effect of the policy. | Ceci décrit à quel point chaque étape est étayée. Cela ne mesure pas un effet de la politique. |
| How it works | any other | What is seen at the end of a path says nothing of its middle. | Ce que l'on observe au bout d'un chemin ne dit rien de son milieu. |
| Who the policy reaches | any other | A description of those who were reached says nothing of an effect. | Décrire qui a été atteint ne dit rien d'un effet. |
| What another rule would change | any other | The calculation says who would enter and at what cost, not what it would do for them. | Le calcul dit qui entrerait et à quel coût, non ce que cela leur apporterait. |
| Costs and results | any other | Only the costs and results that were declared are counted. | Seuls les coûts et les résultats déclarés sont comptés. |
| What documents and people say | `qualitative.themes` | A subject raised often is not always the one that matters most to those concerned. | Un sujet souvent évoqué n'est pas toujours celui qui compte le plus pour les personnes concernées. |
| What documents and people say | any other | What documents state and what people say does not measure an effect. | Ce qu'énoncent les documents et ce que disent les gens ne mesure pas un effet. |

## How it works: the words of the theory of change

A question on how the policy works is answered from the results that an analyst placed on the links of the
theory of change and that a reviewer accepted. **No model words it**: these sentences are a closed list. A
link has one of five states, and no count nor score. The scale stops at "With "
                                                                        "reservations", since no design has
estimated a link, and falls to "Fragile" as long as one of the links asked about is not documented.

| Where | Sentence | In French |
|---|---|---|
| a link that a result speaks for, and none against | Documented by accepted evidence: {links}. | Étayé par des éléments validés : {links}. |
| a link that a result speaks against, and none for | Accepted evidence goes against it: {links}. | Des éléments validés vont à son encontre : {links}. |
| a link with both | Accepted evidence points both ways: {links}. | Des éléments validés vont dans les deux sens : {links}. |
| a link where results were placed and none settles it | Examined, and not settled: {links}. | Examiné, sans conclusion : {links}. |
| a link on which nothing was accepted | Nobody has examined it: {links}. | Personne ne l'a examiné : {links}. |
| a result placed for a link | {link}. For it: {why} | {link}. En sa faveur : {why} |
| a result placed against it | {link}. Against it: {why} | {link}. À son encontre : {why} |
| a result that does not settle it | {link}. Without settling it: {why} | {link}. Sans conclure : {why} |
| a factor outside the policy | Outside the policy, “{factor}” counts: {why} | Hors de la politique, « {factor} » joue : {why} |
| a factor outside the policy | Outside the policy, “{factor}” does not count: {why} | Hors de la politique, « {factor} » ne joue pas : {why} |
| a factor outside the policy | Outside the policy, “{factor}”, without settling it: {why} | Hors de la politique, « {factor} », sans conclure : {why} |
| how sure we are | No design has estimated a link. Each one is documented by results that a person placed there and that a reviewer accepted. | Aucun plan d'évaluation n'a estimé un lien. Chacun est étayé par des résultats qu'une personne y a placés et qu'un relecteur a acceptés. |
| how sure we are | Not every step is documented: {links}. | Toutes les étapes ne sont pas étayées : {links}. |
| how sure we are | What documents this step is itself fragile: {links}. | Ce qui étaye cette étape est lui-même fragile : {links}. |
| what to look at next | Look for evidence on: {links}. | Cherchez des éléments sur : {links}. |
| what to look at next | Outside the policy, look at: {links}. | Hors de la politique, examinez : {links}. |

## What to look at next: points by kind of policy

A model may choose one or two of them and word them for the policy; without a model, the first two are shown.
The evaluator has the whole list next to each question. In the last column, the text a point suits best comes
first.

### Any kind of policy

| Point | Question | In French | Used for |
|---|---|---|---|
| Those who are not there | Who is concerned by the policy and does not appear in the data or among those who answered? | Qui est concerné par la politique et n'apparaît ni dans les données ni parmi les réponses ? | Who the policy reaches; What documents and people say |
| Equity | Do women and men, territories or income groups gain from it in the same way? | Les femmes et les hommes, les territoires ou les groupes de revenu en bénéficient-ils de la même façon ? | Who the policy reaches; Effect of the policy; What another rule would change |
| Other changes | What else changed at the same time, for the same people or places? | Qu'est-ce qui a changé d'autre au même moment, pour les mêmes personnes ou les mêmes lieux ? | Effect of the policy; How it works |
| Later | Would the result be the same a few years later, and will the data allow it to be checked? | Le résultat serait-il le même quelques années plus tard, et les données permettront-elles de le vérifier ? | Effect of the policy; Costs and results |
| What is not counted | Which costs or benefits are borne by others and appear in no account? | Quels coûts ou quels avantages sont supportés par d'autres et ne figurent dans aucun compte ? | Costs and results |
| Text and practice | Is what the text provides for done in the same way everywhere? | Ce que le texte prévoit est-il fait de la même façon partout ? | What documents and people say; How it works |

### Tax or transfer

| Point | Question | In French | Used for |
|---|---|---|---|
| Take-up | Do all those who are entitled claim it? Who does not, and why? | Toutes les personnes qui y ont droit le demandent-elles ? Qui ne le fait pas, et pourquoi ? | Who the policy reaches; Effect of the policy; What another rule would change; What documents and people say |
| Around the threshold | Can people or firms adjust what they declare to be on the right side of the threshold? | Les personnes ou les entreprises peuvent-elles ajuster ce qu'elles déclarent pour être du bon côté du seuil ? | Effect of the policy; What another rule would change |
| Other rights | Does another benefit or tax change at the same level, so that the two cannot be told apart? | Une autre aide ou un autre impôt change-t-il au même niveau, si bien que l'on ne peut les distinguer ? | Effect of the policy; What another rule would change |
| Without it | Would those who receive it have done the same thing without it? | Les bénéficiaires auraient-ils fait la même chose sans elle ? | Effect of the policy; Costs and results |
| Cost of handling | What do the forms and checks cost, to the administration and to those who apply? | Que coûtent les formalités et les contrôles, à l'administration et à celles et ceux qui demandent ? | Costs and results; What documents and people say |

### Regulation

| Point | Question | In French | Used for |
|---|---|---|---|
| Cost of complying | What does the rule cost those who must follow it, and do small ones bear more of it? | Que coûte la règle à ceux qui doivent la suivre, et pèse-t-elle davantage sur les petits ? | Costs and results; Effect of the policy; What documents and people say |
| Before the start | What changed between the announcement and the start, when everybody already knew? | Qu'est-ce qui a changé entre l'annonce et l'entrée en vigueur, quand tout le monde savait déjà ? | Effect of the policy |
| Next door | Did the problem move to places or activities that the rule does not cover? | Le problème s'est-il déplacé vers des lieux ou des activités que la règle ne couvre pas ? | Effect of the policy; Who the policy reaches |
| Checks | Is the rule checked, and in the same way everywhere? | La règle est-elle contrôlée, et de la même façon partout ? | What documents and people say; Effect of the policy |
| Exemptions | Who is exempt, and is it still justified? | Qui bénéficie d'une dérogation, et est-elle toujours justifiée ? | What another rule would change; Who the policy reaches; What documents and people say |

### Programme

| Point | Question | In French | Used for |
|---|---|---|---|
| Who applied | Who applied, who was turned down, and who left on the way? | Qui a candidaté, qui a été refusé, et qui est parti en cours de route ? | Who the policy reaches; Effect of the policy |
| What the others had | What did those who did not take part receive instead? | Qu'ont reçu à la place les personnes qui n'ont pas participé ? | Effect of the policy |
| As planned | Was the programme delivered as planned, in every place? | Le programme a-t-il été mis en œuvre comme prévu, partout ? | What documents and people say; Effect of the policy |
| On a larger scale | Could it keep its quality with many more participants? | Garderait-il sa qualité avec beaucoup plus de participants ? | Costs and results; What another rule would change |
| Once it is over | What remains when the support ends? | Que reste-t-il lorsque l'accompagnement s'arrête ? | Effect of the policy; Costs and results |

### Investment

| Point | Question | In French | Used for |
|---|---|---|---|
| Time | Has enough time passed for a result to appear? | S'est-il écoulé assez de temps pour qu'un résultat apparaisse ? | Effect of the policy; Costs and results |
| Without public money | Would it have been built without public money, later or elsewhere? | Aurait-il été construit sans argent public, plus tard ou ailleurs ? | Effect of the policy; Costs and results |
| Upkeep | Who pays for the upkeep, and is it planned? | Qui paie l'entretien, et est-il prévu ? | Costs and results; What documents and people say |
| Use | Who really uses it, and how much? | Qui s'en sert réellement, et combien ? | Who the policy reaches; What documents and people say; What another rule would change |
| Moved or new | Is the activity new, or did it move from another place? | L'activité est-elle nouvelle, ou s'est-elle déplacée d'un autre lieu ? | Effect of the policy |

### Information

| Point | Question | In French | Used for |
|---|---|---|---|
| Received and read | Who really received the message, and read it? | Qui a réellement reçu le message, et l'a lu ? | Who the policy reaches; Effect of the policy; What documents and people say |
| Understood | Is it understood by those who read little, or in another language? | Est-il compris par celles et ceux qui lisent peu, ou dans une autre langue ? | What documents and people say; Who the policy reaches |
| Fading | How long does the message act, and does a second one still act? | Combien de temps le message agit-il, et un second agit-il encore ? | Effect of the policy; Costs and results |
| Another channel | Would another channel, or another moment, reach the same people for less? | Un autre canal, ou un autre moment, toucherait-il les mêmes personnes à moindre coût ? | Costs and results; What another rule would change |

### Service

| Point | Question | In French | Used for |
|---|---|---|---|
| Access | Do distance, opening hours or online forms keep some people away? | La distance, les horaires ou les démarches en ligne éloignent-ils certaines personnes ? | Who the policy reaches; Effect of the policy; What documents and people say; What another rule would change |
| Waiting | How long do people wait, and does it differ from one place to another? | Combien de temps attend-on, et cela diffère-t-il d'un lieu à l'autre ? | What documents and people say; Costs and results |
| Quality | Is the quality of the service the same everywhere, for those who use it? | La qualité du service est-elle la même partout, pour celles et ceux qui l'utilisent ? | What documents and people say; Effect of the policy; Costs and results |
| Staff and means | Do staff and means follow when more people come? | Le personnel et les moyens suivent-ils quand davantage de personnes viennent ? | What another rule would change; Costs and results; What documents and people say |

## What a study pack may change

```yaml
readings:
  templates:
    effect:                                   # reached, effect, rule, value, voices
      title: {en: Results of the scheme, fr: Résultats du dispositif}
      observed: one claim by outcome, the main one first       # what is asked of the model
      leave_out: [next]                       # brief, observed or next
  points:                                     # shown before those of the kind of policy
    - id: forms
      for: [reached, voices]
      title: {en: Forms, fr: Formulaires}
      text: {en: "Is the form understood?", fr: "Le formulaire est-il compris ?"}
```

A pack cannot remove "How sure we are" nor "What cannot be concluded", nor have a model write them.
