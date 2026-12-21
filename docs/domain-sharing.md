# Share with an email domain

An artifact owner can authorize a whole team without maintaining an email list. In **Share → People and authorized domains → A whole team**, add an exact email domain, choose **View** or **Comment**, then save permissions. In the Spanish interface these controls are **Compartir → Personas y dominios autorizados → Todo un equipo**.

Members sign in with Google or an email code. A verified account email must match the domain exactly; operator-configured aliases of that same identity also qualify. New members qualify automatically; they can open the link and find the document in **Shared**. Receiving a link alone does not grant access. Domain grants do not create administrators or editors, and the feature sends no invitation emails.

## Scope and precedence

- `example.com` matches `person@example.com`, including normalized case. A leading `@` is accepted in configuration. Domains use ASCII DNS spelling; use the ASCII/punycode form for an internationalized domain.
- It does not match `team.example.com`, `otherexample.com` or `example.com.other.org`. Wildcards, URLs, email addresses and IP addresses are rejected.
- Up to 25 domains can be assigned independently to each artifact. Instances have no maintainer-specific domain defaults.
- An explicit personal grant takes precedence over the domain grant. For example, an individually assigned viewer remains a viewer even when their domain can comment. Personal editor grants still work.
- Owners and instance administrators retain management rights. Domain grants permit only `viewer` or `commenter`.
- Drafts and other people's private notes remain excluded. Domain access does not share agent transcripts, tokens or session credentials.
- Removing a domain removes that path to access immediately on subsequent requests. An independent personal grant, ownership, administrator status or public/unlisted visibility can still allow access. Previously downloaded content cannot be withdrawn.
- Choosing Private removes both personal and domain grants. Public and unlisted visibility allow readers outside the domain; choose Invited for a team-only document.
- Domain eligibility uses the verified email recorded on the Margen account and any linked addresses in the operator-controlled `BOTTIFACT_OWNER_ALIASES` group. It is not live Google Workspace directory membership or employee offboarding. Existing sign-in sessions remain valid under the portal session policy; revoking all sessions for a departed employee requires account/session administration.

## From an agent or terminal

Publish the document privately first, then share only when the user has explicitly authorized the audience:

```bash
margen share --artifact-id ARTIFACT_ID --domain example.com --role commenter --visibility invited
margen share --artifact-id ARTIFACT_ID --domain another.example --role viewer
margen share --artifact-id ARTIFACT_ID --remove-domain another.example
margen share --artifact-id ARTIFACT_ID --visibility private
```

`--domain` and `--remove-domain` are repeatable. Additions are merged with existing domain grants; personal grants, comment settings, document ID, versions and URL are preserved unless Private is explicitly selected. Without `--visibility`, a private artifact becomes invited when a domain is added; public/unlisted artifacts retain their broader visibility. Use `--visibility invited` to restrict a document to authorized people and domains. The command reports the saved audience after writing it and refuses an older portal that lacks domain support.

The updated UI and CLI include `expected_access`, the manager-only access revision returned by the artifact endpoint. A stale save returns 409 without restoring an audience another manager revoked. Inspect the current permissions and confirm the intended change before rerunning the command. Legacy clients without this token retain last-write behavior.

## Public links, individual permissions and comments

The same command can manage the complete artifact audience. `public` allows anonymous reading and public-library discovery; `unlisted` allows anonymous reading by link without public-library discovery. Neither exposes draft versions. `invited` restricts access to authorized accounts and domains; `private` clears both kinds of grants.

```bash
# Inspect the saved audience and your effective permissions (read-only).
margen versions --artifact-id ARTIFACT_ID
# Change access on the existing URL, without uploading another version.
margen share --artifact-id ARTIFACT_ID --visibility public
margen share --artifact-id ARTIFACT_ID --visibility unlisted
# Allow a specific account to edit; domain grants cannot be editors.
margen share --artifact-id ARTIFACT_ID --email teammate@example.com --role editor --visibility invited
margen share --artifact-id ARTIFACT_ID --remove-email teammate@example.com
# Limit comments to reviewers, or allow signed-in readers to comment.
margen share --artifact-id ARTIFACT_ID --comments reviewers --guests no
margen share --artifact-id ARTIFACT_ID --comments readers --guests yes
```

