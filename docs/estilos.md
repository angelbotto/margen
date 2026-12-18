# Starting styles

Margen's own design is a reference, not an obligation. People and agents may write artifacts however they want; Margen always adds the same common controls (the thin top bar, comments, sharing and reading preferences), painted with their own `--mg-ui-*` palette that never changes with a document's style. A **starting style** is an optional, complete look for documents Margen composes.

| ID | Name | Looks like | Use it for | Palette family · typography |
| --- | --- | --- | --- | --- |
| `producto` (default) | Producto | Neutral and sober, like a tool: white, indigo accent, sans headings, boxed tables | Reports, proposals, documentation, anything without a clear reason to choose another | `producto` · `sobrio` |
| `tecnica` | Técnica oscura | Dark Duotone Dark Sea palette, mono labels and figures, dashed rules | Engineering, metrics, architecture, incident reviews | `sea` (dark) · `sobrio` |
| `calida` | Cálida de marca | Rounded type, cream and coral, pill labels, filled rows and cards | Clients, launches, announcements, decks | `calida` · `sobrio` |
| `editorial` | Editorial refinada | The editorial base: serif headings, warm paper, long-read rhythm | Essays, long memos, narrative pieces | `editorial` · `editorial` |

Every component and recipe (tables, figures, charts, diagrams, code, decks and the editorial rhythm of `editorial-flow.css`) reads tokens, so it works in all four, light and dark. Registered brands (Liftit, Tikin, Catabum…) and custom looks keep working: a style only fills what the author left open.

## Choosing one

Agents: pick by audience and brand, and use **Producto** when nothing points elsewhere.

- Engineering or data audience → `tecnica`. Customers, launches or a warm brand → `calida`. Long narrative reading → `editorial`. Everything else → `producto`.
- A company brand decides the palette (`--theme tikin`, a project `company`, a `look`); the style still decides shape and type. Do not pick a style to imitate a brand.
- The author's own HTML with its own design (an uploaded page, a prototype, a deck with its own CSS) gets **no** style.

Precedence, earliest wins: `--estilo`/`--style` on the command line, `"estilo"` in the document config, `"estilo"` at the top level of the project's `.margen.json`, then the default `producto`.

```bash
python3 scripts/create_artifact.py --content content.html --title 'Informe' --estilo tecnica --output informe.html
```

```json
{ "version": 1, "estilo": "producto", "company": { "brand": "tikin" } }
```

Theme (`--theme`), mode (`--mode`), typography (`--typography`) and `look` still win key by key over the style's defaults. `tecnica` opens dark and fixes that mode (`themePolicy: project`) unless the author chooses otherwise. `--estilo` used to name a typography preset; those values (`sobrio`, `tecnico`, `libro`, `revista`, `bitacora`) are still accepted there and set the typography only. The Python API is `build(..., estilo='producto')`.

## How it is applied

The generator writes `<meta name="margen-estilo" content="…">` and the style's theme and typography metas. `reader.js` copies the meta to `:root[data-margen-estilo]`; the hosted reader also adds it to the first frame. `packages/core/styles/estilos.css` (built into `artifact.css` as the `ESTILOS` block) holds only rules scoped to that attribute: shape (`--radio` through `:where()`, so a brand look wins), headings, labels, tables, cards and callouts. Type rules also require the style's typography, so a reader who picks another typography sees theirs. Palettes are ordinary theme families (`producto`, `calida`, `sea`); readers can still change palette and mode.

`calida` asks for the system rounded face (`ui-rounded`, SF Pro Rounded) and falls back to Geist where none exists; no font is downloaded.

## Documents already published do not change

- Every artifact embeds its CSS and declares its metas, and a document without `margen-estilo` gets no style rules. Older documents have no such meta, so they keep the editorial look even when the portal refreshes their runtime (`reader.js`, editorial reference, chart modules).
- Regenerating over an existing artifact file without naming a style keeps that file's style; a file that declared none keeps the editorial base and the generator says so. Pass `--estilo producto` to move it on purpose. When revising from another path, read the old document's `margen-estilo` (absent means `editorial`) and pass it.
- The `build()` API without `estilo` declares nothing, as before: examples, atlases and integrations keep their editorial output.

## In the portal

The upload dialog shows a gallery with the four styles and «Usar mi propio diseño». The style applies only where Margen owns the design:

- a Margen document generated with styles: it starts on the document's current style and switching changes its metas; an explicit brand theme or typography survives the switch;
- a PDF: Margen builds the page view in that style (without a choice, the historical view);
- own HTML or a ZIP site: nothing changes; only «Usar mi propio diseño» is available;
- a Margen document generated before styles: it keeps its editorial look; regenerate it with `--estilo` to change it.

The last choice is remembered in the browser for the next PDF. The API field is `estilo` on `POST /api/uploads` (`producto`, `tecnica`, `calida`, `editorial` or `propio`); `POST /api/uploads/inspect` reports `estilo: {applicable, current, reason}`.
