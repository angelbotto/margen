"""Starting styles chosen when uploading (docs/estilos.md).

A style only applies where Margen owns the design: a Margen document whose runtime already
carries the style rules, or the page view Margen builds for a PDF. Any other HTML keeps its
own design untouched; Margen only adds its bar, comments and sharing when it is read.
"""
import json
import re
from pathlib import Path

# scripts/build.py copies packages/core/themes/estilos.json here: the portal image ships portal/ only.
DATA = json.loads((Path(__file__).parent / 'static' / 'estilos.json').read_text())
ESTILOS = {e['id']: e for e in DATA['estilos']}
DEFAULT = DATA['predeterminado']
PROPIO = 'propio'
# A document generated before styles existed has no margen-estilo and reads as the editorial base.
BASE = {'tema': 'editorial', 'tipografia': 'editorial', 'modo': None}
HEAD = 32768


def _meta(content, name):
    return re.search(r'<meta name="' + re.escape(name) + r'" content="([^"<>]*)">', content[:HEAD])


def supports(content):
    """A Margen document whose embedded runtime has the style rules (generated from 0.16 on)."""
    return bool(re.search(r'<meta name="nota-tikin-version"', content[:HEAD])) and '/* ESTILOS START */' in content


def current(content):
    found = _meta(content, 'margen-estilo')
    return found[1] if found and found[1] in ESTILOS else None


def describe(kind, content=''):
    """What the upload dialog may offer for this file."""
    if kind == 'pdf':
        return {'applicable': True, 'current': None, 'reason': 'pdf'}
    if kind == 'html' and supports(content):
        return {'applicable': True, 'current': current(content) or 'editorial', 'reason': 'margen'}
    if kind == 'html' and re.search(r'<meta name="nota-tikin-version"', content[:HEAD]):
        return {'applicable': False, 'current': 'editorial', 'reason': 'margen-anterior'}
    return {'applicable': False, 'current': PROPIO, 'reason': 'propio'}


def valid(value):
    if value is None or value == PROPIO or value in ESTILOS:
        return value
    raise ValueError('Estilo desconocido: usa ' + ', '.join([*ESTILOS, PROPIO]) + '.')


def _set(content, name, value):
    found = _meta(content, name)
    tag = '<meta name="' + name + '" content="' + value + '">'
    if found:
        return content[:found.start()] + tag + content[found.end():]
    anchor = re.search(r'<meta name="nota-documento" content="[^"<>]*">', content[:HEAD])
    at = anchor.end() if anchor else 0
    return content[:at] + '\n' + tag + content[at:]


def restyle(content, estilo):
    """Switch a Margen document to another starting style, keeping what its author chose on purpose.

    Theme, typography and mode change only while they are still the previous style's defaults:
    a brand theme or an explicit typography survives the switch.
    """
    if estilo in (None, PROPIO) or not supports(content):
        return content
    before = ESTILOS.get(current(content), BASE)
    after = ESTILOS[estilo]
    content = _set(content, 'margen-estilo', estilo)
    theme = _meta(content, 'nota-tema-inicial')
    if theme is None or theme[1] == before['tema']:
        content = _set(content, 'nota-tema-inicial', after['tema'])
    typography = _meta(content, 'nota-estilo-inicial')
    if typography is None or typography[1] == before['tipografia']:
        content = _set(content, 'nota-estilo-inicial', after['tipografia'])
    mode = _meta(content, 'nota-modo-inicial')
    mode = mode[1] if mode else None
    owned = _meta(content, 'margen-brand') or _meta(content, 'margen-company')
    if after['modo'] and mode in (None, 'system', before['modo']):
        content = _set(content, 'nota-modo-inicial', after['modo'])
        content = _set(content, 'margen-theme-policy', 'project')
    elif before['modo'] and not after['modo'] and mode == before['modo']:
        content = _set(content, 'nota-modo-inicial', 'system')
        if not owned:
            content = _set(content, 'margen-theme-policy', 'reader')
    return content


# The page view Margen builds for a PDF. None keeps the historical look (the editorial one).
PDF = {
    'producto': 'body{margin:0;background:#f6f7f9;color:#16181d;font:16px/1.6 system-ui;padding:24px 20px 110px}main{max-width:1080px;margin:auto}'
                'header{margin:0 0 24px}h1{font-weight:650;letter-spacing:-.02em}img{display:block;width:100%;height:auto}'
                'figure{margin:0 0 24px;background:#fff;padding:12px;border:1px solid #e3e6eb;border-radius:12px}'
                'p{white-space:pre-wrap}figcaption,summary{font-size:12px;color:#5b6270}details{margin-bottom:24px}a{color:#3a4bd0}',
    'tecnica': 'body{margin:0;background:#1b232c;color:#d6e9ff;font:16px/1.6 system-ui;padding:24px 20px 110px}main{max-width:1080px;margin:auto}'
               'header{margin:0 0 24px}h1{font-weight:620}img{display:block;width:100%;height:auto}'
               'figure{margin:0 0 24px;background:#212b36;padding:12px;border:1px solid #2b3744;border-radius:6px}'
               'p{white-space:pre-wrap}figcaption,summary{font:12px/1.6 ui-monospace,monospace;color:#9fb3c8}details{margin-bottom:24px}a{color:#34febb}',
    'calida': 'body{margin:0;background:#fff7ef;color:#2b1d16;font:16px/1.6 ui-rounded,system-ui;padding:24px 20px 110px}main{max-width:1080px;margin:auto}'
              'header{margin:0 0 24px}h1{font-weight:780;letter-spacing:-.02em}img{display:block;width:100%;height:auto;border-radius:10px}'
              'figure{margin:0 0 24px;background:#fdeee2;padding:12px;border-radius:20px}'
              'p{white-space:pre-wrap}figcaption,summary{font-size:12px;color:#6c5345}details{margin-bottom:24px}a{color:#b13d18}',
}
