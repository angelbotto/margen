#!/usr/bin/env python3
"""Fuentes: el CSS portable con WOFF2 incrustado y las copias en archivos que sirve el portal.

packages/core/styles/fonts.css es la fuente de verdad y viaja incrustado en cada documento.
Solo conserva subsets latin (español, portugués, inglés…) y, para Geist Mono, los
símbolos de caja que usan los diagramas en texto. De él salen, sin red:

  portal/static/fonts/<familia>-<estilo>-<subset>.<hash>.woff2
  portal/static/fonts/fonts.<hash>.css   mismas reglas con url() a esos archivos (documentos servidos)
  portal/static/fonts/portal.<hash>.css  solo lo que usa la interfaz del portal
  portal/static/fonts/manifest.json      nombres actuales, para el portal
"""
from pathlib import Path
import base64, hashlib, json, re

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'packages/core/styles/fonts.css'
OUT = ROOT / 'portal/static/fonts'
PAGES = [ROOT / 'portal/static' / name for name in ('index.html', 'login.html', 'install.html')]
FACE = re.compile(r'@font-face\s*\{[^}]*\}')
LATIN = 'U+0000-00FF'
BOX = 'U+2500-259F'
# Interfaz del portal: Geist (400-600 en un solo archivo variable) e Instrument Serif para títulos.
PORTAL = {('Geist', 'normal'), ('Instrument Serif', 'normal')}


def prop(face, name):
    match = re.search(name + r':\s*([^;]+);', face)
    return match[1].strip().strip("'") if match else ''


def subset(face):
    ranges = prop(face, 'unicode-range')
    return 'latin' if ranges.startswith(LATIN) else 'symbols' if BOX in ranges else None


def latin_only(css):
    """Drop cyrillic, vietnamese and latin-ext faces; idempotent."""
    css = FACE.sub(lambda m: m[0] if subset(m[0]) else '', css)
    css = css.replace('Latin y latin-ext.', 'Solo latin.')
    return re.sub(r'\n{3,}', '\n\n', css)


def generate():
    css = latin_only(SOURCE.read_text())
    SOURCE.write_text(css)
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.iterdir():
        if old.suffix in ('.woff2', '.css'):
            old.unlink()
    files, portal = {}, []

    def extract(match):
        face = match[0]
        data = base64.b64decode(re.search(r'url\(data:font/woff2;base64,([^)]+)\)', face)[1])
        family, style = prop(face, 'font-family'), prop(face, 'font-style')
        name = '-'.join([family.lower().replace(' ', ''), style, subset(face)]) + '.' + hashlib.sha256(data).hexdigest()[:10] + '.woff2'
        (OUT / name).write_bytes(data)
        files[(family, style, subset(face))] = name
        linked = re.sub(r"url\(data:font/woff2;base64,[^)]+\)", 'url(' + name + ')', face)
        if (family, style) in PORTAL and subset(face) == 'latin':
            portal.append(linked)
        return linked

    linked = FACE.sub(extract, css)
    licenses = re.findall(r'/\* [a-z]+ · https://raw\.githubusercontent\.com/google/fonts/main/ofl/(?:geist|instrumentserif)/OFL\.txt.*?\*/', css, re.S)
    portal_css = '\n\n'.join(licenses + portal) + '\n'

    def write(stem, text):
        name = stem + '.' + hashlib.sha256(text.encode()).hexdigest()[:10] + '.css'
        (OUT / name).write_text(text)
        return name

    manifest = {'css': write('fonts', linked), 'portal': write('portal', portal_css),
                'preload': {'sans': files[('Geist', 'normal', 'latin')], 'lectura': files[('Literata', 'normal', 'latin')]}}
    (OUT / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
    for page in PAGES:
        if page.is_file():
            text = re.sub(r'/static/fonts/portal(?:\.[0-9a-f]+)?\.css', '/static/fonts/' + manifest['portal'], page.read_text())
            page.write_text(re.sub(r'/static/fonts/(?:GEIST|geist-normal-latin\.[0-9a-f]+\.woff2)', '/static/fonts/' + manifest['preload']['sans'], text))
    return manifest


if __name__ == '__main__':
    print(json.dumps(generate(), indent=2))
