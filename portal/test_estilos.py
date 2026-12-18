import json
import re
import sys
import unittest
from pathlib import Path
from portal import estilos, uploads
from portal.reader_style import with_initial_theme

ROOT = Path(__file__).resolve().parents[1]


def generated(**options):
    scripts = str(ROOT / 'scripts')
    sys.path.insert(0, scripts)
    try:
        import contract_artifact
        return contract_artifact.build('Informe', [{'id': 'contenido', 'titulo': 'Informe', 'html': '<h2 id="a">Uno</h2><p>Texto.</p>'}], **options)
    finally:
        sys.path.remove(scripts)


def meta(content, name):
    found = re.search(r'<meta name="' + name + r'" content="([^"]*)">', content)
    return found[1] if found else None


class StartingStyles(unittest.TestCase):
    def test_portal_copy_matches_the_library(self):
        self.assertEqual(json.loads((ROOT / 'portal/static/estilos.json').read_text()),
                         json.loads((ROOT / 'packages/core/themes/estilos.json').read_text()))
        self.assertEqual(estilos.DEFAULT, 'producto')
        html = (ROOT / 'portal/static/index.html').read_text()
        self.assertEqual(re.findall(r'name="estilo" value="([a-z]+)"', html), [*estilos.ESTILOS, 'propio'])

    def test_describe_only_offers_styles_where_margen_owns_the_design(self):
        self.assertEqual(estilos.describe('html', '<h1>Mío</h1>'), {'applicable': False, 'current': 'propio', 'reason': 'propio'})
        self.assertEqual(estilos.describe('zip'), {'applicable': False, 'current': 'propio', 'reason': 'propio'})
        self.assertTrue(estilos.describe('pdf')['applicable'])
        self.assertEqual(estilos.describe('html', generated(estilo='tecnica')), {'applicable': True, 'current': 'tecnica', 'reason': 'margen'})
        self.assertEqual(estilos.describe('html', generated())['current'], 'editorial')
        old = '<title>Viejo</title>\n<meta name="nota-tikin-version" content="4"><style>/* sin estilos */</style>'
        self.assertEqual(estilos.describe('html', old)['reason'], 'margen-anterior')

    def test_own_html_and_older_documents_are_never_restyled(self):
        own = '<!doctype html><title>Mío</title><h1>Hola</h1>'
        self.assertEqual(estilos.restyle(own, 'producto'), own)
        old = '<title>Viejo</title>\n<meta name="nota-tikin-version" content="4">\n<meta name="nota-documento" content="x">'
        self.assertEqual(estilos.restyle(old, 'calida'), old)
        doc = generated(estilo='producto')
        self.assertEqual(estilos.restyle(doc, None), doc)
        self.assertEqual(estilos.restyle(doc, 'propio'), doc)

    def test_restyle_moves_defaults_and_keeps_author_choices(self):
        doc = estilos.restyle(generated(estilo='producto'), 'tecnica')
        self.assertEqual([meta(doc, n) for n in ('margen-estilo', 'nota-tema-inicial', 'nota-estilo-inicial', 'nota-modo-inicial', 'margen-theme-policy')],
                         ['tecnica', 'sea', 'sobrio', 'dark', 'project'])
        back = estilos.restyle(doc, 'calida')
        self.assertEqual([meta(back, n) for n in ('margen-estilo', 'nota-tema-inicial', 'nota-modo-inicial', 'margen-theme-policy')],
                         ['calida', 'calida', 'system', 'reader'])
        branded = estilos.restyle(generated(estilo='producto', theme='tikin', style='libro'), 'calida')
        self.assertEqual([meta(branded, n) for n in ('margen-estilo', 'nota-tema-inicial', 'nota-estilo-inicial')], ['calida', 'tikin', 'libro'])
        legacy = estilos.restyle(generated(), 'producto')
        self.assertEqual([meta(legacy, n) for n in ('margen-estilo', 'nota-tema-inicial', 'nota-estilo-inicial')], ['producto', 'producto', 'sobrio'])
        self.assertEqual(legacy.count('<meta name="margen-estilo"'), 1)

    def test_upload_build_applies_the_style_and_validates_it(self):
        doc = generated(estilo='producto', document_id='informe')
        content, _, _ = uploads.build('informe.html', doc.encode(), None, 'upload-x', None, 'editorial')
        self.assertEqual(meta(content, 'margen-estilo'), 'editorial')
        self.assertEqual(meta(content, 'nota-documento'), 'informe')
        self.assertRaises(ValueError, estilos.valid, 'neon')
        self.assertEqual(estilos.valid('propio'), 'propio')

    def test_first_paint_carries_the_declared_style(self):
        doc = generated(estilo='calida')
        painted = with_initial_theme(doc)
        self.assertTrue(painted.startswith('<html data-margen-estilo="calida">'))
        dark = with_initial_theme(generated(estilo='tecnica'))
        self.assertTrue(dark.startswith('<html data-theme="sea" data-margen-estilo="tecnica">'))
        self.assertEqual(with_initial_theme(generated()), generated())


if __name__ == '__main__':
    unittest.main()
