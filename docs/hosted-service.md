# Use artifacts.botto.is

Use the existing Margen service without operating a server. This guide covers the hosted path only. [Self-hosting](self-hosting.md) has its own guide; [local-only installation](installation.md#local-only-skill) remains available without an account.

## What you need

- A browser and an account you can sign in with at [artifacts.botto.is](https://artifacts.botto.is).
- For agent creation/publication: macOS/Linux with Bash/curl, or Windows with PowerShell 5.1+, and Python 3.10+. The installer checks Python and explains how to install it if missing.
- Claude Code, Codex or Hermes, if you want that agent to use the skill.

You do **not** configure Docker, a NAS, DNS, `.env`, Google OAuth credentials or an email provider. Those are service-operator responsibilities. Installing the open-source skill does not give anyone your account or access to your private documents.

## 1. Sign in

Open [the portal](https://artifacts.botto.is) and sign in through an available method shown on its login screen. Your personal library is associated with the authenticated account. An empty library on a new account is expected; installing the skill does not import local files or another account's documents.

Readers need only the shared artifact link. Public/unlisted reading and authenticated review follow the artifact's access rules; receiving a link is not permission to edit it. A private artifact needs an appropriate grant. The browser upload flow is also available without installing an agent skill.

## 2. Install the skill

**Windows:** follow the [native PowerShell installation](platform-support.md#windows). The commands below are for macOS/Linux; do not paste them into PowerShell or CMD.

```bash
curl -fsSL https://artifacts.botto.is/install.sh -o /tmp/bottifact-install.sh
# Inspect the script, then run it.
bash /tmp/bottifact-install.sh
```

The installer downloads a checksum-verified package, keeps a shared library in `~/.local/share/bottifact/library`, and integrates Claude Code, Codex and Hermes (links on Unix; managed copies on Windows). Existing independent skill directories are preserved; read the output if there is a conflict. The CLI launcher is `~/.local/bin/margen`.

If your shell cannot find it, add the directory for the current shell:

```bash
export PATH="$HOME/.local/bin:$PATH"
```

Add the equivalent line to your own shell profile if you want it to persist. Reload the agent's skill discovery or start a new session and ask it to use **Margen**. This terminal installer configures local agents; it does not install anything into the ChatGPT website.

## 3. Connect your account

In the signed-in portal, open **Conectar un agente** and create a personal token with a recognizable label, for example the agent and device. Then run:

```bash
margen connect --server https://artifacts.botto.is --email you@company.com
margen status
```

Paste the token only into the masked CLI prompt. Do not place it in a prompt, command argument, repository or screenshot. `status` reports your account, server and publication preference without displaying the token. Connection settings remain under `~/.config/bottifact/`, outside the shared skill.

An agent token is a credential for your account. Create and manage connections deliberately. The current token implementation is not a project-scoped, expiring OAuth delegation system.

## 4. Create and publish

Ask your agent to use Margen, describe the audience and decision, and ask for a validated HTML artifact. Publishing is separate from generating a local file. Explicitly ask it to publish, or opt into the persistent preference:

```bash
margen preferences --publish-on-create yes
```

You can disable that preference with `no`. It does not grant public visibility. A direct publication looks like:

```bash
margen publish --file /path/to/brief.html --title 'Decision brief' \
  --visibility private --agent codex --session SESSION_ID --device DEVICE_LABEL
```

Use real source metadata. Omit unknown session IDs; the CLI may infer a real session from supported environment variables when unambiguous. Keep the document ID stable across revisions. A later publication of that document normally creates a draft version so the shared link can keep showing the previously published version until review is complete.

Open the returned link and manage sharing in the portal. `private`, `unlisted` and `public` express different audiences. A hidden listing is not the same as access control. Administrators operate the instance and can access its artifacts; private visibility is not end-to-end encryption against the service operator.

For a whole team, use [domain sharing](domain-sharing.md) instead of entering every email. [The team trial](team-trial.md) provides a first exercise and a reusable prompt for Claude Code, Codex or Hermes.

## 5. Collect review and return to work

```bash
margen comments --artifact-id ARTIFACT_ID --open --kind all
margen feedback --artifact-id ARTIFACT_ID --output /tmp/bottifact-feedback
```

The export preserves available artifact/version/anchor and source-session context. Open the intended agent session and ask it to read the bundle. Missing or ambiguous origins require `--agent` and `--session`. It does not automatically message the agent, edit conversation histories or resolve threads. See [feedback and sessions](feedback-and-sessions.md).

## Update or choose another instance

```bash
margen update
```

Updates use the server recorded by the installer. If you later self-host, install/update from that new server and connect a token issued by that instance. Server selection for downloads and authentication are separate settings: updating code does not silently move your account or documents. Moving artifacts, reviews and identities between instances requires an explicit migration; simply changing the URL is not a data migration.

## Troubleshooting

| Symptom | Check |
| --- | --- |
| Command not found | PATH and `~/.local/bin/margen` |
| Skill not discovered | Installer output, agent skill directory and discovery reload |
| Library empty | Signed-in account, actual publication and artifact permissions |
| Email code missing | Available alternate sign-in method and service support; users do not need to create an email server |
| Publish fails with authentication error | `margen status`, chosen server and a valid personal token |
| Local HTML comments are absent from the portal | Browser-local comments are not automatically uploaded; use the review import/export workflow |
| Feedback has no source session | Supply the actual target explicitly; no session transcript was imported |
| A revision is not visible to readers | Check whether it is still a draft and release it after review |

For service access problems, use the support contact offered by the service or the repository maintainer. Do not post tokens, private titles, source-session IDs or screenshots of confidential documents in public issues.

## Account ownership and team installations

Each operating-system user installs the library in their own home directory. Claude, Codex and Hermes can share that library; people must not share `~/.config/bottifact/portal.json` or personal tokens. The public installer and portable ZIP contain no account credentials.

`connect --email you@company.com` checks the token against the server-verified account before saving anything. Choose the email yourself; an agent must not infer your identity from a saved token. Configured verified aliases can resolve to one account; a matching company domain never merges accounts. Changing accounts resets `publish_on_create` rather than inheriting another person's publishing preference.

Existing connections need a one-time explicit confirmation before writes after this update:

```bash
margen status
margen confirm-account --email you@company.com
```

If the email does not match, the command stops without changing the connection. Sign in to the portal as yourself, create a fresh personal token and run `connect` again. Never paste a token into agent chat. This check prevents accidental account reuse; it does not make bearer tokens safe to share. Revoke a token if it was disclosed.

**My artifacts** matches the stored creator ID even for administrators. **Shared with me** contains explicit personal or domain grants. Administrators use **All artifacts** for their global view; seeing an artifact there does not transfer ownership. The owner's name, and email for administrators, distinguish other people's documents in list, gallery and table layouts. Separate Google email accounts remain separate unless an explicit verified alias mapping exists.

## Choose agents and connect your identity

The installer page separates three decisions: OS/terminal, local agents, and the publishing account. Apple, Linux and Windows choices generate commands for the corresponding shell. The Windows choice offers an explicit WSL option; this installs inside the Linux environment.

Select one or more agents. The command passes `--agents codex,claude,hermes` to the Python updater (a subset is accepted), or `-Agents 'codex,hermes'` to PowerShell. Only selected integrations are created. `margen update` remembers that selection, including scheduled updates. A first CLI install without a selection preserves the historical default of all three agents. Existing integrations are not removed when deselected; select all agents you want to keep updated. Independent skill folders remain untouched. This installs the Margen skill, not the agent application.

Installing does not authenticate or transfer ownership. Sign in to the portal with your own Google account or verified email, open **Connect an agent**, and create a personal token with a recognizable device label. Run the displayed connection command locally: it checks your verified email against the token's account and asks for the secret through a hidden terminal prompt. Never put the token in an agent chat or an artifact. A connection is shared by agents running under the same local OS user; a different person must connect their own account. `margen status` verifies the connection. Choosing an agent or a company theme does not change ownership or access permissions.

## Operating artifacts.botto.is (maintainers)

The service runs on the Synology NAS `namakarius` (x86_64, Docker 24, Compose 2.20). Data lives in `/volume1/docker/bottifact/{data,backups,releases,config.env}`, owned by `1026:100`.

### Images

`.github/workflows/image.yml` builds `portal/Dockerfile` on every PR that touches the image (build and smoke test only) and, on push to `main` or by hand (`workflow_dispatch`), publishes `ghcr.io/angelbotto/margen-portal:<full commit SHA>` (plus `:main`) for `linux/amd64`. Publishing never deploys.

### Deploy (needs a GO)

```bash
scripts/deploy/nas-deploy.sh <sha> --dry-run     # prints every change, reads current state only
scripts/deploy/nas-deploy.sh <sha>               # production
```

Run it from a checkout with SSH access to `namakarius`. It copies `deploy/nas/compose.yaml` to `/volume1/docker/bottifact/deploy/` and then, on the NAS:

1. backs up with the running worker (`portal.backup create`, config included in `backups/config/`);
2. pulls the image unless that SHA is already present;
3. writes `MARGEN_IMAGE` into `deploy/.env` (the previous one stays in `.env.previous`);
4. `docker compose -p portal up -d`;
5. waits up to two minutes for the container to be `healthy` on the new image and for `127.0.0.1:8788/health`; otherwise it prints the logs, restores the previous image and exits non-zero.

Manual rollback: `cd /volume1/docker/bottifact/deploy && cp .env.previous .env && sudo docker compose -p portal -f compose.yaml --env-file .env up -d`.

The compose keeps project name `portal` and the container names `bottifact-portal`/`bottifact-worker`, so the first run replaces the containers created by the former build-on-NAS compose (`source/portal/compose.yaml`) in place; that file stays as a fallback. The published image runs as `1026:100` through `user:` instead of build arguments. Runtime settings such as `MARGEN_SENTRY_DSN` and `MARGEN_RENDER_CACHE_MB` go in `config.env` (read by both services), not in `deploy/.env`, which only selects the image.

Rehearsal without touching production: `--rehearsal` uses project `margen-rehearsal`, root `/volume1/docker/bottifact-rehearsal` (empty data, production config without `BOTTIFACT_EMAIL_KEY`), port `8799` and containers `margen-rehearsal-*`. Remove it with `sudo docker compose -p margen-rehearsal -f /volume1/docker/bottifact-rehearsal/deploy/compose.yaml --env-file /volume1/docker/bottifact-rehearsal/deploy/.env down` and delete that folder.

### GHCR access from the NAS

If the package is private, log in once on the NAS with a token that can read packages (`read:packages`). `GITHUB_ADMIN_TOKEN` in Infisical (Homelab/prod) works; a dedicated fine-grained read-only token is better:

```bash
secret GITHUB_ADMIN_TOKEN | ssh namakarius 'sudo -n /usr/local/bin/docker login ghcr.io -u angelbotto --password-stdin'
```

If the package is made public in GitHub's package settings, no login is needed.

### Backups

The worker takes a daily snapshot in `/backups/snapshot-*` (last 7). Files that did not change since the previous snapshot are hardlinks, so each new snapshot costs only what changed. The configuration (`config.env`, with credentials) is never inside a snapshot: it is stored in `/backups/config/config-*.env` (mode 600) only when it changes.

`portal/offsite.py` (launchd on the Mac mini) pulls the newest snapshot, verifies hashes and SQLite integrity, removes any legacy `config.env` and stores only `snapshot-*.tgz.age`, encrypted with [age](https://age-encryption.org) to the public keys in `--recipients`. The latest configuration is streamed straight into age as `config/config-*.env.age`. The private key must not live on the Mac mini; keep it in Infisical or the password manager.

```bash
age-keygen -o margen-backup.key          # once; store the private key outside the Mac mini, then delete this file
age-keygen -y margen-backup.key > ~/.local/share/bottifact-ops/recipients.txt
python3 offsite.py --host <user>@<nas-host> --output ~/.local/share/bottifact-backups \
  --recipients ~/.local/share/bottifact-ops/recipients.txt [--purge-plaintext]
python3 offsite.py restore snapshot-….tgz.age --identity margen-backup.key --target /tmp/restore-check
```

`--purge-plaintext` deletes the older unencrypted `snapshot-*/` folders (which may contain `config.env`). `restore` decrypts, verifies and refuses an existing destination.

## Operator: error reporting, access log and caching

The NAS deployment (`deploy/nas/compose.yaml`, and the former `portal/compose.yaml`) reads `/volume1/docker/bottifact/config.env` for both the portal and the worker. Errors go to GlitchTip project `botto/margen` at `https://errors.botto.is`; its DSN lives in Infisical as `GLITCHTIP_DSN_MARGEN` (Homelab/prod). Write it into the env file on the NAS without echoing it:

```bash
printf 'MARGEN_SENTRY_DSN=%s\n' "$(secret GLITCHTIP_DSN_MARGEN)" | ssh namakarius 'cat >> /volume1/docker/bottifact/config.env'
```

Then recreate both containers. Without `MARGEN_SENTRY_DSN` nothing is reported. Reports never include identities, cookies, request bodies or local variables; 4xx responses are not reported. `MARGEN_ENVIRONMENT` (default `production`) separates other installations.

`MARGEN_ACCESS_LOG=1` (set in the image) writes one JSON line per request to stdout: time, method, route template, status and milliseconds. No paths, IDs, addresses or identities. A request refused to a limited key writes one more line with the method, the path without document IDs, the status and the public identifier of the key, never the key itself; read it with `docker logs bottifact-portal`.

Caching: pages link `/static/*` with `?v=<content hash>`, served `public, max-age=31536000, immutable`; the same file without a matching `v` is `public, no-cache`. `/api/artifacts/{id}/render` is `private, no-cache` with an ETag, so a reader revalidates and gets 304 after the permission check. Rendered documents are kept in memory up to `MARGEN_RENDER_CACHE_MB` in total (default 64); a single render over 8 MB is rebuilt on each request instead of cached. Everything else stays `private, no-store`. Request telemetry is buffered in memory and written in batches (every 200 requests or 10 seconds, and on shutdown).
