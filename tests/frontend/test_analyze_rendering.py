"""Run with ANALYZE_URL set to the full local Analyze page URL.
Install with python -m pip install playwright && python -m playwright install firefox
Run with python test_analyze_rendering.py -v
"""
import os
import unittest
from urllib.parse import urlsplit

URL = os.environ.get("ANALYZE_URL", "")


@unittest.skipUnless(URL, "Set ANALYZE_URL to the local Analyze page")
class AnalyzeRendering(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright, expect
        if urlsplit(URL).hostname not in ("localhost", "127.0.0.1", "::1"):
            raise ValueError("Use a local frontend URL")
        cls.expect = staticmethod(expect)
        driver = sync_playwright().start()
        cls.addClassCleanup(driver.stop)
        cls.browser = driver.firefox.launch()
        cls.addClassCleanup(cls.browser.close)

    def submit(self, body, status=200):
        context = self.browser.new_context(service_workers="block")
        self.addCleanup(context.close)
        calls, errors, blocked = [], [], []
        self.addCleanup(self.assertEqual, calls, [True])
        self.addCleanup(self.assertEqual, errors, [])
        self.addCleanup(self.assertEqual, blocked, [])

        def intercept(route):
            req = route.request
            if req.method in ("GET", "HEAD", "OPTIONS"):
                return route.continue_()
            if req.method == "POST" and urlsplit(req.url).path.rstrip("/") == "/analyze":
                calls.append(True)
                return route.fulfill(status=status, json=body)
            blocked.append(req.method + " " + urlsplit(req.url).path)
            return route.abort()

        context.route("**/*", intercept)
        page = context.new_page()
        page.set_default_timeout(10000)
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(URL, wait_until="domcontentloaded")
        page.locator("#load-sample-btn").click()
        page.locator("#analyze-btn").click()
        return page

    def literal(self, node, value):
        self.expect(node).to_have_count(1)
        self.expect(node).to_be_visible()
        self.expect(node).to_have_text(value)
        self.assertEqual(node.text_content(), value)
        self.assertEqual(node.locator("*").count(), 0)

    def test_text_and_expansion(self):
        violation = "Security: <strong>VIOLATION_TEST</strong>"
        suggestion = '<strong>RECOMMENDATION_TEST</strong> & "quotes" < >'
        source = "<em>SOURCE_TEST</em>"
        content = "<span>SOURCE_CONTENT_TEST</span>"
        page = self.submit({
            "scores": dict(overall=8.5, security=7.5, maintainability=9, readability=8),
            "violations": [violation], "suggestion": suggestion,
            "sources": [dict(doc_id=source, chunk_index=42, text=content)]
        })
        root = page.locator("#results-content")
        for selector in (".violation-title", ".violation-summary"):
            self.literal(root.locator(selector), violation)
        root.locator(".violation-toggle").click()
        self.literal(root.locator(".violation-details-content"), violation)
        self.literal(root.locator("#suggestion-text"), suggestion)
        trigger = root.locator(".accordion-trigger")
        self.literal(trigger.locator(".badge"), source)
        self.expect(trigger).to_contain_text("chunk 42")
        trigger.click()
        self.literal(root.locator(".accordion-content"), content)
        root.locator('[data-filter="all"]').click()
        self.literal(root.locator(".violation-summary"), violation)

    def test_numeric_fallbacks(self):
        page = self.submit({
            "scores": dict(overall=14, security=-2, maintainability="9", readability=None),
            "violations": [], "suggestion": "Numeric check",
            "sources": [dict(doc_id="REF", chunk_index=i, text="Reference")
                        for i in [0, -1, "42", 1.5, None, 2**53]]
        })
        root = page.locator("#results-content")
        scores = ["10.0", "0.0", "0.0", "0.0"]
        self.expect(root.locator(".bullet-chart-value")).to_have_text(scores)
        self.expect(root.locator(".scores-table tbody td")).to_have_text(
            [score + " / 10" for score in scores])
        self.expect(root.locator(".accordion-trigger")).to_have_text(
            ["REF chunk 0"] + ["REF chunk N/A"] * 5)

    def test_error_text(self):
        message = '<em>ERROR_TEST</em> & "quotes"'
        page = self.submit({"detail": message}, status=400)
        for selector in ("#results-content", "#editor-alert"):
            self.literal(page.locator(selector + " p").first, message)


if __name__ == "__main__":
    if not URL:
        raise SystemExit("Set ANALYZE_URL to the full local Analyze page URL")
    unittest.main()
