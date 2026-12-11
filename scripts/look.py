"""Personalización propia de un artefacto: paleta, letras, radios, densidad y tamaño del logo.

Una marca propia vive en el proyecto del usuario (.margen.json o un archivo de marca), no en el
núcleo: no hace falta editar brands.json ni families/*.json ni reconstruir Margen. El documento
la lleva consigo en dos piezas que el contrato verifica:

  <script type="application/json" data-margen-marca>  la especificación normalizada
  <style data-margen-marca>                            el CSS generado desde ella (y las letras propias)

Sin red: las letras propias se leen de archivos locales; `marca nueva --letra-* URL` las descarga
una vez al proyecto.
"""
from pathlib import Path
import argparse, base64, hashlib, json, re, sys, urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from themes import FAMILIES, tokens  # noqa: E402

HEX = re.compile(r'#[0-9a-fA-F]{6}')
SEED = ('papel', 'panel', 'panel-2', 'tinta', 'tinta-2', 'tinta-3', 'naranja', 'verde', 'rojo', 'azul')
OPTIONAL_SEED = ('marca-acento', 'marca-secundario')
TEXT = ('tinta', 'tinta-2', 'tinta-3', 'naranja', 'verde', 'rojo', 'azul')
SURFACES = ('papel', 'panel')
AA = 4.5
FONTS = {
    'instrument-serif': "'Instrument Serif', Georgia, serif",
    'geist': "'Geist', -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
    'geist-mono': "'Geist Mono', ui-monospace, monospace",
    'literata': "'Literata', Georgia, serif",
    'system-sans': "system-ui, -apple-system, 'Segoe UI', sans-serif",
    'system-serif': "Georgia, 'Times New Roman', serif",
}
ROLES = {'display': 'serif', 'text': 'sans', 'mono': 'mono'}
FALLBACK = {'display': 'Georgia, serif', 'text': 'system-ui, sans-serif', 'mono': 'ui-monospace, monospace'}
RADIUS = {'square': .3, 'recto': .3, 'soft': 1, 'suave': 1, 'round': 1.6, 'redondo': 1.6}
DENSITY = {'compact': .85, 'compacta': .85, 'regular': 1, 'normal': 1, 'airy': 1.2, 'amplia': 1.2}
FONT_MAGIC = {b'wOF2': ('woff2', 'font/woff2'), b'wOFF': ('woff', 'font/woff'), b'\x00\x01\x00\x00': ('truetype', 'font/ttf'), b'OTTO': ('opentype', 'font/otf')}
FONT_LIMIT, FONTS_LIMIT = 600_000, 1_500_000
KEYS = {'base', 'colors', 'palette', 'fonts', 'radius', 'density', 'logoSize'}


# Color -----------------------------------------------------------------------------------------
def rgb(color):
    return [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]


def luminance(color):
    return sum(w * (c / 12.92 if c <= .03928 else ((c + .055) / 1.055) ** 2.4) for w, c in zip((.2126, .7152, .0722), rgb(color)))


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + .05) / (lb + .05)


def mix(a, b, weight):
    return '#' + ''.join(f'{round(x * 255 * (1 - weight) + y * 255 * weight):02x}' for x, y in zip(rgb(a), rgb(b))).upper()


def reach(color, surfaces, target=AA, toward=None):
    """Move a color toward black or white until it reaches the target on every surface."""
    toward = toward or ('#000000' if luminance(surfaces[0]) > .18 else '#FFFFFF')
    for step in range(26):
        candidate = mix(color, toward, step * .04)
        if all(contrast(candidate, s) >= target for s in surfaces):
            return candidate
    return toward


