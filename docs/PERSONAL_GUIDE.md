# PoliSight on your own computer

[Français](PERSONAL_GUIDE.fr.md)

For one evaluator, on a laptop or a desktop, without a server. Your files stay on the computer, and PoliSight
opens no connection to the internet. For an organisation with several users, see `docs/ADMIN_GUIDE.md`.

## What you need

- Windows 10 (1809 or later) or Windows 11, 64 bits. 8 GB of memory, 16 GB if you add a local language model.
- About 2 GB of free disk, plus your files.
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
2. Add a demonstration to try it. The policy and every figure are invented.
3. *New study* creates your own study, from your files.

`docs/USER_GUIDE.md` follows a study step by step. You hold the roles of analyst and reviewer.

## You analyse and review: what the reports say

Everywhere else, the person who reviews is not the one who analysed. Alone, you do both, so each report and the
page of the study say it: "Analysis and review by the same person". It is a statement of fact for your readers,
not a fault.

To have a colleague review your results on this computer, open *This computer*, then *Users*, and create an
account with the role of reviewer. The mention goes for the results that they accept, and stays for the others.

## Protect your files

PoliSight replaces the names in your files by codes. The key to these codes is on the same disk as your
studies: on a laptop, only the encryption of the disk protects them if the computer is lost or stolen.

- **Windows 11 Home**: Settings, Privacy & security, Device encryption.
- **Windows Pro or Enterprise**: search for "Manage BitLocker" in the Start menu.
- On a computer of your organisation, ask the IT department: it is often on already.

PoliSight cannot check it for you. Keep a copy of your studies too, on an encrypted disk: stop PoliSight, then
copy the whole folder that *This computer* shows.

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
