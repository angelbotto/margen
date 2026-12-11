# Margen design system

Creators browse documents and revisions throughout a working day on desktop and mobile. The interface follows their light/dark preference; previews retain the document's identity.

## Visual language
The administrator uses Geist on the short type scale below. Instrument Serif is reserved for the wordmark and display headings. Colors come from the shared tokens below. Use a second surface for navigation and selection, subtle 1 px borders, 8 px controls and 14–16 px floating panels.

The reader inherits document tokens. Its three-tool dock contains Comments with the count on its speech bubble, Share, and Preferences, in that order. See [reader controls](reader-controls.md) for contextual actions and point anchoring. Comments use a compact writing surface with author, privacy and send; optional type, session and anchor context are disclosed. Appearance uses a 400 px panel with a searchable single-column theme list, independent mode control and separate typography/sound tabs.

## Tokens

`packages/core/styles/tokens.css` is the single source for the portal and the documents. `scripts/build.py` copies the whole file to `portal/static/tokens.css` (loaded before `style.css`) and inserts its shared part into `artifact.css` (`/* TOKENS START */`) and into `portal/static/review-additions.css`, so documents published before the tokens existed also get them when hosted.

| Layer | Tokens | Where it is defined |
|---|---|---|
| Palette | `--papel`, `--panel`, `--panel-2`, `--tinta`, `--tinta-2`, `--tinta-3`, `--linea`, `--linea-fuerte`, `--naranja`, `--verde`, `--rojo`, `--azul` (each with `-suave`), `--marcador`, `--foco`, `--grafica-1..5` | Documents: `artifact.css` and every theme/brand. Portal: the PORTAL section of `tokens.css` (`:root` light, `:root[data-dark]` dark), plus `--superficie` (raised surface) and `--lateral` (navigation surface). |
| Semantic | `--acento`, `--peligro`, `--exito`, `--info`, `--aviso` (each with `-suave` except `--aviso`), `--serie-1..5` | Shared section. Derived from the palette with `var()`, so they follow any theme, mode or brand without redefinition. |
| Depth | `--sombra-tinta`, `--sombra-1..3`, `--velo` | Shared section. Shadows and backdrops mix `--sombra-tinta` with transparency. |
| Type | `--t-xs..--t-xl`, `--peso-normal/medio/fuerte` | Shared section. See Typography. |
| Shape and rhythm | `--radio` (radius multiplier, 1), `--densidad` (spacing multiplier, 1) | Shared section. Components write `calc(8px * var(--radio, 1))`; a brand `look` changes them. See [brands](brands.md). |

Rules:

- Color literals (hex, `rgb()`, `oklch()`…) only appear as values of custom properties (`--name: value`). Everything else uses `var(--token)`, `color-mix()` over tokens, or `black` inside masks. `packages/core/design-tokens.test.tsx` enforces this in CSS and in interface scripts; runtime `setProperty('--token', …)` is allowed.
- Do not add literal fallbacks such as `var(--tinta,#222)`: the tokens exist everywhere a component runs.
- Prefer semantic tokens in new code (`--peligro`, not `--rojo`). The portal's historical names (`--bg`, `--ink`, `--muted`, `--line`, `--wash`, `--accent`, `--sidebar`) are aliases kept for existing CSS.
- A theme or brand customizes Margen by redefining palette tokens; semantic, depth and type tokens adapt on their own. That is the extension point for reader preferences and brand freedom.

## Typography

Six steps, light weights. Portal CSS uses only these tokens for `font-size` (or relative `em`/`%`); the design-tokens test rejects pixel sizes and weights other than 400/500/600.

| Token | Size | Use |
|---|---|---|
| `--t-xs` | 11 px | Metadata, counters, eyebrows. Nothing is smaller. |
| `--t-sm` | 12 px | Navigation, controls, table cells. |
| `--t-base` | 13 px | Interface body text. |
| `--t-md` | 15 px | Card titles, document links, reading text in panels. |
| `--t-lg` | 20 px | Section and dialog headings. |
| `--t-xl` | 26–34 px (`clamp`) | Page titles and the login headline. |

Weights: `--peso-normal` 400 for text, `--peso-medio` 500 for titles, active items and buttons, `--peso-fuerte` 600 only for a single emphasis per view.

## Icons

One set: `packages/core/assets/icons.json`, 24 px grid, 1.5 stroke, round caps and joins, no fills, shown at 16 px. `scripts/build.py` copies it into `interface.js` (`BottifactUI.icon(name)`, used by the portal and by hosted documents), into the fallback of `reader-controls.js` (standalone documents) and into the sprite `portal/static/icons.svg` for static HTML and pages without `interface.js` (`<svg><use href="/static/icons.svg#close"/></svg>`). Add or redraw an icon only in the JSON; the design-tokens test checks the copies, the stroke and that no text glyph (`×`, `◐`, `▦`, `⌄`, `✓`…) is used as an icon. Brand marks (Margen, Google, operating systems and agents) are logos, not icons, and keep their own drawing. Few icons, only where they help: navigation, icon-only buttons in thin bars, and status.

## Composition
The sidebar shows five entries: Biblioteca, Compartidos, Comentarios, Archivo and Ajustes. Biblioteca folds Guardados, Públicos, Mi trabajo, Grafo de conocimiento and Visitas under a chevron; Ajustes folds Avisos (a dot on Ajustes flags pending ones), Temas, Componentes, Developers, Conectar un agente and, for administrators, Todos los artefactos and Administración. The group holding the active view opens by itself, so every route keeps working from a link or `?view=`. Spaces and categories sit between the entries and Ajustes as filters, not destinations. On desktop the sidebar is 248 px (72 px collapsed, icons only); below 850 px it becomes a drawer. Gallery, list and table share library search and permissions. Knowledge graph, Visits and My work are dedicated destinations with project scoping. Wide tables scroll locally. Group related table actions in one perimeter; keep their names. Do not place creator management inside shared document content.

## Interaction
Use 120 ms color/surface transitions, reduced motion, explicit focus and 44 px main reader tools on mobile. Hover must not be required. Menus remain within the viewport; focus returns to the invoking control. Previews are isolated static frames loaded near the viewport. Graphs retain keyboard controls and a list alternative.

[Interface direction](interface-direction.md) records rationale and references. [Tables and mobile](mobile-and-tables.md) defines data behavior. The account UI uses external CSS under a strict CSP; do not relax it for cosmetic changes.

## Workspace navigation

[Workspace experience](workspace-experience.md) documents the dedicated graph, inline creator work and aggregate visit metrics. Keep graph controls progressively disclosed, preserve the viewport on selection, and use a readable source inspector. Search results show title, space and a text excerpt with arrow-key navigation.
