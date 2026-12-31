# Administrator guide

[Français](ADMIN_GUIDE.fr.md)

This guide installs PoliSight on one server inside the organisation's network,
with or without internet access, and says how to operate it. It assumes Linux
and Docker Engine with the Compose plugin. A section at the end covers an
installation without Docker.

PoliSight never needs the internet at run time. Nothing in it calls a hosted
service, a telemetry endpoint or a content delivery network, and it downloads
nothing. No model weights are shipped.

## 1. What runs

| Part | Where | Holds |
|---|---|---|
| `app` container | port 8000, published on `127.0.0.1` only | the web application, the job worker, the engine |
| `db` container | internal network, no published port | accounts, studies, jobs, audit log (PostgreSQL 17) |
| volume `home` | `/var/lib/polisight` in `app` | runs, exports, and the vault of each run |
| volume `db` | PostgreSQL data | |
| data directory | mounted read-only at `/data` in `app` | the source files of the studies |

The `app` container runs as an unprivileged user, with a read-only file system
and no Linux capability. The database is reachable by the application only.

## 2. Install on a connected machine

```bash
git clone https://github.com/yacineoualid/PoliSight.git && cd PoliSight
```

Write the database password to a file that only you can read. The directory is
ignored by git.

```bash
mkdir -p secrets && (umask 077 && python3 -c "import secrets; print(secrets.token_urlsafe(32))" > secrets/db_password.txt)
```

Name the directory that holds the source files, then start. The first start
builds the image.

```bash
export POLISIGHT_DATA_DIR=/srv/polisight-data
```

```bash
docker compose up -d --build
```

Create the first administrator. The password is prompted (12 characters or
more) and never passes as an argument.

```bash
docker compose exec app polisight admin create-user --home /var/lib/polisight --username admin --role administrator
```

Check the installation. The command prints one line per check and `PASS`.

```bash
python3 tools/smoke_test.py --base-url http://127.0.0.1:8000 --no-login
```

To see the product with synthetic data before any real study, load the
demonstration instead of creating the administrator by hand. It creates four
accounts (`admin`, `analyst`, `reviewer`, `decider`), prints their shared
password once, generates synthetic data and runs a first study. Use it on a
trial instance only.

```bash
docker compose exec app polisight demo --prepare-only --home /var/lib/polisight --packs /opt/polisight/packs
```

## 3. Install on a server without internet access

On a connected machine of the same architecture, build the bundle:

```bash
cd web && npm ci && npm run build && cd ..
```

```bash
python tools/build_offline_bundle.py --out dist-offline --version 0.3.0
```

Carry `dist-offline/` to the server on approved media. On the server:

```bash
cd dist-offline && sha256sum -c --quiet SHA256SUMS && echo "bundle intact"
```

```bash
docker load -i images.tar
```

Then follow section 2 from the password step, in the bundle directory, with
the version of the image and without `--build`:

```bash
POLISIGHT_VERSION=0.3.0 docker compose up -d
```

The bundle contains the two container images, the locked Python wheels,
PoliSight's own wheel with the built interface, the Compose file, the study
packs and the documentation. It contains no data, no secret and no model.

## 4. Serve the organisation's network

The application is published on `127.0.0.1`. Put the organisation's reverse
proxy in front of it, with a certificate from the internal authority, and
start the application with secure cookies by adding this to the `app` service
in a `compose.override.yaml`:

```yaml
services:
  app:
    command: ["serve", "--home", "/var/lib/polisight", "--packs", "/opt/polisight/packs",
              "--data-root", "/data", "--host", "0.0.0.0", "--port", "8000", "--secure-cookies"]
```

Do not publish port 8000 on a routable address without TLS: sessions would
travel in clear.

## 5. Outbound connections

PoliSight opens no outbound connection, except to the local model server if
one is configured (section 8). This is tested on every change: the whole
pipeline runs with outbound connections blocked.

The architecture does not depend on that promise alone. The `db` container has
no route out. The `app` container sits on a bridge network because it
publishes a port, so Docker would let it reach other hosts: on a server that
is not already isolated, deny outbound traffic from the Docker bridge at the
host firewall, allowing only the address of the model server if there is one.
With nftables, for example, drop forwarded packets whose input interface is
the `polisight_frontend` bridge and whose destination is not that address.

## 6. Data and studies

Source files reach the server in two ways:

