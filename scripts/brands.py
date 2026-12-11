"""Identidad del documento: logos locales e incrustados, independiente del tema del lector."""
from pathlib import Path
from html import escape
import base64
import json

ROOT = Path(__file__).resolve().parents[1]
BRANDS = json.loads((ROOT / 'packages/core/brands/brands.json').read_text())['marcas']


def identity(marca, theme):
    if marca is not None and marca not in [*BRANDS, 'bottifact', 'margen']:
        raise ValueError('Marca desconocida: ' + str(marca))
    return None if marca in ('bottifact', 'margen') else marca or (theme if theme in BRANDS else None)


def logo(marca, size=None):
    brand = BRANDS[marca]
    source = (ROOT / brand['logo']).read_text()
    images = []
    width, height = size or brand['logo_tamano']
    for mode, color in brand.get('logo_tintas', {'light':'#181A2A', 'dark':'#F4F4F4'}).items():
        # SVG como imagen aislada: no inserta scripts ni IDs en el documento.
        svg = source.replace('currentColor', color)
        data = base64.b64encode(svg.encode()).decode()
        images.append('<img class="marca-logo marca-logo-'+mode+'" src="data:image/svg+xml;base64,'+data+'" alt="" width="'+str(width)+'" height="'+str(height)+'">')
    label = '<span class="marca-nombre">'+escape(brand['nombre'])+'</span>' if brand['logo_tipo']=='isotipo' else ''
    return '<span class="marca-firma" data-marca="'+marca+'" style="'+logo_box(width, height)+'">'+''.join(images)+label+'</span>'


def logo_box(width, height):
    """The logo size travels with the brand definition, not with per-brand CSS."""
    return '--logo-ancho:'+str(width)+'px;--logo-alto:'+str(height)+'px'