`--email` and `--remove-email` are repeatable. `--role` applies to every added email and domain in that invocation; use separate commands when they need different roles. An email addition changes private to invited unless an explicit visibility is supplied. On a public or unlisted artifact, adding a person or domain retains the broader audience unless `--visibility invited` is supplied. Changing comment settings alone never broadens visibility. Guests must still sign in; `--guests yes` does not permit anonymous comment writes. Unspecified grants and settings are preserved, except that Private clears every grant. The output reports the audience read back from the server.

## Agent authorization

Agents using the owner's confirmed personal CLI connection can create new public artifacts when the user has authorized that audience:

```bash
margen publish --file /path/artifact.html --title 'Document title' --visibility public
```

Without `--visibility`, new artifacts remain private. `publish_on_create` enables automatic private publication; it is not a public default. For an existing document, use `share` to change visibility; publishing a revision preserves its audience and defaults to a draft. A user's standing instruction for a specific project or document can authorize future public publication in that scope. Keep that authorization in the agent's task/project instructions and pass `--visibility public` explicitly; there is no account-wide public-default preference.

Personal API tokens use their account's artifact permissions and have no per-token artifact or visibility scopes. The exception is a limited key. `read` sees what its account owns or was given and its notifications, and writes nothing. `review` can also comment, reply and resolve, in the name of its owner. Both expire within a year, never inherit administration, never see private notes or collaborator emails, and cannot publish, change access or manage keys. Account connection management still requires a browser session. Use separate, revocable connections for your devices; each teammate must use their own verified account rather than the owner's token. An individual editor can revise an existing artifact but cannot change its permissions. Only its owner or a portal administrator can manage access. Assignment connectors (`margen-agent`) remain draft-only and cannot use these commands to acquire public-publishing rights.

Both the portal and CLI must support these changes. Older portals reject token-based access updates with 403 even for the owner; update the portal before using `share`. Do not fall back to browser cookies or a different account when a token is rejected.

## API and compatibility

`GET /api/artifacts/{id}` returns `domain_grants` only to managers (an empty array for readers). `PUT /api/artifacts/{id}/access` accepts:

```json
{
  "visibility": "invited",
  "comments": "reviewers",
  "guests": false,
  "grants": [],
  "domain_grants": [{"domain": "example.com", "role": "commenter"}]
}
```

An explicit `domain_grants: []` revokes domain grants. Omission preserves the domain audience for older clients, except when changing to Private, which clears all grants. Invalid input is rejected atomically. Duplicate normalized domains are rejected. The SQLite migration adds an indexed `domain_grants` table without changing existing audiences; normal database backups include it.

Authenticate API calls with `Authorization: Bearer TOKEN` for the authorized account. To change only visibility, first GET the artifact as a manager, preserve `comments`, `guests`, `grants` and `domain_grants`, set the chosen `visibility`, and include `expected_access` from its `access_revision` in the PUT body. This is a replacement endpoint: omitted personal grants or comment settings are not a partial update. After success, GET again to verify the saved audience. On 409, inspect the changed permissions instead of blindly retrying an old body. A new artifact can be created with `POST /api/artifacts` and an explicit `visibility: "public"`; the normal title, HTML and stable document-ID requirements still apply.

Authorization is enforced on direct reads, rendered versions, review, library/search and context links. Matching is computed from the verified identity, never from a query parameter, guest display name, project label or theme. The shared library reports the effective role using the same precedence as direct reads.

## Linked identity discovery

An alias group represents one person, not a list of administrators or a company. Shared-with-me queries match both individual and exact-domain grants across that group, while excluding the reader's own artifacts and unrelated documents an administrator can access. Browser/query-provided email lists never expand identity. Other accounts match only their own verified email.

Multiple matching grants yield one artifact and one count. Any personal invitation overrides domain roles. If personal roles conflict across linked addresses, the most restrictive explicit role wins; among domain grants, commenter wins over viewer. Direct reads, search, legacy bookmark queries and context links use the same grant resolution. Removing a grant or configured alias takes effect on subsequent authorization checks; existing administrator access remains separate.
