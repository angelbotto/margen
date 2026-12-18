# Project identity and visual preferences

Margen uses its cube alone in generic headers. A company artifact shows the company's registered or project-supplied logo. The Margen cube remains the favicon. The project name and identifier are embedded as metadata; a single-page header also displays the project name. Company identity does not change when a reader chooses another palette.

## Resolve the project

The generator searches upward from the content/config directory for `.margen.json`, stopping at the repository boundary. Use `--project-root /path/to/project` when the content lives in a temporary directory. `--project-profile /path/to/.margen.json` selects an explicit profile; `--no-project` disables discovery.

Without a profile, an exact GitHub `origin` organization can identify an existing registered brand: `Liftitapp` → Liftit, `Tikinis` → Tikin, `CATABUM-SAS` → Catabum. Other repositories supply a project name only. Remote credentials, full URLs and filesystem paths are never written to the artifact. A folder or document containing the word “Liftit” is not evidence of company ownership.

```json
{
  "version": 1,
  "project": {"id": "delivery-experience", "name": "Delivery experience"},
  "company": {"brand": "liftit"},
  "estilo": "producto",
  "preferences": {
    "theme": "liftit",
    "mode": "system",
    "typography": "sobrio",
    "format": "chapters",
    "themePolicy": "project"
  }
}
```

`estilo` is the project's [starting style](estilos.md) (`producto`, `tecnica`, `calida` or `editorial`; default `producto`). Its theme and typography are only defaults: `preferences` and explicit flags override them. Explicit CLI appearance/format flags take precedence over document configuration, then profile preferences, then defaults. Registered companies default to their corporate family, system mode and `sobrio` typography. `--brand margen` keeps the compact Margen identity even when using a corporate palette; `--brand bottifact` remains a compatibility alias.

Reader preferences belong to the reader, not to a document. In the portal they are saved in the reader's account (`GET`/`PUT /api/me/preferences`) and apply to every artifact on every device; guests keep them in their browser. A standalone HTML file keeps them in that browser's local storage under global keys, so they also carry across documents. Only what the reader changes is saved: the author's starting theme is never recorded as a reader choice.

`themePolicy: "project"` always opens with the published project appearance (theme, mode and typography), ignoring the saved ones. Readers can change it while reading; that change is not saved, so it does not leak into other documents. `themePolicy: "reader"` (the default) lets the saved appearance take precedence. Size, line width, leading, contrast, sound and favorite themes remain reader preferences in either policy.

## Another company's logo

Use local assets with a declared company name:

```json
{
  "version": 1,
  "project": {"id": "example-board", "name": "Board review"},
  "company": {
    "name": "Example Company",
    "logo": {"light": "assets/logo-light.svg", "dark": "assets/logo-dark.svg"}
  },
  "preferences": {"theme": "linear", "mode": "system", "themePolicy": "project"}
}
```

Logo paths resolve relative to the profile and must stay inside that directory, including through symlinks. SVG, PNG and JPEG are embedded, with a 500 KB limit per file. SVGs must contain self-contained geometry without scripts, event handlers or external references. Provide separate light/dark variants when contrast requires it; otherwise the light asset is reused. A custom logo and registered `brand` are mutually exclusive. Company logo rights remain with their owners.

## Your own look

A profile can also carry `look`: palette or colors (AA-checked), fonts, radius, density and logo size. `margen marca nueva` writes it for you. Fields, precedence and examples: [brands](brands.md#your-own-brand-without-touching-margen). A profile with a `look` defaults to `themePolicy: "project"`.

## Publishing

Keep the document ID through revisions. Publish to the intended company or project space with `--space`; detecting a company is not authorization to change an existing artifact's audience or library space. The generated HTML records project/company/format metadata. This release does not automatically create or confirm knowledge-graph entities from that metadata.
