# Portal operations

Portable HTML works independently. Inside a configured Margen portal, an isolated bridge adds authenticated review, shared versions and permissions. See [self-hosting](self-hosting.md) for the complete environment and deployment reference; use [the hosted service](hosted-service.md) when no server operation is needed.

## Identity and access

The portal owns its login flow: Google OAuth and configured email-code delivery. Provider credentials and the stable authentication secret live in an external environment file. Google returns to `/auth/google/callback` on the configured public origin. Administrator aliases are an instance configuration, not identities to copy into another installation.

Artifacts support private, public and unlisted visibility plus explicit access grants. Public publishing needs authorization. Readers and reviewers have distinct permissions; private notes remain author-owned. Every search, graph, reference and export endpoint must enforce access. Tokens grant selected agent capabilities; never embed them into HTML or publish them in transcripts.

The artifact iframe has an opaque origin and a restricted CSP. Credentials stay in the parent/server boundary. Do not loosen sandbox or CSP settings for styling, previews or convenience. The account UI loads external CSS/scripts. Runtime bridge data is validated as untrusted input.

## Colmena

Optional; it exists only when `BOTTIFACT_COLMENA_ISSUER` and `BOTTIFACT_COLMENA_CLIENT` are both set ([setup](self-hosting.md#colmena-optional)).

**Companies.** `BOTTIFACT_COLMENA_SPACES` is the closed list of Colmena spaces this portal serves, separated by commas (`one,two`, or `two=client-id` when that company registered its own app). It is empty by default: nobody can create an account from Colmena and link cards answer `404`. The company is always the `ws` claim of a verified token, never a URL, a parameter or a cookie. An existing account can still be linked with its own click from any space.

**Signing in.** An external identity is the pair issuer and subject, stored in `external_identities`. The email Colmena reports is shown to the person and never used to find an account. An identity without a link leads to a confirmation page with two ways on: sign in to Margen and press **Conectar**, or, if the space is on the list, create a new account. A new account has no email: grants by email or domain do not reach it, and a grant to `persona:<sub>` does. The request lasts ten minutes, works once and only in the browser that started it. When Colmena opens Margen in its own window with `next=/auth/colmena/done`, every way in ends on that page, which closes the window. Whoever controls the linked Colmena account can enter the Margen account, so remove the link in **Ajustes → Agentes** when that changes. The only link of an account without email cannot be removed. Removing a link blocks the next sign-in and does not close open sessions.

**Leaving a company.** A session born in Colmena remembers its identity and space, lasts twelve hours at most and is never extended. While it is used, Margen asks `GET <issuer>/membership?client_id=&sub=&ws=` every five minutes, with the `membership_token` Colmena gave when that person last entered in `Authorization: Bearer`, and expects `{"token": "<JWT>"}`, signed with the `jwks` keys, with `aud`, `sub`, `ws`, `uso: "membresia"`, `active` and a short `exp`. That token opens nothing else: signing in, link cards and logout refuse it.

- `active: false`, or a signed OpenID Connect back-channel logout at `POST /auth/colmena/backchannel-logout`, closes the sessions of that identity in that space, and the agent keys and connectors created in them. It also stops a sign-in from that identity that was under way: nothing Colmena answered before the notice opens a session, a key or a permission after it. A logout without `ws` covers the spaces of that identity that use the app in its `aud`; with a single app, all of them. A repeated `jti` does nothing. Valid notices have no limit; after 30 invalid ones in a minute an address gets `429`, and a notice over 16 KB gets `413`. An unknown signing key downloads the `jwks` again at most once a minute.
- An answer that does not match, or a `401` because Colmena rejects the `membership_token`, closes that session: the person enters from Colmena again. Without an answer the session goes on until fifteen minutes have passed since the last check, and then closes. An agent key is refused with `503` instead of deleted, and works again when Colmena answers or, after a `401`, when its person enters from that company again. The `membership_token` is a credential: it is kept in `colmena_sessions` (and in the pending connection, until it is finished or someone starts another sign-in after its ten minutes), so also in backups, until the row goes: at once when Colmena closes the session, or at the next sign-in from Colmena for sessions signed out or expired and revoked keys. The last one of each person and company is also in `identity_checks` while they stay in that company, or until they remove the link. It never reaches the browser or the logs. It only answers whether that person is still in that company. With a Colmena that does not give one, Margen asks without the header.
- Other identities of the same account, direct sign-ins (email or Google) and their keys are not touched. Documents are kept: same author, same company, same audience. A grant to `persona:<sub>` on a document published from that company, whatever its shelf, stops working in every session, including email or Google, until the person enters from that company again; grants by email or domain, and those on documents that were not published from a company, stay. This does not depend on the notice arriving: while someone uses the portal, whatever way they signed in, Margen asks Colmena the same question every five minutes for each of their companies that has shared something with them as `persona:`, and the worker asks before an email digest. Without an answer the grant goes on until fifteen minutes after the last confirmation and then stops, and comes back when Colmena answers; a rejected `membership_token` stops it until they enter from that company again. The rest of that session is not touched. Link cards for that person answer `401` until they enter from Colmena again.

**Which company a document belongs to.** A document created in a session born in a listed company, or with an agent key created there, belongs to it (`artifact_spaces`); a later version does not move it. Everything else, including all documents from before this feature, is personal. The **Personal** shelf, which is also the default when a document is published without `space`, hides the link card from everyone except its author, but does not take the document out of the company: a `persona:` grant on it opens only to people in that company and ends when they leave.

**Link cards.** `GET /api/colmena/preview?url=`, `GET /api/colmena/preview/page?url=` and `POST /api/colmena/access-request` accept only a preview token signed by Colmena (`uso: "vista"`), never a session or an agent token. Permission is checked on every request, nothing is cacheable and no visit is recorded.

| Answer | When |
| --- | --- |
| `200` | The person can read it: title, description, version, open comments and date, plus `page: true` when there is a first page |
| `401 {"reconnect": true}` | The identity is not linked to an account, or has not entered from that space |
| `403 {"owner": {"name", "subject"}}` | It belongs to that company and the person cannot read it. Nothing else about the document is said |
| `404` | It does not exist, is a draft, belongs to another company, is personal to someone else, or the space is not listed. The answer is the same in every case |

The page is the static thumbnail with its styles inside, up to 1.5 MB. It is rebuilt from closed lists of tags, attributes and CSS (`standalone` in `portal/preview.py`), so nothing in it can run, open a frame or reach the network even if whoever shows it loses the response headers. Do not widen those lists to improve how a document looks. An access request appears to the owner in **Comentarios → Para ti** until the person can read the document, with their identity in the company of that document, never their email or the one they have in another; if they leave that company the request goes away. The limits are ten a day per person, thirty a day per owner, and one per document and person every 24 hours. If the signing keys cannot be reached the answer is `503`.

**Going back.** The feature only adds tables. To return to an earlier version, stop the portal and the worker, back up, and run `portal/migraciones/1306_vuelta.sql`. It closes the sessions and keys born in Colmena and forgets which company each document belonged to; documents and shelves stay as they were, and so do permissions, except the `persona:` ones of people whose exit from the company of the document was recorded: the earlier version would open it to them again. Those come back only from the backup, so check it if a Colmena app was turned off and recorded as exits people who are still there; and an exit that was never recorded (from before this version, or while Colmena did not answer) is not covered.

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
