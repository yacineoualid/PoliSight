# PoliSight on your own computer

[Français](PERSONAL_GUIDE.fr.md)

For one evaluator, on a laptop or a desktop, without a server. Your files stay on the computer, and PoliSight
opens no connection to the internet. Only the assistant of the language model, another program, downloads, and
only after you say yes. For an organisation with several users, see `docs/ADMIN_GUIDE.md`.

## What you need

- Windows 10 (1809 or later) or Windows 11, 64 bits. 8 GB of memory.
- About 2 GB of free disk, plus your files.
- For a language model, which is optional: 16 GB of memory for the better one, 8 GB for the lighter one, and 6 to
  8 GB of free disk.
- No administrator rights, no Python, nothing else to install.

On a Mac or on Linux, see the last section.

## Install on Windows

1. Get the installer, `PoliSight-<version>-windows-x64.exe`, and the fingerprint published with it.
2. Check the fingerprint. In the folder of the file, open PowerShell and compare the result with the published
   one:

```powershell
Get-FileHash .\PoliSight-*-windows-x64.exe
```

3. Open the installer. Windows may show "Windows protected your PC", because the installer is not signed by a
   publisher that it knows. If the fingerprint is right, choose "More info", then "Run anyway". If your IT
   department blocks it, send them section 13 of `docs/ADMIN_GUIDE.md`.
4. PoliSight is installed in your profile, with an entry in the Start menu.

## First start

Start PoliSight from the menu. A window with text opens, then your browser. Keep the window open while you
work: closing it stops PoliSight.

1. Choose your name and a password of 12 characters or more.
2. Add a demonstration to try it, open it and follow *Next step*. The policy and every figure are invented.
3. *New study* creates your own study, from your files.

`docs/USER_GUIDE.md` follows a study step by step. You hold the roles of analyst and reviewer.

## You analyse and review: what the reports say

Everywhere else, the person who reviews is not the one who analysed. Alone, you do both, so each report and the
page of the study say it: "Analysis and review by the same person". It is a statement of fact for your readers,
not a fault.

The mention goes for the results that somebody else accepts, and stays for the others. There are two ways.

- **On this computer**: open *This computer*, then *Users*, and create an account with the role of reviewer.
- **From their own computer**: see the next section.

## A colleague reviews from their own computer

You both have PoliSight. A file goes to your colleague, and an answer comes back. **PoliSight sends nothing**: you
send these files, by the means that your organisation allows.

1. **You ask.** In your study, open *Review by a colleague*. The page lists what the file holds and what stays with
   you. Choose *Write the file*, then *Save*, and send it. If some results quote an internal document, a box leaves
   them out.
2. **They open it.** On the page of studies, *Open a review request*. The study opens with your results, your plan
   and your texts, and without your data. Nothing can be run on it.
3. **They decide**, with the same pages and the same checklist as for their own studies, sign off the review, then
   choose *Save my answer* and send you the file.
4. **You record.** Open their answer in *Review by a colleague*. The page shows who decided what, and a code. **Call
   your colleague and compare the code with the one on their screen**, then choose *Record these decisions*. The
   reports are written on your computer.

If you correct something afterwards, write a new file. The decisions on the results that have not changed are kept.

**What the file holds**: the results and the tables with small cells withheld, the locked plan, what you declared on
the policy, the texts by question, and the decisions already made with their comments. **What it does not hold**: the
data, the lists of names, the names of your files and of their columns, your documents, your notes, and what people
wrote. The names that the plan and the results give to the variables do travel: a reviewer needs them.

**What the code proves**: the answer comes from that computer, and nobody changed it on the way. It proves neither who
the person is, nor that they are independent of your analysis. The report says "Reviewed by", the name, and "from
another computer", and nothing more. An answer made on your own computer keeps the mention of the same person,
whatever name it carries.

PoliSight refuses an answer to another file, an answer that was changed, and an answer about a result that has changed
since. It says which, and records nothing.

## Protect your files

PoliSight replaces the names in your files by codes. The key to these codes is on the same disk as your
studies: on a laptop, only the encryption of the disk protects them if the computer is lost or stolen.

- **Windows 11 Home**: Settings, Privacy & security, Device encryption.
- **Windows Pro or Enterprise**: search for "Manage BitLocker" in the Start menu.
- On a computer of your organisation, ask the IT department: it is often on already.

PoliSight cannot check it for you. Keep a copy of your studies too, on an encrypted disk: stop PoliSight, then
copy the whole folder that *This computer* shows.

## Add a language model, if you wish

PoliSight writes every text without a model. A local model, Gemma 4, words the texts of the evaluation questions,
answers questions from your documents, and codes open answers. It works on your computer, and what you give it
never leaves it. Each of its texts is a draft until you accept it.

1. From the Start menu, open "PoliSight - language model", or in PoliSight: *This computer*, then *Install a
   language model*. A page opens.
2. It says what your computer is and which model suits it. With less than 8 GB of memory, it advises none.

| Model | Computer | To download | By text, on four cores |
|---|---|---|---|
| Gemma 4 E4B | 16 GB of memory or more | 5.2 GB | about one minute |
| Gemma 4 E2B | 8 GB of memory or more | 3.4 GB | about half a minute |

3. Read what will be downloaded, from where and under which licence, then choose *Download now*. You can stop and
   go on later. Each file is checked.
4. Choose *Test the model*. The test takes five to fifteen minutes, on invented texts. For each use, it says
   *good enough*, *wording only: read closely* or *not good enough on this computer*. PoliSight does not offer a
   use that is not good enough. If the result is poor, try the other model.
5. Choose *Close the assistant*. PoliSight now starts the model when it starts, and stops it when it stops.

A sentence can pass every check and still be badly put, or say less than the result. Read each one before you
accept it.

**Without internet access.** On another computer that has PoliSight and internet access, open the assistant and
use *Prepare a USB key for a computer without internet access*. Copy the folder to a key. On your computer, choose
*I have it on a USB key*: no connection is opened.

**To remove it**: *Delete the model*, in the assistant. Your studies are not touched. If you remove PoliSight, the
model goes with it.

## Everyday questions

- **Stop**: *This computer*, then *Stop PoliSight*, or close the window with text.
- **A PDF report**: open the HTML report in your browser, print it, and choose "Save as PDF".
- **Forgotten password**: the window with text shows the command that sets another one.
- **A new version**: stop PoliSight and open the new installer. Your studies are kept.
- **Remove PoliSight**: Settings, Apps. Your studies stay in their folder; delete it yourself if you no longer
  need them.
- **A calculation was interrupted**: it is marked as failed at the next start. Start it again.

## Mac and Linux

There is no installer. With Python 3.11 to 3.13 and `pipx`, install the package that is published with the
installer:

```bash
pipx install "./polisight-<version>-py3-none-any.whl[web,library]"
```

```bash
polisight personal
```

On a Mac, FileVault encrypts the disk (System Settings, Privacy & Security).

For a language model, install Ollama first, from ollama.com, then start the assistant. It starts your Ollama's
program a second time, for PoliSight alone, with its own model, and leaves your settings and models as they are:

```bash
polisight setup
```
