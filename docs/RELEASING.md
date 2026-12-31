# Publishing a version

For the author. Tags and releases are theirs: nothing in this repository creates one. The example is `0.3.0`.

## 1. Before

Three checks were set before a first release (`docs/PROGRESS.md`, "Waiting for the author"): the installer and the
assistant on a real computer, the replication on the real data, the reading of `docs/TEXTS_BY_QUESTION.md`. For each
one that is done, take its line out of "Not verified yet" in both release notes, or write what was found. What is
not done stays there: a reader has to know it.

Then an update, as those who have the published version will live it. With two environments, the old version from its
release and the new one from the package of the branch:

```bash
python tools/smoke_upgrade.py --old old/bin/python --new new/bin/python
```

Once from the published version, and once from each earlier one that people may still have. The script says whether
the old version still opens the folder afterwards: the release notes repeat it.

## 2. A pull request for the version

| File | What changes |
|---|---|
| `pyproject.toml`, `src/polisight/__init__.py` | the number, without `.dev0`. The installer takes it from the first, the application from the second |
| `docs/RELEASE_NOTES.md`, `docs/RELEASE_NOTES.fr.md` | the line that says "Draft" goes |
| `CHANGELOG.md` | `## Unreleased` becomes `## 0.3.0 (<date>)`, under a new empty `## Unreleased` |
| `README.md`, `README.fr.md` | the paragraph "Status", the word "draft" in the list of documents, and the first step of "Install on your own computer", which sends to the page of releases |
| `CITATION.cff` | `version`, `date-released`, and the DOI if there is one |
| `SECURITY.md` | the versions that are supported |

`pytest -m packaging` refuses a number without `.dev0` as long as one of these files still says that nothing is
published.

## 3. The files

After the merge, wait until every check of `main` is green. On the page Actions, start `real-gemma` by hand: it takes
about a quarter of an hour, and installs and tests the real model on Windows.

Take the files from the runs of that commit of `main`, not from an earlier one: their name holds the number.

| Workflow | File to download | Holds |
|---|---|---|
| `windows` | `PoliSight-windows` | `PoliSight-0.3.0-windows-x64.exe` and its `.sha256` |
| `ci`, job "Package for one computer" | `PoliSight-package` | `polisight-0.3.0-py3-none-any.whl` |

In the folder of the installer, in PowerShell, compare the two fingerprints:

```powershell
Get-FileHash .\PoliSight-0.3.0-windows-x64.exe; Get-Content .\PoliSight-0.3.0-windows-x64.exe.sha256
```

Install this very file once, and open a demonstration.

## 4. The release

On GitHub: Releases, "Draft a new release".

1. Tag `v0.3.0`, to be created on `main`, at the commit of step 3.
2. Title: `PoliSight 0.3.0`.
3. Text: `docs/RELEASE_NOTES.md`, then `docs/RELEASE_NOTES.fr.md` under it, each without its first line and without
   the link to the other language, which opens nothing from a release.
4. Files: the installer, its `.sha256`, and the package.
5. Tick "Set as a pre-release" if "Not verified yet" still holds a check of step 1.

The links of the notes point to the tag: they open once it exists. Try three of them, and the installer from the page
of the release.

## 5. After

The next number, with `.dev0`, in the two files of step 2. In both release notes: the next number everywhere, the line that says "Draft", and a part "New in this version". In both READMEs, the list of documents says "in draft" again.
