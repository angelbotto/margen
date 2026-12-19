"""Real portal shell browser checks through the disposable TestClient bridge."""
import unittest
from unittest.mock import patch
import test_community_marketplace as harness


class PortalShellTests(unittest.TestCase):
    setUp = harness.BrowserTests.setUp
    tearDown = harness.BrowserTests.tearDown
    page = harness.BrowserTests.page
    assert_layout = harness.BrowserTests.assert_layout

    def test_navigation_profile_mobile_focus_and_reader(self):
        page = self.page(self.fixture.owner)
        page.goto('https://portal.test/')
        page.locator('#profile-name', has_text='Propietaria').wait_for(state='attached')
        page.locator('#sidebar-toggle').click()
        self.assertIn('sidebar-collapsed', page.locator('body').get_attribute('class'))
        page.reload()
        page.locator('#profile-name', has_text='Propietaria').wait_for(state='attached')
        self.assertIn('sidebar-collapsed', page.locator('body').get_attribute('class'))
        page.locator('#profile-trigger').click()
        self.assertTrue(page.locator('#open-settings').evaluate('(e)=>e===document.activeElement'))
        page.keyboard.press('End')
        self.assertTrue(page.locator('#logout').evaluate('(e)=>e===document.activeElement'))
        page.keyboard.press('Escape')
        self.assertTrue(page.locator('#profile-trigger').evaluate('(e)=>e===document.activeElement'))
        page.locator('#sidebar-toggle').click()
        # Five entries; Componentes lives one step away, as a tab of Explorar.
        self.assertFalse(page.locator('[data-view=components]').is_visible())
        page.locator('#portal-sidebar [data-view=public]').click()
        page.locator('#view-tabs [data-tab-view=components]').click()
        page.locator('.component-index').wait_for()
        self.assertEqual(page.locator('#library-title').inner_text(), 'Explorar')
        self.assertIn('within', page.locator('#portal-sidebar [data-view=public]').get_attribute('class'))
        self.assert_layout(page)
        page.locator('#sidebar-toggle').click()
        self.assertTrue(page.locator('#main').evaluate('(e)=>e.inert'))
        self.assertEqual(page.locator('#portal-sidebar').get_attribute('aria-modal'), 'true')
        self.assertTrue(page.locator('#sidebar-close').evaluate('(e)=>e===document.activeElement'))
        page.keyboard.press('Shift+Tab')
        self.assertTrue(page.locator('.sidebar-brand .brand').evaluate('(e)=>e===document.activeElement'))
        page.keyboard.press('Shift+Tab')
        self.assertTrue(page.locator('#profile-trigger').evaluate('(e)=>e===document.activeElement'))
        page.keyboard.press('Tab')
        self.assertTrue(page.locator('.sidebar-brand .brand').evaluate('(e)=>e===document.activeElement'))
        page.keyboard.press('Tab')
        self.assertTrue(page.locator('#sidebar-close').evaluate('(e)=>e===document.activeElement'))
        page.locator('#profile-trigger').click()
        page.keyboard.press('Escape')
        self.assertEqual(page.locator('#portal-sidebar').get_attribute('aria-modal'), 'true')
        page.keyboard.press('Escape')
        self.assertFalse(page.locator('#main').evaluate('(e)=>e.inert'))
        self.assertTrue(page.locator('#sidebar-toggle').evaluate('(e)=>e===document.activeElement'))
        page.locator('#sidebar-toggle').click()
        page.locator('#portal-sidebar [data-view=public]').click()
        self.assertFalse(page.locator('#main').evaluate('(e)=>e.inert'))
        page.locator('#view-tabs [data-tab-view=themes]').click()
        page.locator('.developers-themes').wait_for()
        self.assertFalse(page.locator('#main').evaluate('(e)=>e.inert'))
        page.goto('https://portal.test/a/' + self.fixture.a['id'])
        # A document with its own design keeps its viewport: its tools live in the portal's strip above the frame.
        page.locator('#reader-strip:not([hidden])').wait_for()
        self.assertFalse(page.locator('#portal-sidebar').is_visible())
        self.assertFalse(page.locator('.shell-topbar').is_visible())
        self.assertEqual(page.locator('#artifact-frame').bounding_box()['width'], 300)
        self.assertEqual(page.locator('#artifact-frame').bounding_box()['y'], 44)
        page.wait_for_function('() => !!document.querySelector("#review-status").textContent')
        page.locator('#reader-strip [data-strip-menu=more]').click()
        page.get_by_role('menuitem', name='Versiones y datos del documento', exact=True).click()
        page.locator('#owner-panel').wait_for()
        self.assertFalse(self.errors, self.errors)

    def test_anonymous_sections_and_legacy_link(self):
        page = self.page(self.fixture.guest)
        for section in ('themes', 'components', 'developers'):
            self.assertEqual(self.fixture.guest.get('/?view=' + section, follow_redirects=False).status_code, 200)
            page.goto('https://portal.test/?view=' + section)
            page.locator('.developers-' + section).wait_for()
            page.locator('.developers-intro').wait_for()
            self.assert_layout(page)
        page.goto('https://portal.test/?view=developers&item=theme-kaira')
        page.locator('.developer-dialog[open]').wait_for()
        self.assertFalse(self.errors, self.errors)
        self.assertEqual(self.fixture.guest.get('/', follow_redirects=False).status_code, 303)

    def test_admin_summary_lazy_performance_retry_and_logout(self):
        with patch.dict('os.environ', {'BOTTIFACT_ADMIN_EMAILS': 'owner@example.com'}):
            page = self.page(self.fixture.owner)
            calls = []
            page.on('request', lambda request: calls.append(request.url))
            page.route('**/api/admin/summary?days=30', lambda route: route.fulfill(status=503, content_type='application/json', body='{"detail":"Unavailable"}'), times=1)
            page.goto('https://portal.test/?view=admin')
            page.get_by_role('button', name='Volver a intentar', exact=True).click()
            page.locator('.adm-attn').wait_for()
            self.assertEqual(page.locator('.adm-kpis>.adm-kpi').count(), 4)
            self.assertIn('Lectores únicos', page.locator('.adm-kpis').inner_text())
            self.assertEqual(page.locator('.adm-health .adm-hl').count(), 4)
            # El rendimiento completo es caro: Resumen no lo pide; Sistema sí, con reintento.
            self.assertEqual(len([url for url in calls if '/api/operations/performance' in url]), 0)
            self.assert_layout(page)
            page.set_viewport_size({'width': 1440, 'height': 1000})
            page.route('**/api/operations/performance', lambda route: route.fulfill(status=503, content_type='application/json', body='{"detail":"Unavailable"}'), times=1)
            page.locator('[data-section=sistema]').click()
            page.locator('.adm-error', has_text='No pudimos consultar el rendimiento.').wait_for()
            page.get_by_role('button', name='Volver a intentar', exact=True).click()
            page.locator('.adm-route').first.wait_for()
            self.assertEqual(len([url for url in calls if '/api/operations/performance' in url]), 2)
            self.assert_layout(page)
            page.set_viewport_size({'width': 1440, 'height': 1000})
            page.get_by_role('link', name='Volver a Margen').first.click()
            page.locator('#profile-name', has_text='Propietaria').wait_for(state='attached')
            page.locator('#profile-trigger').click()
            page.locator('#logout').click()
            page.wait_for_url('**/login')
            self.assertFalse(self.errors, self.errors)


if __name__ == '__main__':
    unittest.main()