def generate(colors):
    """3-4 colores (acento, secundario y neutros) → familia clara y oscura con contraste AA."""
    if not 1 <= len(colors) <= 4 or not all(isinstance(c, str) and HEX.fullmatch(c) for c in colors):
        raise ValueError('Colores: de 1 a 4 en hexadecimal #RRGGBB (acento, secundario y neutros).')
    colors = [c.upper() for c in colors]
    accent, rest = colors[0], colors[1:]
    neutrals = [c for c in rest if luminance(c) < .04 or luminance(c) > .75]
    secondary = next((c for c in rest if c not in neutrals), None)
    dark = min(neutrals, key=luminance) if any(luminance(c) < .04 for c in neutrals) else mix('#101114', accent, .1)
    light = max(neutrals, key=luminance) if any(luminance(c) > .75 for c in neutrals) else mix('#FFFFFF', accent, .015)
    second = secondary or mix(accent, '#2B5FB8', .5)

    papel = light
    panel, panel2 = mix(papel, accent, .045), mix(papel, accent, .09)
    on_light = [papel, panel]
    tinta = reach(dark, on_light, 12)
    light_palette = {
        'papel': papel, 'panel': panel, 'panel-2': panel2, 'tinta': tinta,
        'tinta-2': reach(mix(tinta, accent, .3), on_light),
        'tinta-3': reach(mix(tinta, papel, .4), on_light),
        'naranja': reach(accent, on_light), 'verde': reach('#2F7A45', on_light),
        'rojo': reach('#B3362F', on_light), 'azul': reach(second, on_light),
        'marca-acento': accent, 'marca-secundario': secondary or accent,
    }
    papel = dark if luminance(dark) < .02 else reach(dark, ['#FFFFFF'], 15, '#000000')
    glow = mix('#FFFFFF', accent, .5)
    panel, panel2 = mix(papel, glow, .06), mix(papel, glow, .12)
    on_dark = [papel, panel]
    tinta = reach(mix('#FFFFFF', accent, .03), on_dark, 12)
    dark_palette = {
        'papel': papel, 'panel': panel, 'panel-2': panel2, 'tinta': tinta,
        'tinta-2': reach(mix(tinta, accent, .12), on_dark),
        'tinta-3': reach(mix(tinta, papel, .35), on_dark),
        'naranja': reach(accent, on_dark, toward='#FFFFFF'), 'verde': reach('#7CD998', on_dark, toward='#FFFFFF'),
        'rojo': reach('#FF9C85', on_dark, toward='#FFFFFF'), 'azul': reach(second, on_dark, toward='#FFFFFF'),
        'marca-acento': accent, 'marca-secundario': secondary or accent,
    }
    return {'light': light_palette, 'dark': dark_palette}


def contrast_report(palette):
    """Every text color against papel and panel, per mode. Returns (rows, failures)."""
    rows, failures = [], []
    for mode in ('light', 'dark'):
        for fg in TEXT:
            for bg in SURFACES:
                ratio = contrast(palette[mode][fg], palette[mode][bg])
                rows.append((mode, fg, bg, ratio))
                if ratio < AA:
                    failures.append(f'{mode}: --{fg} sobre --{bg} {ratio:.2f}:1 (< {AA}:1)')
    return rows, failures


# Especificación -------------------------------------------------------------------------------
def _number(value, names, low, high, field):
    if isinstance(value, str) and value in names:
        return names[value]
    if isinstance(value, (int, float)) and not isinstance(value, bool) and low <= value <= high:
        return round(float(value), 3)
    raise ValueError(f'{field}: {", ".join(sorted(names))} o un número entre {low} y {high}.')


def _font_file(path):
    blob = path.read_bytes()
    if len(blob) > FONT_LIMIT:
        raise ValueError('Letra propia mayor a 600 KB: ' + path.name)
    kind = next((v for k, v in FONT_MAGIC.items() if blob.startswith(k)), None)
    if not kind:
        raise ValueError('Letra propia: WOFF2, WOFF, TTF u OTF. ' + path.name + ' no lo es.')
    return blob, kind


def _font(role, value, base):
    """A named Margen font, or {family, file, weight?, style?} read from a local file."""
    if isinstance(value, str):
        if value not in FONTS:
            raise ValueError(f'fonts.{role}: {", ".join(FONTS)} o {{"family", "file"}}.')
        return {'name': value}, None
    if not isinstance(value, dict) or set(value) - {'family', 'file', 'weight', 'style'} or not value.get('file'):
        raise ValueError(f'fonts.{role}: indica family y file (ruta local al proyecto).')
    family = value.get('family')
    if not isinstance(family, str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 _-]{0,47}", family):
        raise ValueError(f'fonts.{role}.family: letras, números, espacios o guiones.')
    if re.match(r'https?:', str(value['file'])):
        raise ValueError(f'fonts.{role}.file: descarga la letra al proyecto (margen marca nueva --letra-* URL lo hace) y usa la ruta local.')
    path = (Path(base) / value['file']).resolve()
    if not path.is_relative_to(Path(base).resolve()) or not path.is_file():
        raise ValueError(f'fonts.{role}.file: archivo dentro de la carpeta del perfil.')
    weight = str(value.get('weight', '400'))
    style = value.get('style', 'normal')
    if not re.fullmatch(r'[1-9]00( [1-9]00)?', weight) or style not in ('normal', 'italic'):
        raise ValueError(f'fonts.{role}: weight "400" o "300 700"; style normal o italic.')
    blob, (fmt, _) = _font_file(path)
    return {'family': family, 'format': fmt, 'weight': weight, 'style': style, 'sha256': hashlib.sha256(blob).hexdigest()}, blob


