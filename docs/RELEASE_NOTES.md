# PoliSight 0.3.0

[Français](RELEASE_NOTES.fr.md)

PoliSight evaluates a public policy with the data you hold, on your own computer or on your organisation's server. Your
data stay there. It also helps before there are any data.

## New in this version

- **Find your way in a study.** Every page is in a menu on the left, in the order of the work. *Next step* says what to
  do now, on every page: lock the plan, review, sign off, read the reports.
- **See where a study stands.** The overview shows what is done, what the study asks, and how far each answer is.
- **Read names, not codes.** Tables, columns, checks and reports have names in English and in French.
- **Read French as French is written.** Figures take a comma, and what was still in English is translated, in the
  demonstrations too. The pages of a study already made are read this way; a report already written does not change.

## What you can do with it

- **Create a study in the browser**: describe the policy, send the files, say what each column is, write the
  questions. There is no file to write.
- **Know what your data allow**: a verdict for each evaluation design, with the reason and the data that are missing.
- **Measure an effect**: seven designs, from the randomised experiment to the interrupted time series, under a plan
  that is locked before the results are seen.
- **Test another rule**, and set costs against results.
- **Describe who the policy reaches**: groups, atypical cases, change from one cohort to the next.
- **Question laws and reports, and code open answers**, with a language model that runs on your side.
- **Read each question in plain words**, in English and French: the answer, how sure we are, what cannot be concluded.
- **Report** in HTML, Word and PDF, and follow recommendations with an owner and a date.

No result reaches a decision-maker before a reviewer has accepted it. Six studies on invented data come with
PoliSight, to try it.

## Install it

| For | File | Guide |
|---|---|---|
| One person, on Windows 10 or 11 | `PoliSight-0.3.0-windows-x64.exe` (79 MB; 365 MB once installed) | [On your own computer](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/docs/PERSONAL_GUIDE.md) |
| One person, on a Mac or on Linux | `polisight-0.3.0-py3-none-any.whl`, with Python 3.11 to 3.13 | [The same guide, last section](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/docs/PERSONAL_GUIDE.md) |
| An organisation, on its server | the source code of this version, with Docker Compose | [Administrator guide](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/docs/ADMIN_GUIDE.md) |

The installer is not signed: Windows may say that it does not know the publisher. Compare its fingerprint with the
one in `PoliSight-0.3.0-windows-x64.exe.sha256` before you open it. The guide says how.

## A language model, if you wish

PoliSight writes every text without a model. On your own computer, a page can install Gemma 4, after your yes, and
test it there. PoliSight then offers it only for what it does well enough.

| | Gemma 4 E2B | Gemma 4 E4B |
|---|---|---|
| Memory of the computer | 8 GB or more | 16 GB or more |
| To download | 3.4 GB | 5.2 GB |
| Texts of the questions | good enough | good enough |
| Answers from documents | read closely | good enough |
| Coding of open answers | good enough | good enough |

These verdicts were obtained on four cores without a graphics card, on a few invented texts.

## What to know before you use it

- **Read what the model writes.** Its figures and its quotes are checked, and some false sentences still pass: a
  percentage turned round, a right figure under a wrong name.
- **The model does not draft a whole study** on a personal computer: the two models above repeat figures and rarely
  conclude. An organisation can use a larger one on its server.
- **Alone, you analyse and review.** Every report says so. A colleague can review on the same computer, or from their
  own.
- **A column of yes and no with empty cells in a Parquet file** cannot be read by this version: it is named, and never
  given with wrong values. Save the file as CSV.
- **A synthetic control compares each place with all the others.** It takes a second for 40 places, and about seven
  minutes for 1,000.
- **Your disk protects your files.** On a laptop, turn on its encryption (BitLocker or FileVault).
- **Graphics cards are not used** by the model that PoliSight installs. On a Mac or on Linux, install Ollama first.
- **PDF on Windows** is made by your browser, from the HTML report.
- **A study cannot be moved** from a computer to a server by PoliSight: it is created again from its files.
- **Nothing updates by itself.** A new version is a new installer. Your studies are kept: this was tried from versions
  0.1.0 and 0.2.0. If you come from 0.1.0, copy your folder before, because 0.1.0 no longer opens it afterwards.

## Not verified yet

- This version has been installed by automatic tests only, on Windows, from the first start to a report. The author
  installed the one before, 0.2.0, with Gemma 4 E4B on their own PC, and both worked. No time was noted.
- The method of the thesis gives the same results as its original script on invented data. The comparison on the real
  data is still to be made by the author.
- No evaluator has told us yet what they think of PoliSight: neither of what version 0.2.0 brought (planning before the
  data, evidence on the theory of change, a review from another computer, the files of other tools), nor of the menu
  and the next step of this one. No file of Stata, SPSS or Parquet from a statistical office was
  read: only files written for the tests. A review was exchanged between two installations, not between two people.
- The words of "How it works", the headings of the protocol and the French of the checks and of the journal await the
  author's reading. The messages of errors are in English.
- The installation on a server has been tested in continuous integration, not in an organisation.
- No large language model has been tried.

## Licence, citation, problems

The code is under the MIT licence, the documentation under CC BY 4.0. To cite PoliSight, use
[CITATION.cff](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/CITATION.cff). Report a problem in the
[issues](https://github.com/yacineoualid/PoliSight/issues), never with real data; a security problem goes through the
[private channel](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/SECURITY.md). Every change is in the
[changelog](https://github.com/yacineoualid/PoliSight/blob/v0.3.0/CHANGELOG.md).
