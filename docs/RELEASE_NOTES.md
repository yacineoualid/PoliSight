# PoliSight 0.2.0

[Français](RELEASE_NOTES.fr.md)

PoliSight evaluates a public policy with the data you hold, on your own computer or on your organisation's server. Your
data stay there. This version also helps before there are any data.

## New in this version

- **Plan an evaluation before the data**: compare up to four ways of doing it, see which designs are possible, how many
  units are needed and which data to ask for. The protocol is a Word, HTML or PDF document, sealed with its hash and its
  time. When the data arrive, the report says what changed since.
- **Say how the policy works, step by step**: accepted results are placed on each link of the theory of change, for it,
  against it or without settling it. The links that nobody has examined come first. It is a state, never a score, and
  never the claim of an effect.
- **Files of Stata, SPSS and Parquet**, with their labels and the values that they declare as missing.
- **Tables and charts to take away**: Excel, CSV, PNG and SVG. A picture says where it comes from, and whether its result
  was reviewed.
- **A colleague reviews from their own computer**: a file of released results goes, a signed answer comes back, and the
  mention of the same person goes from the report. PoliSight sends nothing: you do.
- **The demonstration on places** now takes seconds. It took minutes.
- **The smallest detectable effect is corrected** for difference in differences and staggered entry. It was too
  optimistic when an outcome changes slowly from one period to the next, and too cautious when it does not. No estimate
  and no verdict changes.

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
| One person, on Windows 10 or 11 | `PoliSight-0.2.0-windows-x64.exe` (78 MB; 365 MB once installed) | [On your own computer](https://github.com/yacineoualid/PoliSight/blob/v0.2.0/docs/PERSONAL_GUIDE.md) |
| One person, on a Mac or on Linux | `polisight-0.2.0-py3-none-any.whl`, with Python 3.11 to 3.13 | [The same guide, last section](https://github.com/yacineoualid/PoliSight/blob/v0.2.0/docs/PERSONAL_GUIDE.md) |
| An organisation, on its server | the source code of this version, with Docker Compose | [Administrator guide](https://github.com/yacineoualid/PoliSight/blob/v0.2.0/docs/ADMIN_GUIDE.md) |

The installer is not signed: Windows may say that it does not know the publisher. Compare its fingerprint with the
one in `PoliSight-0.2.0-windows-x64.exe.sha256` before you open it. The guide says how.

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
- **Nothing updates by itself.** A new version is a new installer. Your studies are kept: this was tried from version
  0.1.0. Copy your folder before, because 0.1.0 no longer opens it afterwards.

## Not verified yet

- The installer has been used by automatic tests only, on Windows, from the first start to a report. The page that
  installs the model has been tried in a browser with a stand-in for the model, and the real Gemma installed on
  Windows by command. Nobody has used either on their own computer yet.
- The method of the thesis gives the same results as its original script on invented data. The comparison on the real
  data is still to be made by the author.
- No evaluator has used what is new in this version. No file of Stata, SPSS or Parquet from a statistical office was
  read: only files written for the tests. A review was exchanged between two installations, not between two people.
- The words of "How it works" and the headings of the protocol await the author's reading.
- The installation on a server has been tested in continuous integration, not in an organisation.
- No large language model has been tried.

## Licence, citation, problems

The code is under the MIT licence, the documentation under CC BY 4.0. To cite PoliSight, use
[CITATION.cff](https://github.com/yacineoualid/PoliSight/blob/v0.2.0/CITATION.cff). Report a problem in the
[issues](https://github.com/yacineoualid/PoliSight/issues), never with real data; a security problem goes through the
[private channel](https://github.com/yacineoualid/PoliSight/blob/v0.2.0/SECURITY.md). Every change is in the
[changelog](https://github.com/yacineoualid/PoliSight/blob/v0.2.0/CHANGELOG.md).
