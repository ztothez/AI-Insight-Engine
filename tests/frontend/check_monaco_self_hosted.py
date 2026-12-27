from playwright.sync_api import sync_playwright
from urllib.parse import urlparse

BASE_URL = "http://localhost:8001"
failed = False

with sync_playwright() as p:
    browser = p.firefox.launch(headless=True)

    for endpoint in ["/analyze", "/agent"]:
        print(f"\nTesting {endpoint}")
        print("-" * 50)

        page = browser.new_page()
        requests = []
        errors = []
        workers = []
        failed_requests = []

        page.on("request", lambda r: requests.append(r.url))
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("worker", lambda w: workers.append(w.url))
        page.on("requestfailed", lambda r: failed_requests.append(r.url))

        page.on(
            "console",
            lambda msg: errors.append(msg.text)
            if msg.type in ("error", "warning")
            and any(word in msg.text.lower()
                    for word in ("worker", "monaco", "could not create"))
            else None
        )

        page.on(
            "response",
            lambda r: failed_requests.append(f"{r.status} {r.url}")
            if r.status >= 400 and "/monaco-editor/" in r.url
            else None
        )

        try:
            page.goto(BASE_URL + endpoint)

            page.wait_for_selector(
                ".editor-wrap.use-monaco .monaco-editor",
                timeout=15000
            )

            page.wait_for_function(
                "() => window.monaco?.editor?.getModels().length > 0"
            )

            result = page.evaluate("""
                () => {
                    const model = monaco.editor.getModels()[0];
                    const code = 'def hello(name: str):\\n    return name';

                    model.setValue(code);

                    const tokens = monaco.editor.tokenize(
                        code, 'python'
                    ).flat();

                    return {
                        language: model.getLanguageId(),
                        inputWorks: model.getValue() === code,
                        tokenTypes: [...new Set(
                            tokens.map(t => t.type)
                        )],
                        fallbackHidden:
                            document.querySelector('#fallback-editor')
                                ?.getClientRects().length === 0
                    };
                }
            """)

            page.wait_for_timeout(2000)

            cdn = [
                url for url in requests
                if urlparse(url).hostname == "cdn.jsdelivr.net"
            ]

            local = [
                url for url in requests
                if url.startswith(
                    BASE_URL + "/static/vendor/monaco-editor/"
                )
            ]

            checks = {
                "Monaco initialized": True,
                "Python language active": result["language"] == "python",
                "Editor accepts input": result["inputWorks"],
                "Python syntax tokenization": any(
                    "keyword" in t for t in result["tokenTypes"]
                ),
                "Fallback textarea hidden": result["fallbackHidden"],
                "Local Monaco assets loaded": len(local) > 0,
                "Zero jsDelivr requests": len(cdn) == 0,
                "No browser or worker errors": len(errors) == 0,
                "No failed requests": len(failed_requests) == 0,
            }

            for name, passed in checks.items():
                print(f"{'PASS' if passed else 'FAIL'}: {name}")
                if not passed:
                    failed = True

            print(f"\nLocal Monaco requests: {len(local)}")
            print(f"Workers observed: {len(workers)}")
            print(f"Token types: {result['tokenTypes']}")

            for error in errors:
                print("ERROR:", error)

            for url in cdn:
                print("CDN:", url)

            for url in failed_requests:
                print("FAILED REQUEST:", url)

        except Exception as exc:
            print("FAIL:", exc)
            failed = True

        finally:
            page.close()

    browser.close()

print("\n" + "=" * 50)
print("FINAL RESULT:", "FAILED" if failed else "PASSED")
raise SystemExit(1 if failed else 0)