- **From the data directory.** An analyst names a study pack and a sub-directory of
  `/data`; a path outside it is refused.
- **Through the browser.** An analyst sends files when creating a study step by step.
  They are written as they were sent under `home` (`uploads/draft-N`), readable by the
  service account only, and never served back. Their type and size (200 MB at most) are
  checked, and the audit log keeps their hash.

Uploaded files are raw data with identifiers. Under Administration, *Uploaded files*
lists their names, sizes and dates, never their content, and lets you delete them once the
runs that are needed are made. A study whose files were deleted keeps its runs but cannot
start another. To refuse uploads, add `--no-upload` to the `serve` command (section 4 shows
where). A reverse proxy has its own limit on the size of a request; with nginx, set
`client_max_body_size 200m`.

Studies created in the browser are study packs like the others, under `home`
(`packs/<name>/pack.yaml`). They hold declarations and names of columns, no data.

Each run writes to its own directory under `home` (`runs/study-N/run-M`) and
has its own vault (`vaults/study-N/run-M`). The vault holds the encrypted
correspondence between pseudonyms and source identifiers, with its key. For a
stricter separation, mount `vaults/` from a different volume, readable by the
service account only, and back it up apart from the runs.

The minimum cell size is five and applies to every table, chart, export and
model input. It is a property of the study pack (`privacy.min_cell`); raising
it is allowed, lowering it under five is refused.

## 7. Accounts, roles and the audit log

| Role | Can |
|---|---|
| administrator | manage accounts, read the audit log, configure the model server, list and delete uploaded files; sees no study content |
| analyst | create studies (uploads included), plans and runs, work on documents and contributions, decide on unmatched names, read aggregate results and the preparation journal, compare runs, request drafts, download reports |
| reviewer | name, accept, amend or reject each finding, sign off a run, accept or reject drafted texts, download reports |
| decision-maker | read validated findings, accepted texts and the reports of runs that a reviewer signed off |

Five failed sign-ins lock a name for five minutes. Changing an account closes
its sessions.

Every sign-in, refusal, view, run, decision, export (with the hash of the
file) and vault access is written to the audit log (Administration, Audit
log). The database refuses to update or delete its rows. A database
administrator could still remove that protection: if your rules require it,
ship the log to a write-once store with a scheduled export:

```bash
docker compose exec db psql -U polisight -c "\copy (select * from audit_log order by id) to stdout csv header" > audit-$(date +%F).csv
```

The log holds identifiers and counts. It holds no finding text, no comment and
no name of a unit.

## 8. Optional local model server

Reports need no language model. If the organisation runs one (Ollama,
llama.cpp server, vLLM) on a machine of its network, the administrator enters
its address and the local model tag under Administration, Language model.
PoliSight refuses an address that is not private or local, and a tag that
routes to a hosted service. `docs/LLM.md` describes the set-up, including the
installation of model weights without internet access. The model receives
validated aggregate findings, passages of policy documents, contributions without contact
details, and summaries of columns (headers, types, counts, values shared by five rows or
more, never of a column that identifies somebody). Its texts stay drafts until a reviewer
accepts them. A second tag, for an embedding model, improves the search in documents; it is
optional.

The model server is not part of the Compose stack: it needs a GPU and its own
operating rules, and its weights are the organisation's to obtain.

## 9. Backup and restore

Back up three things, together: the database, the `home` volume, the secret.

```bash
docker compose exec db pg_dump -U polisight -Fc polisight > polisight-db-$(date +%F).dump
```

```bash
docker run --rm -v polisight_home:/home:ro -v "$PWD":/backup alpine tar czf /backup/polisight-home-$(date +%F).tgz -C /home .
```

The second archive contains the vaults: store it encrypted, with the same
protection as the source data. To restore, start an empty stack, restore the
dump with `pg_restore`, and unpack the archive into the `home` volume.

## 10. Upgrade

Load or build the new image, then `docker compose up -d`. The database records
its schema version. A newer PoliSight applies its schema steps at start; an
older PoliSight refuses to open a database written by a newer one and says so
in its log, without changing anything. Back up before every upgrade.

Runs are immutable. An upgrade never rewrites a finished run; its manifest
names the versions that produced it.

## 11. Without Docker

On one machine, with Python 3.11 to 3.13:

```bash
python3 -m venv /opt/polisight-venv && /opt/polisight-venv/bin/pip install --no-index --find-links wheelhouse --require-hashes -r requirements-runtime.lock
```