def _palette(value):
    if not isinstance(value, dict) or set(value) != {'light', 'dark'}:
        raise ValueError('palette: light y dark.')
    out = {}
    for mode, colors in value.items():
        if not isinstance(colors, dict) or set(SEED) - set(colors) or set(colors) - set(SEED) - set(OPTIONAL_SEED):
            raise ValueError('palette.' + mode + ': ' + ', '.join(SEED) + ' (y opcionalmente marca-acento, marca-secundario).')
        if not all(isinstance(c, str) and HEX.fullmatch(c) for c in colors.values()):
            raise ValueError('palette.' + mode + ': colores #RRGGBB.')
        out[mode] = {k: colors[k].upper() for k in [*SEED, *OPTIONAL_SEED] if k in colors}
    return out


def load(value, base):
    """Normalize a look (object, or path to a JSON file) → (spec, font blobs by role)."""
    if isinstance(value, str):
        path = (Path(base) / value).resolve()
        if not path.is_file() or path.stat().st_size > 32768:
            raise ValueError('look: archivo de marca inexistente o mayor a 32 KB: ' + value)
        value, base = json.loads(path.read_text()), path.parent
    if not isinstance(value, dict) or set(value) - KEYS:
        raise ValueError('look acepta: ' + ', '.join(sorted(KEYS)) + '.')
    spec, blobs = {'version': 1}, {}
    if 'base' in value:
        if value['base'] not in FAMILIES:
            raise ValueError('look.base: una familia de Margen (' + ', '.join(FAMILIES) + ').')
        spec['base'] = value['base']
    if 'colors' in value and 'palette' in value:
        raise ValueError('look: usa colors (se genera la paleta) o palette (explícita), no ambos.')
    if 'colors' in value:
        if not isinstance(value['colors'], list):
            raise ValueError('look.colors: lista de 1 a 4 colores #RRGGBB.')
        spec['palette'] = generate(value['colors'])
    elif 'palette' in value:
        spec['palette'] = _palette(value['palette'])
    if 'palette' in spec:
        _, failures = contrast_report(spec['palette'])
        if failures:
            raise ValueError('Contraste AA insuficiente:\n  ' + '\n  '.join(failures))
    if 'fonts' in value:
        if not isinstance(value['fonts'], dict) or not value['fonts'] or set(value['fonts']) - set(ROLES):
            raise ValueError('look.fonts: display, text o mono.')
        spec['fonts'] = {}
        for role in ROLES:
            if role in value['fonts']:
                spec['fonts'][role], blob = _font(role, value['fonts'][role], base)
                if blob:
                    blobs[role] = blob
        if sum(map(len, blobs.values())) > FONTS_LIMIT:
            raise ValueError('Letras propias: máximo 1.5 MB en total.')
    if 'radius' in value:
        spec['radius'] = _number(value['radius'], RADIUS, 0, 3, 'look.radius')
    if 'density' in value:
        spec['density'] = _number(value['density'], DENSITY, .7, 1.4, 'look.density')
    if 'logoSize' in value:
        size = value['logoSize']
        if not isinstance(size, list) or len(size) != 2 or not all(isinstance(n, int) and 12 <= n <= 240 for n in size):
            raise ValueError('look.logoSize: [ancho, alto] en px, entre 12 y 240.')
        spec['logoSize'] = size
    return spec, blobs


def merge(*looks):
    """Later looks override earlier ones key by key (project → document config → CLI)."""
    out = {}
    for look in looks:
        if look:
            out.update(look)
    return out


# CSS ------------------------------------------------------------------------------------------
def _stack(role, font):
    if 'name' in font:
        return FONTS[font['name']]
    return "'" + font['family'] + "', " + FALLBACK[role]


