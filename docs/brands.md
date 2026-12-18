# Liftit, Tikin and Catabum

Brand assets and provenance are recorded in [brands.json](../packages/core/brands/brands.json). Use the embedded authorized logo rather than reconstructing a wordmark with a similar font. Brand identity and reader palette are related but separate choices. A [starting style](estilos.md) adds shape and type on top: a brand keeps its palette and logo in any of them.

- **Liftit:** logistics identity from the documented frontend sources, including LMS Ribbon/Bay and coral tokens. Route and fleet examples are illustrative unless connected to an actual feed.
- **Tikin:** white, black and red, explicitly confirmed by the owner. Do not use the lime/lavender palette from an unrelated repository. Its logo must remain legible in both light and dark modes.
- **Catabum:** the documented community identity and violet/magenta palette. Do not infer assets from the company name.

The corresponding families each include light/dark variants. System mode follows the device. `--theme tikin` selects the family and its default identity; `--marca` can select identity independently. Check contrast, backgrounds, logo variants, chart colors and print output. Choosing a reader theme must not silently replace the artifact's company identity.

To update a brand, inspect the recorded repository path and commit, verify current authorized assets, edit family tokens and asset records, rebuild and test both modes and mobile. Do not overwrite unrelated checkouts or discard local changes. Logo rights remain with their owners; the project license does not grant trademark rights.

Agent installation is documented in [installation](installation.md); upgrading a library updates its shared skill, not existing immutable artifact versions.

Project profiles can select these identities automatically or embed another company’s local logo. See [project identity](project-identity.md) for discovery, exact remote matching and preference precedence.

## Your own brand, without touching Margen

Liftit, Tikin and Catabum ship in the core. Every other identity, and every personal touch on top of those, lives in the user's project: no edits to `brands.json` or `themes/families/*.json`, no rebuild. The artifact carries it, so it looks the same opened as a file, in another library or in the portal.

```bash
margen marca nueva --nombre "Faro" --logo logo-claro.svg --logo-oscuro logo-oscuro.svg \
  --colores "#0F766E,#F59E0B,#0B1F2A" --letra-titulos literata --radio recto --densidad amplia
```

From one to four colors (accent, secondary, and a dark and/or light neutral) it generates the light and dark families and moves every text color until it reaches AA (4.5:1) on `--papel` and `--panel`; it prints the lowest ratio per mode. The result is written to `.margen.json` as `company` (name and logo) plus `look`. `margen marca revisar` checks it again. The same command works offline; `--letra-titulos "Familia=https://…/x.woff2"` downloads the font once into `fonts/`.

`look` accepts, all optional:

| Key | Value |
|---|---|
| `colors` | 1–4 `#RRGGBB`; the palette is generated with AA. |
| `palette` | `{light, dark}` with `papel, panel, panel-2, tinta, tinta-2, tinta-3, naranja, verde, rojo, azul` (and `marca-acento`, `marca-secundario`). Rejected if a text color falls below AA. |
| `fonts` | `display` (headings), `text`, `mono`: `instrument-serif`, `geist`, `geist-mono`, `literata`, `system-sans`, `system-serif`, or `{"family", "file", "weight", "style"}` with a local WOFF2/WOFF/TTF/OTF (600 KB each, 1.5 MB total), embedded. |
| `radius` | `recto` (0.3), `suave` (1), `redondo` (1.6) or 0–3: multiplies every component radius. |
| `density` | `compacta` (0.85), `normal`, `amplia` (1.2) or 0.7–1.4: paragraph, section and grid spacing and line height. |
| `logoSize` | `[width, height]` in px for the header and print logo. |
| `base` | The Margen family readers return to when they pick another theme. |

`look` can also be a path to a shared JSON file (`"look": "../marcas/faro.json"`), go in a document's `--config` (with its own `company`), or be passed with `--look file.json`. Later sources win key by key: project, then document config, then `--look`. A look on a registered brand (`"company": {"brand": "catabum"}, "look": {"radius": "redondo"}`) keeps the brand's palette and logo and changes only the shape.

The document embeds `<script type="application/json" data-margen-marca>` and the `<style data-margen-marca>` generated from it; the contract regenerates the CSS, checks AA and each font's SHA-256, so a hand-edited copy fails validation. Readers see the brand as the first card in Themes ("Identity of this document"); choosing another theme or typography turns the brand palette or fonts off for that reader, and choosing the card restores them. Radius and density stay.

Components read only tokens: colors from the palette, `--radio` and `--densidad` from the shared tokens, fonts from `--serif`, `--sans`, `--mono`, and logo size from `--logo-ancho`/`--logo-alto` on the signature. Registered brands declare their logo size in `brands.json` (`logo_tamano`) instead of per-brand CSS.