```bash
/opt/polisight-venv/bin/pip install --no-index --no-deps polisight-*.whl
```

```bash
/opt/polisight-venv/bin/polisight serve --home /var/lib/polisight --packs packs --data-root /srv/polisight-data
```

Without `POLISIGHT_DATABASE_URL` the database is a SQLite file in the home
directory, which is enough for one machine and a few users. PDF reports need
the Pango library from the system packages; HTML and Word reports do not.

## 12. Settings

| Variable or option | Meaning |
|---|---|
| `POLISIGHT_DATA_DIR` | host directory mounted read-only at `/data` |
| `POLISIGHT_BIND`, `POLISIGHT_PORT` | published address and port (default `127.0.0.1`, `8000`) |
| `POLISIGHT_VERSION` | tag of the application image (default `local`) |
| `POLISIGHT_DATABASE_URL` | SQLAlchemy address; `{password}` is replaced by the content of the file named by `POLISIGHT_DATABASE_PASSWORD_FILE` |
| `POLISIGHT_PASSWORD` | password for `admin create-user` and `demo` when no terminal is attached; prefer the prompt |
| `--secure-cookies` | mark the session cookie `Secure`; required behind TLS |
| `--data-root` | directories in which a study may name its data |
| `--no-upload` | refuse files sent from the browser |

## 13. PoliSight on a person's own computer

An evaluator may use PoliSight alone on their Windows computer: see `docs/PERSONAL_GUIDE.md`. For the IT
department:

- **What the installer does.** It puts a private Python, the libraries and the application in
  `%LOCALAPPDATA%\Programs\PoliSight`, for the user only, without administrator rights. The studies are in
  `%LOCALAPPDATA%\PoliSight`; an upgrade or a removal never touches them. It adds no service, no scheduled task
  and no rule to the firewall.
- **Network.** The program listens on `127.0.0.1` only, answers to that name only, and opens no connection.
- **Language model.** It is optional, and installed by another program, `polisight setup`, after the person says
  yes. It downloads 3.4 or 5.2 GB, over HTTPS, from `github.com`, `release-assets.githubusercontent.com`,
  `registry.ollama.ai` and addresses that end in `.r2.cloudflarestorage.com`, where that library sends for its
  files. It uses the proxy and the certificates of Windows. It sends the names of the files and nothing else, and
  checks each one against a recorded fingerprint. The engine and the model go in
  `%LOCALAPPDATA%\PoliSight-model`, which needs no backup and is deleted with PoliSight. The engine listens on
  `127.0.0.1` only, with its online models off: PoliSight reads it in its log, and does not use it otherwise.
  If these addresses are closed, prepare a folder on another computer that has PoliSight, and give it to the
  person:

```powershell
& "$env:LOCALAPPDATA\Programs\PoliSight\python\python.exe" -m polisight.cli setup --prepare D:\polisight-model
```

- **Origin.** The installer is built from the public repository, by the job `windows`. The private Python and
  each library are checked against a recorded fingerprint. It is not signed: compare its SHA-256 fingerprint
  with the one published with it. You can sign it for your own use.
- **Without a question**, for a deployment in the session of the user:

```powershell
.\PoliSight-<version>-windows-x64.exe /VERYSILENT /CURRENTUSER
```

- **Encryption of the disk.** The vault of a study protects names against somebody who receives the results, not
  against somebody who holds the disk: the key is on the same disk. BitLocker has to be on. To check it, in a
  terminal opened as an administrator:

```powershell
manage-bde -status C:
```

  "Protection On" is the expected answer. To turn it on: Control Panel, BitLocker Drive Encryption, Turn on
  BitLocker, and keep the recovery key away from the computer.
- **Copies.** Include `%LOCALAPPDATA%\PoliSight` in the backup of the computer, to an encrypted place. This folder
  holds personal data as soon as a study does.
- **One person who analyses and reviews.** Each report says so. For an evaluation that commits the organisation,
  prefer the server, an account for a second person on the same computer, or a review from another computer
  (`docs/PERSONAL_GUIDE.md`).
- **Review files.** On a personal computer, PoliSight can write a file of released results for a colleague. It holds no
  data, no name of a column and no cell under the minimum, and PoliSight never sends it. The person does: say which
  means your organisation allows. The key that signs answers is in the folder `identity` of the home of PoliSight. A
  copy of that folder on another computer signs in the same name.
