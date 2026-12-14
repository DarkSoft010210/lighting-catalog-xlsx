"""Optional end-to-end check of the public, static build with a disposable browser."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright


class Static(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".mjs": "text/javascript"}

    def log_message(self, *args):
        return


def run(url: str, folder: Path) -> None:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("BROWSER_EXECUTABLE") or None, headless=True)
        for width in (390, 1280):
            page = browser.new_page(viewport={"width": width, "height": 820}, reduced_motion="reduce")
            page.set_default_timeout(8000)
            try:
                page.goto(url + "?list=T01:2,P02:1")
                page.wait_for_selector("#basket[open]")
                assert page.inner_text("#sum") == "43 700 ₽"
                page.click("#back")
                page.click("#prices")
                with page.expect_download() as downloaded:
                    page.locator('a[href="prices.xlsx"]').click()
                original, update = folder / "prices.xlsx", folder / "changed.xlsx"
                downloaded.value.save_as(original)
                book = load_workbook(original)
                try:
                    assert book.active["A2"].value == "T01"
                    book.active["B2"] = 11980
                    book.active["C3"] = 0
                    book.save(update)
                finally:
                    book.close()
                page.set_input_files("#file-input", str(update))
                page.wait_for_selector("#apply")
                assert page.locator("#diff article").count() == 2
                assert "11 980 ₽" in page.inner_text("#diff")
                page.click("#apply")
                page.click("#selection")
                assert page.inner_text("#sum") == "23 960 ₽"
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                print(f"{width}px: XLSX update, stock and selection verified")
            finally:
                page.close()
        browser.close()


if __name__ == "__main__":
    docs = Path(__file__).resolve().parents[1] / "docs"
    with ThreadingHTTPServer(("127.0.0.1", 0), partial(Static, directory=str(docs))) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with TemporaryDirectory() as output:
                run(f"http://127.0.0.1:{server.server_port}/", Path(output))
        finally:
            server.shutdown()
            thread.join(5)
