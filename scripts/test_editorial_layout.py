#!/usr/bin/env python3
"""Measure editorial rhythm in headless Chromium with a synthetic report.

pip install playwright; playwright install chromium. No network required.
Checks heading and figure spacing scaled by --densidad, comfortable editorial
tables with local scrolling on phones, and theme-aware diagram surfaces at
1440/390/320 px in light and dark modes. --evidence PATH writes the measurements.
"""
import argparse
import json
import sys
import tempfile
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from contract_artifact import build  # noqa: E402

WIDTHS = (1440, 390, 320)
MODES = ('light', 'dark')
PROBE = r"""() => {
  const rect = e => e.getBoundingClientRect();
  const byId = id => document.getElementById(id);
  const gap = (a, b) => rect(b).top - rect(a).bottom;
  const headings = ['plain-subheading', 'explicit-subheading'].map(id => {
    const e = byId(id);
    return { id, before: gap(e.previousElementSibling, e), after: gap(e, e.nextElementSibling) };
  });
  const figure = byId('inline-figure');
  const region = document.querySelector('#wide-evidence .tabla-caja');
  region.focus(); region.scrollLeft = region.scrollWidth;
  const localScroll = region.scrollLeft; region.scrollLeft = 0;
  // Resolve the theme's ink through a probe: SVG text must use it, not the default black.
  const probe = document.createElement('span'); probe.style.color = 'var(--tinta)';
  byId('flow-diagram').append(probe); const ink = getComputedStyle(probe).color; probe.remove();
  const label = byId('diagram-label'), box = document.querySelector('#flow-diagram .diagrama-caja');
  const reading = byId('flow-reading');
  return {
    width: innerWidth, documentWidth: document.documentElement.scrollWidth,
    prose: rect(byId('plain-prose')).width, figure: rect(byId('wide-evidence')).width, headings,
    figureBefore: gap(byId('before-inline-figure'), figure), figureAfter: gap(figure, byId('after-inline-figure')),
    consecutiveEvidence: gap(byId('evidence-a'), byId('evidence-b')),
    componentHeadingGap: gap(byId('component-subheading').previousElementSibling, byId('component-subheading')),
    localScroll, focused: document.activeElement === region,
    regionInside: rect(region).left >= 0 && rect(region).right <= innerWidth + 1,
    tableFont: parseFloat(getComputedStyle(region.querySelector('td')).fontSize),
    ink, labelFill: getComputedStyle(label).fill,
    surface: getComputedStyle(box).backgroundColor,
    drawingVisible: rect(box).height > 0, readingVisible: rect(reading).height > 0,
  };
}"""


def luminance(color):
    channels = [float(c) / 255 for c in color[color.index('(') + 1:color.index(')')].replace(',', ' ').split()[:3]]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
    return 0.2126 * linear[0] + 0.7152 * linear[1] + 0.0722 * linear[2]


def contrast(a, b):
    high, low = sorted((luminance(a), luminance(b)), reverse=True)
    return (high + 0.05) / (low + 0.05)


class EditorialLayout(unittest.TestCase):
    evidence = None

    @classmethod
    def setUpClass(cls):
        source = (ROOT / 'tests/fixtures/editorial-rhythm.html').read_text()
        cls.html = build('Editorial layout regression', [{'id': 'start', 'titulo': 'Reading', 'html': source}], theme='linear', mode='light')
        cls.tmp = tempfile.TemporaryDirectory(prefix='margen-rhythm-')
        cls.path = Path(cls.tmp.name, 'index.html')
        cls.path.write_text(cls.html)
        cls.pw = sync_playwright().start()
        cls.browser = cls.pw.chromium.launch()

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.tmp.cleanup()

    def open(self, width, mode, density=None):
        page = self.browser.new_page(viewport={'width': width, 'height': 960}, reduced_motion='reduce')
        page.route('http**/*', lambda route: route.abort())
        page.goto(self.path.as_uri())
        page.evaluate('m => { document.documentElement.dataset.theme = m; }', mode)
        if density:
            page.evaluate('d => document.querySelector(".hoja").style.setProperty("--densidad", d)', str(density))
        page.evaluate('document.fonts.ready.then(() => true)')
        return page

    def test_rhythm_tables_and_diagrams(self):
        results = []
        for width in WIDTHS:
            for mode in MODES:
                with self.subTest(width=width, mode=mode):
                    page = self.open(width, mode)
                    data = page.evaluate(PROBE)
                    page.close()
                    data['mode'] = mode
                    results.append(data)
                    self.assertEqual(data['documentWidth'], width, data)
                    self.assertLessEqual(data['prose'], 529, data)
                    for heading in data['headings']:
                        self.assertGreaterEqual(heading['before'], 23, heading)
                        self.assertTrue(7 <= heading['after'] < heading['before'], heading)
                    self.assertGreaterEqual(data['componentHeadingGap'], 23, data)
                    # Evidence inside prose gets more room than a paragraph gap.
                    self.assertGreaterEqual(data['figureBefore'], 27, data)
                    self.assertGreaterEqual(data['figureAfter'], 27, data)
                    self.assertTrue(12 <= data['consecutiveEvidence'] < data['figureBefore'], data)
                    self.assertGreaterEqual(data['tableFont'], 15, data)
                    self.assertTrue(data['focused'] and data['regionInside'], data)
                    self.assertEqual(data['labelFill'], data['ink'], data)
                    self.assertGreaterEqual(contrast(data['labelFill'], data['surface']), 4.5, data)
                    if width > 1000:
                        self.assertGreater(data['figure'], data['prose'] * 1.5, data)
                        self.assertTrue(data['drawingVisible'] and not data['readingVisible'], data)
                    else:
                        self.assertGreater(data['localScroll'], 0, data)
                        self.assertTrue(data['readingVisible'] and not data['drawingVisible'], data)
        type(self).evidence = results

    def test_density_scales_rhythm(self):
        gaps = {}
        for density in (0.8, 1, 1.25):
            page = self.open(1440, 'light', density)
            gaps[density] = page.evaluate(PROBE)
            page.close()
        before = {d: g['headings'][1]['before'] for d, g in gaps.items()}
        figure = {d: g['figureBefore'] for d, g in gaps.items()}
        self.assertLess(before[0.8], before[1], before)
        self.assertLess(before[1], before[1.25], before)
        self.assertAlmostEqual(figure[1.25] / figure[1], 1.25, delta=0.05)

    def test_print_shows_reading_alternative(self):
        page = self.open(1440, 'light')
        page.emulate_media(media='print')
        visible = page.evaluate('() => [...document.querySelectorAll("#flow-diagram > *")].map(e => [e.className, e.getBoundingClientRect().height > 0])')
        page.close()
        self.assertIn(['diagrama-lectura', True], visible)
        self.assertIn(['diagrama-caja', False], visible)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--evidence', type=Path)
    args, rest = parser.parse_known_args()
    program = unittest.main(argv=[sys.argv[0], *rest], exit=False)
    if args.evidence and program.result.wasSuccessful() and EditorialLayout.evidence:
        args.evidence.write_text(json.dumps(EditorialLayout.evidence, indent=2) + '\n')
    sys.exit(not program.result.wasSuccessful())
