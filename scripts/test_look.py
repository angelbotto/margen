"""Marca propia: paleta AA desde colores, CSS verificable, perfil portable y `margen marca nueva`."""
from pathlib import Path
import base64, json, re, subprocess, sys, tempfile, unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import look
from contract_artifact import build, validate
from project_profile import resolve

ROOT = Path(__file__).resolve().parents[1]
CONTENT = '<section id="seccion"><h2>Uno</h2><p>Texto.</p></section>'
WOFF2 = base64.b64decode(re.search(r'base64,([A-Za-z0-9+/=]+)', (ROOT / 'packages/core/styles/fonts.css').read_text())[1])


def document(project, **extra):
    spec = look.load(project['look'], project['_root']) if project.get('look') else None
    return build('Plan', [{'id': 'uno', 'titulo': 'Plan', 'html': CONTENT}], project=project, look=spec, **extra)


class Palette(unittest.TestCase):
    def test_colors_reach_aa_in_both_modes(self):
        for colors in (['#465EFF', '#FF7A57', '#181A2A'], ['#FFD400'], ['#7C4DFF', '#FF3E81', '#1A0D2E', '#FCF9FF'], ['#FC2929', '#000000', '#FFFFFF']):
            palette = look.generate(colors)
            self.assertEqual(look.contrast_report(palette)[1], [], colors)

    def test_explicit_palette_without_contrast_is_rejected(self):
        light = dict(look.generate(['#465EFF'])['light'], **{'tinta-3': '#DDDDDD'})
        with self.assertRaisesRegex(ValueError, 'Contraste AA'):
            look.load({'palette': {'light': light, 'dark': look.generate(['#465EFF'])['dark']}}, '.')

    def test_invalid_values(self):
        for bad in ({'colors': ['red']}, {'radius': 9}, {'density': 'mucha'}, {'fonts': {'display': 'comic'}}, {'base': 'nope'}, {'shadow': 1}):
            with self.assertRaises(ValueError, msg=bad):
                look.load(bad, '.')


class Document(unittest.TestCase):
    def test_new_brand_travels_with_the_document(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'fonts').mkdir()
            (root / 'fonts/titulos.woff2').write_bytes(WOFF2)
            (root / 'logo.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="#0F766E"/></svg>')
            run = subprocess.run([sys.executable, str(ROOT / 'scripts/publish.py'), 'marca', 'nueva', '--proyecto', tmp, '--nombre', 'Faro',
                                  '--logo', 'logo.svg', '--colores', '#0F766E,#F59E0B,#0B1F2A', '--letra-titulos', 'Faro Display=fonts/titulos.woff2',
                                  '--radio', 'recto', '--densidad', 'amplia', '--logo-tamano', '120x30'], capture_output=True, text=True)
            self.assertEqual(run.returncode, 0, run.stderr)
            self.assertIn('contraste mínimo', run.stdout)
            profile = json.loads((root / '.margen.json').read_text())
            self.assertEqual(profile['company']['name'], 'Faro')
            html = document(resolve(tmp))
            self.assertEqual(validate(html), [])
            self.assertIn('data-margen-marca', html)
            self.assertIn("font-family:'Faro Display'", html)
            self.assertIn('--radio:0.3;--densidad:1.2;', html)
            self.assertIn('--logo-ancho:120px;--logo-alto:30px', html)
            self.assertIn('<meta name="margen-theme-policy" content="project">', html)
            self.assertIn('packages/core/components/brand.js', html)
            # The document is the source of truth: tampering with the CSS or the font fails the contract.
            self.assertTrue(validate(html.replace('--radio:0.3;', '--radio:2;')))
            data = base64.b64encode(WOFF2).decode()
            self.assertTrue(validate(html.replace(data[:40], data[:39] + ('A' if data[39] != 'A' else 'B'))))

    def test_registered_brand_keeps_logo_size_from_its_definition(self):
        html = build('Plan', [{'id': 'uno', 'titulo': 'Plan', 'html': CONTENT}], marca='liftit')
        self.assertIn('--logo-ancho:36px;--logo-alto:36px', html)
        self.assertEqual(validate(html), [])

    def test_shape_only_look_on_a_registered_brand(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / '.margen.json').write_text(json.dumps({'version': 1, 'company': {'brand': 'catabum'}, 'look': {'radius': 'redondo', 'density': 'compacta'}}))
            html = document(resolve(tmp))
            self.assertEqual(validate(html), [])
            self.assertIn('<meta name="margen-brand" content="catabum">', html)
            self.assertNotIn('data-marca-apagada])[data-color-mode', html)

    def test_cli_refuses_registered_brand_projects(self):
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / '.margen.json').write_text(json.dumps({'version': 1, 'company': {'brand': 'tikin'}}))
            run = subprocess.run([sys.executable, str(ROOT / 'scripts/look.py'), 'nueva', '--proyecto', tmp, '--nombre', 'X', '--colores', '#123456'], capture_output=True, text=True)
            self.assertNotEqual(run.returncode, 0)


if __name__ == '__main__':
    unittest.main()
