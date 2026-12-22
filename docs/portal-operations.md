# Portal operations

Portable HTML works independently. Inside a configured Margen portal, an isolated bridge adds authenticated review, shared versions and permissions. See [self-hosting](self-hosting.md) for the complete environment and deployment reference; use [the hosted service](hosted-service.md) when no server operation is needed.

## Identity and access

The portal owns its login flow: Google OAuth and configured email-code delivery. Provider credentials and the stable authentication secret live in an external environment file. Google returns to `/auth/google/callback` on the configured public origin. Administrator aliases are an instance configuration, not identities to copy into another installation.

Artifacts support private, public and unlisted visibility plus explicit access grants. Public publishing needs authorization. Readers and reviewers have distinct permissions; private notes remain author-owned. Every search, graph, reference and export endpoint must enforce access. Tokens grant selected agent capabilities; never embed them into HTML or publish them in transcripts.

The artifact iframe has an opaque origin and a restricted CSP. Credentials stay in the parent/server boundary. Do not loosen sandbox or CSP settings for styling, previews or convenience. The account UI loads external CSS/scripts. Runtime bridge data is validated as untrusted input.

## Colmena

Optional; it exists only when `BOTTIFACT_COLMENA_ISSUER` and `BOTTIFACT_COLMENA_CLIENT` are both set ([setup](self-hosting.md#colmena-optional)).

**Signing in.** An external identity is the pair issuer and subject, stored in `external_identities`. The email Colmena reports is shown to the person and never used to find an account. An identity without a link leads to a confirmation page: the person signs in to Margen if needed, sees both accounts and presses **Conectar**. That request lasts ten minutes, works once and only in the browser that started it. Whoever controls the linked Colmena account can enter the Margen account, so remove the link in **Ajustes → Agentes** when that changes. Removing it blocks the next sign-in and does not close open sessions. Linking and unlinking are recorded in the audit log.

**Link cards.** `GET /api/colmena/preview?url=` accepts only a preview token signed by Colmena (`uso: "vista"`), never a session or an agent token. It returns title, description, version, open comments and date when the linked person can read the artifact. A missing artifact, one without permission, an unpublished draft and a person without a link all return the same `404`. It records no visit. If the signing keys cannot be reached it returns `503`.

**Channel notices.** Each person can send notices about one space of their own library to one Colmena channel, from **Ajustes → Agentes**. A new published version and a comment by someone else send the title and the link. The title is sent for private artifacts too; drafts, private notes and the text of comments are never sent.

- The webhook address is a credential. Screens and API responses show only its host and last four characters, and logs and error reports leave it out. It is stored readable in SQLite because the worker needs it, so protect the database and its backups.
- Only `https` on port 443 is accepted. Every resolved address must be public; the check is repeated on each delivery and the connection goes to the address that was checked. Redirects are not followed.
- The worker delivers. Connection failures, `429` and `5xx` are tried six times, after 1 minute, 5 minutes, 30 minutes, 2 hours and 6 hours. `404` or `410` pauses the notice until the person resumes it.
- If Colmena may already have received a message (no answer after sending it, or the worker stopped halfway) it is not sent again: one notice can be lost, none is repeated. Each delivery carries an `Idempotency-Key`.
- Pausing discards what was waiting. Without a running worker nothing is delivered.

## Routine publishing

```bash
python3 scripts/publish.py status
python3 scripts/publish.py listar --buscar 'quarterly review'
python3 scripts/publish.py publicar --file /path/review.html --title 'Quarterly review' --space 'Company' --agent Codex
python3 scripts/publish.py versiones --artifact-id ARTIFACT_ID
python3 scripts/publish.py comentarios --abiertos
```

The saved publishing preference is separate from public visibility. New documents are private by default. Existing document IDs resolve to revisions, preserving link, audience and feedback. Record a real session and device; missing provenance stays unknown. Organization and title edits need not create versions.

## Review and release

Upload a draft, inspect its preview, compare against the published revision and release with an expected-current guard:

```bash
python3 scripts/publish.py comparar --artifact-id ARTIFACT_ID --desde OLD_VERSION --hasta NEW_VERSION
python3 scripts/publish.py liberar --artifact-id ARTIFACT_ID --version NEW_VERSION --expected-current OLD_VERSION
```

A copied context bundle includes the artifact URL, version, hash, anchors and selected feedback. Include only authorized comments and explicitly selected own notes. It does not transmit to an AI service or reopen a session. Stale or ambiguous anchors require human/source verification. Local standalone JSON is not automatically imported into shared history.

## Delivery, recovery and upgrades

Email requires a configured provider, sender and credential. Queue acceptance is not proof of inbox delivery; inspect provider results and retry behavior. Keep logs free of tokens and document bodies. Backup uses SQLite's online backup mechanism plus required stored artifacts and a separately protected configuration snapshot. Verify restore into an empty isolated destination before switching production volumes.

```bash
python -m portal.backup --help
python -m portal.backup create --data /data --output /backups --config /path/private.env
```

Use immutable image tags, a pre-upgrade backup and health checks. Preserve UID/GID, mounts, read-only filesystem, capability restrictions and the existing public origin. Update the portable ZIP/checksum pair consistently. The portal and agent skill have separate release lifecycles; installed agents must reread the skill.

References: [SQLite backup API](https://www.sqlite.org/backup.html), [Resend idempotency](https://resend.com/docs/dashboard/emails/idempotency-keys), [W3C Web Annotation](https://www.w3.org/TR/annotation-model/). Margen uses its own selectors and does not claim full Web Annotation conformance.

## Reader activity

See [reader activity](reader-activity.md) for creator-controlled aggregate visibility, Umami reporting credentials, unique-visitor semantics and participant privacy.
