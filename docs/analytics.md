# Artifact analytics with your own Umami

Analytics is disabled by default for a self-hosted instance. No credential, website ID or owner account ships in the skill. A creator can enable or disable collection for their own artifacts under **Mi trabajo → Visitas**.

To configure a separately operated Umami website:

```dotenv
MARGEN_UMAMI_URL=https://analytics.example.com
MARGEN_UMAMI_WEBSITE_ID=your-website-uuid
# Optional instance-wide initial default; individual owner preferences take precedence:
MARGEN_ANALYTICS_ENABLED=0
```

Create the website in your Umami instance with your artifact hostname, then recreate the app container to reload its environment. Invalid origins/IDs disable the remote tracker. Only an HTTPS origin without credentials or a path is accepted. Umami authentication secrets are not required for collection and must never enter HTML.

The trusted parent reader loads Umami's official `script.js` after document access succeeds, with automatic tracking disabled. It sends one manual pageview for the published artifact's canonical `/a/ID` path. It uses a generic title, an empty referrer, browser language and screen size. It does not send query strings, thread IDs, private titles, comments, notes, email, agent sessions or a custom identity. The artifact iframe's sandbox and CSP remain unchanged. The parent's CSP permits only the configured analytics origin.

Own visits, agent requests, draft/history previews, embedded library thumbnails and Do Not Track / Global Privacy Control readers are excluded by the reader path. Blockers may prevent collection; do not claim complete audience coverage. No replay, heatmap, identity or user-content capture is enabled.

Margen also stores aggregate daily page-open counts, without IP addresses or visitor IDs, for up to 365 days. Counts represent opens, not distinct people. APIs require the same artifact access as the reader; only the owner can read the aggregate dashboard. The dashboard returns at most 2,000 daily rows and states that scope. Direct repeated authorized requests can inflate the aggregate; these are product analytics, not a fraud-resistant billing counter.

## Readers per person

With collection enabled, each published-version open is also stored per reader in `artifact_views`: one row per artifact, reader and UTC day with first open, last open and count. A signed-in reader is stored by account id. A reader without a session gets a random first-party id in the `__Host-margen-lector` cookie (HttpOnly, Secure, SameSite=Lax, 400 days); no IP address or browser fingerprint is stored. Owners, agents and Do Not Track / Global Privacy Control readers are excluded, as above. Rows older than 365 days are deleted.

- The owner sees who read each of their artifacts (name, email, opens, last open) under **Compartir → Actividad del artefacto**. Readers to whom the owner shares activity see counts only.
- Portal administrators (`BOTTIFACT_ADMIN_EMAILS`) see **Ajustes → Administración → Lectura**: top 10 artifacts by unique readers and top 10 most active accounts for 7 days, 30 days or all retained history, with per-reader and per-artifact detail.
- A reader can turn on **Ocultar mis lecturas** in the account menu. New opens are then stored under the anonymous cookie id, and earlier opens are shown as anonymous while the setting is on. Hidden and cookie readers count toward unique readers but are grouped as «Visitantes sin cuenta».

Collection begins when enabled; previous visits cannot be recovered. Verification should use a clearly named integration event in Umami or a synthetic test document, never a fabricated claim of real readership. Metrics retention in Umami is configured in that independent service.

Official contracts: [tracker configuration](https://docs.umami.is/docs/tracker-configuration), [custom pageviews](https://docs.umami.is/docs/tracker-functions), [collection API](https://docs.umami.is/docs/api/sending-stats). The integration uses functions available in Umami 3.0.3; newer automatic performance/replay features are deliberately not assumed.