def css(spec, blobs):
    """Deterministic CSS for a normalized spec. The contract regenerates and compares it."""
    out = ['/* Margen · personalización del documento (scripts/look.py). */']
    for role, font in spec.get('fonts', {}).items():
        if 'family' in font:
            data = base64.b64encode(blobs[role]).decode()
            mime = {'woff2': 'font/woff2', 'woff': 'font/woff', 'truetype': 'font/ttf', 'opentype': 'font/otf'}[font['format']]
            out.append("@font-face{font-family:'" + font['family'] + "';src:url(data:" + mime + ';base64,' + data + ") format('" + font['format'] + "');font-weight:" + font['weight'] + ';font-style:' + font['style'] + ';font-display:swap}')
    shape = {}
    if 'radius' in spec:
        shape['radio'] = str(spec['radius'])
    if 'density' in spec:
        shape['densidad'] = str(spec['density'])
    if shape:
        out.append(':root{' + ''.join('--' + k + ':' + v + ';' for k, v in shape.items()) + '}')
    if spec.get('fonts'):
        out.append(':root:not([data-marca-letras-apagada]){' + ''.join('--' + ROLES[r] + ':' + _stack(r, f) + ';' for r, f in spec['fonts'].items()) + '}')
    if 'palette' in spec:
        for mode, selector in (('light', ':root:not([data-marca-apagada])'), ('dark', ':root:not([data-marca-apagada])[data-color-mode="dark"]')):
            values = tokens(spec['palette'][mode], mode)
            out.append(selector + '{color-scheme:' + mode + ';' + ''.join('--' + k + ':' + v + ';' for k, v in values.items()) + '}')
            p = spec['palette'][mode]
            out.append(':root[data-color-mode="' + mode + '"] .paleta-mini[data-muestra-marca]{--vista-papel:' + p['papel'] + ';--vista-tinta:' + p['tinta'] + ';--vista-acento:' + p['naranja'] + ';}')
    return '\n'.join(out)


FACE = re.compile(r"@font-face\{font-family:'([^']+)';src:url\(data:[a-z0-9/]+;base64,([A-Za-z0-9+/=]+)\)")


def blobs_from_css(text):
    return {family: base64.b64decode(data) for family, data in FACE.findall(text)}


def markup(spec, blobs, name=None):
    """The two elements a document carries; `name` labels the reader's theme card."""
    data = {**spec, **({'name': name} if name else {})}
    payload = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(',', ':')).replace('<', '\\u003c')
    return '<style data-margen-marca>\n' + css(spec, blobs) + '\n</style>\n', '<script type="application/json" data-margen-marca>' + payload + '</script>'


def verify(payload, style_text):
    """Contract check: the embedded CSS is exactly what the spec generates."""
    errors = []
    try:
        data = json.loads(payload)
        spec = {k: v for k, v in data.items() if k != 'name'}
        if data.get('version') != 1 or set(spec) - KEYS - {'version'}:
            return ['Personalización con campos desconocidos.']
        if 'name' in data and (not isinstance(data['name'], str) or not 0 < len(data['name']) <= 120):
            errors.append('Personalización: nombre inválido.')
        if 'palette' in spec:
            spec['palette'] = _palette(spec['palette'])
            errors += ['Personalización: ' + f for f in contrast_report(spec['palette'])[1]]
        found = blobs_from_css(style_text)
        blobs = {}
        for role, font in spec.get('fonts', {}).items():
            if 'family' in font:
                blob = found.get(font['family'], b'')
                if hashlib.sha256(blob).hexdigest() != font.get('sha256'):
                    errors.append('Letra propia alterada o ausente: ' + font['family'])
                blobs[role] = blob
            elif font.get('name') not in FONTS:
                errors.append('Letra desconocida en la personalización.')
        if not errors and css(spec, blobs).strip() != style_text.strip():
            errors.append('El CSS de la personalización no corresponde a su especificación.')
    except (ValueError, TypeError, KeyError, AttributeError):
        errors.append('Personalización inválida.')
    return errors


# CLI: margen marca nueva -----------------------------------------------------------------------
def _download(url, folder):
    if not url.startswith('https://'):
        raise ValueError('Letra por URL: solo https.')
    request = urllib.request.Request(url, headers={'User-Agent': 'Margen/1.0'})
    blob = urllib.request.urlopen(request, timeout=20).read(FONT_LIMIT + 1)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / re.sub(r'[^A-Za-z0-9._-]', '-', url.rsplit('/', 1)[-1].split('?')[0] or 'letra')
    path.write_bytes(blob)
    _font_file(path)
    return path


def _font_option(value, role, project):
    if not value:
        return None
    if value in FONTS:
        return value
    family, _, source = value.partition('=')
    if not source:
        raise ValueError(f'--letra-{role}: un nombre ({", ".join(FONTS)}) o "Familia=ruta|URL".')
    path = _download(source, project / 'fonts') if source.startswith('http') else (project / source)
    return {'family': family.strip(), 'file': str(path.resolve().relative_to(project.resolve()))}


def slug(text):
    return re.sub(r'[^a-z0-9]+', '-', text.lower()).strip('-')[:40] or 'marca'


