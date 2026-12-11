# Fuentes

Margen usa cinco familias con licencia OFL: Geist, Geist Mono, Instrument Serif, Literata y Reenie Beanie.

## Una sola fuente de verdad

`packages/core/styles/fonts.css` contiene las WOFF2 en base64 y viaja incrustado en cada documento. Así, un HTML descargado o abierto sin portal se ve igual y no hace ninguna solicitud de fuentes.

Solo se conservan los subsets **latin**. Cubren español, portugués, inglés y francés: tildes, ñ, ü, ¿, ¡, comillas tipográficas, rayas y el euro. Para Geist Mono también se conserva el subset de dibujo de cajas (U+2500–259F), que usan los diagramas en texto. Los subsets cirílico, vietnamita y latin-ext se eliminaron. Si un texto usa uno de esos caracteres, el navegador lo dibuja con la fuente de sistema de la misma pila.

Todas las reglas usan `font-display: swap`.

## Lo que genera el build

`python3 scripts/build.py` llama a `scripts/fonts.py`. Ese script no usa la red. Lee `fonts.css`, quita los subsets que no son latin (si vuelve a correr, el resultado es el mismo) y escribe en `portal/static/fonts/`:

| Archivo | Uso |
|---|---|
| `<familia>-<estilo>-<subset>.<hash>.woff2` | Las mismas WOFF2, como archivos. |
| `fonts.<hash>.css` | Las reglas de `fonts.css` con `url()` relativas a esos archivos. Las usan los documentos que sirve el portal. |
| `portal.<hash>.css` | Solo Geist (variable 400–600) e Instrument Serif normal, que es lo que usa la interfaz del portal. |
| `manifest.json` | Los nombres actuales y las fuentes que se precargan. |

Además, el build reescribe en `index.html`, `login.html` e `install.html` los enlaces a `portal.<hash>.css` y la precarga de Geist. Como los nombres llevan el hash del contenido, el portal puede servirlos con caché inmutable.

## Documentos servidos por el portal

El HTML guardado no cambia: conserva las fuentes incrustadas y sigue siendo portable. Solo cambia la copia que devuelve `/api/artifacts/{id}/render`, en `hosted_fonts`, dentro de `portal/reader_style.py`:

1. Si el documento trae el bloque `<style data-nota-fuente="packages/core/styles/fonts.css">`, lo quita entero.
2. En los documentos antiguos o hechos a mano, quita de los `<style>` reales solo las `@font-face` con `data:` de esas cinco familias, y sus avisos OFL. Las demás familias y reglas se quedan.
3. Añade `<link rel="stylesheet" href="/static/fonts/fonts.<hash>.css">` y precarga Geist latin. Si el estilo inicial es libro, revista o bitácora, también precarga Literata.

Los `<script>`, los `<textarea>` y los ejemplos escapados no se tocan.

La CSP de `/render` permite `style-src 'self' 'unsafe-inline'` y `font-src 'self' data:`. `data:` se mantiene para las fuentes propias de los documentos. El iframe tiene un origen opaco (sandbox sin `allow-same-origin`) y las fuentes se piden por CORS. Por eso `/static/fonts/` responde con `Access-Control-Allow-Origin: *`.

## Interfaz del portal

`index.html`, `login.html` e `install.html` ya no cargan las 729 KB de `fonts.css`. Cargan `portal.<hash>.css`, que pesa unos 10 KB sin comprimir y casi todo es el texto de la licencia. Solo declara `@font-face` con `swap` y se descarga en paralelo con `style.css`, así que no añade espera al primer pintado. Geist se precarga.

Una CSP con `script-src 'self'` no permite el truco `media="print" onload`. Tampoco hace falta: el texto se pinta con la fuente de sistema hasta que llega la WOFF2.

## Licencias

Los avisos OFL se mantienen en `fonts.css` (portable), en `fonts.<hash>.css` y en `portal.<hash>.css`.