def new_brand(argv):
    p = argparse.ArgumentParser(prog='margen marca nueva', description='Crea la marca propia de un proyecto, sin tocar el núcleo de Margen.')
    p.add_argument('accion', choices=['nueva', 'new', 'revisar', 'check'])
    p.add_argument('--nombre', '--name', dest='nombre')
    p.add_argument('--logo', help='SVG, PNG o JPEG del proyecto para modo claro.')
    p.add_argument('--logo-oscuro', '--logo-dark', dest='logo_oscuro')
    p.add_argument('--colores', '--colors', dest='colores', help='"#acento,#secundario,#oscuro,#claro" (1 a 4).')
    p.add_argument('--base', choices=FAMILIES, help='Familia que queda cuando el lector elige otro tema.')
    p.add_argument('--letra-titulos', '--display-font', dest='display')
    p.add_argument('--letra-texto', '--text-font', dest='text')
    p.add_argument('--letra-mono', '--mono-font', dest='mono')
    p.add_argument('--radio', '--radius', dest='radio', help='recto, suave, redondo o un número 0–3.')
    p.add_argument('--densidad', '--density', dest='densidad', help='compacta, normal, amplia o 0.7–1.4.')
    p.add_argument('--logo-tamano', '--logo-size', dest='logo_tamano', help='ANCHOxALTO en px, p. ej. 120x28.')
    p.add_argument('--proyecto', '--project', dest='proyecto', type=Path, default=Path('.'), help='Carpeta del proyecto (donde vive .margen.json).')
    args = p.parse_args(argv)
    project = args.proyecto.resolve()
    profile_path = project / '.margen.json'
    profile = json.loads(profile_path.read_text()) if profile_path.is_file() else {'version': 1}
    if args.accion in ('revisar', 'check'):
        look = profile.get('look')
        if not look:
            raise SystemExit('No hay look en ' + str(profile_path))
        spec, _ = load(look, project)
        _print_report(spec)
        print('Marca correcta: ' + str(profile_path))
        return
    if not args.nombre or not args.colores:
        p.error('nueva requiere --nombre y --colores.')
    company = profile.get('company', {})
    if company.get('brand'):
        raise SystemExit('Este proyecto usa la marca registrada "' + company['brand'] + '". Quítala de .margen.json para crear una propia.')
    look = {'colors': [c.strip() for c in args.colores.split(',') if c.strip()]}
    if args.base:
        look['base'] = args.base
    fonts = {role: _font_option(getattr(args, role), role, project) for role in ROLES}
    if any(fonts.values()):
        look['fonts'] = {k: v for k, v in fonts.items() if v}
    for key, value, names in (('radius', args.radio, RADIUS), ('density', args.densidad, DENSITY)):
        if value:
            look[key] = value if value in names else float(value)
    if args.logo_tamano:
        look['logoSize'] = [int(n) for n in args.logo_tamano.lower().split('x')]
    spec, _ = load(look, project)
    company = {'name': args.nombre.strip()}
    if args.logo:
        company['logo'] = {'light': args.logo, **({'dark': args.logo_oscuro} if args.logo_oscuro else {})}
    profile.update(version=1, company=company, look=look)
    profile.setdefault('project', {'id': slug(project.name), 'name': project.name})
    profile.setdefault('preferences', {}).setdefault('themePolicy', 'project')
    from project_profile import validate_profile, company_logo
    validate_profile(profile)
    if args.logo:
        company_logo(company, project)
    profile_path.write_text(json.dumps(profile, ensure_ascii=False, indent=2) + '\n')
    _print_report(spec)
    print('Marca "' + args.nombre + '" guardada en ' + str(profile_path) + '. Los documentos creados en este proyecto la llevan consigo.')


def _print_report(spec):
    if 'palette' not in spec:
        return
    rows, _ = contrast_report(spec['palette'])
    for mode in ('light', 'dark'):
        p = spec['palette'][mode]
        print(('Claro ' if mode == 'light' else 'Oscuro') + '  papel ' + p['papel'] + '  tinta ' + p['tinta'] + '  acento ' + p['naranja'] + '  secundario ' + p['azul'])
        worst = min((r for r in rows if r[0] == mode), key=lambda r: r[3])
        print('        contraste mínimo ' + f'{worst[3]:.2f}:1' + ' (--' + worst[1] + ' sobre --' + worst[2] + ') · AA ≥ 4.5:1')


def cli(argv):
    try:
        new_brand(argv)
    except (ValueError, OSError) as error:
        raise SystemExit(str(error))


if __name__ == '__main__':
    cli(sys.argv[1:])
