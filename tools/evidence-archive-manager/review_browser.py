"""Optional browser tests. The rendered standalone artifact is the entry point."""
import os
from pathlib import Path
from playwright.sync_api import sync_playwright

file = Path(__file__).parent / "EAM-20-Review-Center.html"
with sync_playwright() as p:
    browser_family = os.getenv("EAM_TEST_BROWSER", "chromium")
    engine = getattr(p, browser_family)
    env_path = os.getenv("EAM_TEST_BROWSER_BINARY")
    browser = engine.launch(**({"executable_path": env_path} if env_path else {}))
    print(f"engine={browser_family} version={browser.version} file={file.name}",flush=True)
    for width in (320, 390, 1280):
        context = browser.new_context(viewport={"width": width, "height": 900}, offline=(browser_family=="chromium"))
        context.route("http*", lambda route: route.abort())
        page = context.new_page()
        page.set_default_timeout(4000)
        errors, http = [], []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("request", lambda r: http.append(r.url) if r.url.startswith(("http:", "https:")) else None)
        page.goto(file.as_uri())
        assert page.locator("main section").count() == 14
        assert page.locator("nav a").count() == 14
        assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
        assert "5 / 5" in page.locator("#summary").inner_text()
        page.get_by_label("検索").fill("D-04")
        assert "1 / 5" in page.locator("#summary").inner_text()
        assert "失効" in page.locator("#deadlines article").first.inner_text()
        page.get_by_label("判定", exact=True).select_option("PASS")
        assert "0 / 5" in page.locator("#summary").inner_text()
        page.get_by_role("button",name="絞り込みを解除").click()
        assert "5 / 5" in page.locator("#summary").inner_text()
        assert [e.get_attribute("href") for e in page.locator("#deadlines article a").all()] == [
          "#entry-D-04","#entry-D-01","#entry-D-03","#entry-D-05","#entry-D-02"]
        page.get_by_label("追加保存の仮定").select_option("8")
        assert "実使用 76%" in page.locator("#cap").inner_text()
        assert "90% · 個別確認" in page.locator("#cap").inner_text()
        page.get_by_label("追加保存の仮定").select_option("20")
        assert "102% · 容量超過" in page.locator("#cap").inner_text()
        page.get_by_label("容量票").select_option("no")
        assert "UNKNOWN" in page.locator("#cap").inner_text()
        page.get_by_label("台帳と基準の変化").select_option("rollback")
        assert "下限28未満" in page.locator("#generation").inner_text()
        page.get_by_label("台帳と基準の変化").select_option("all")
        assert "UNKNOWN" in page.locator("#generation").inner_text()
        page.get_by_label("復元候補").select_option("mismatch")
        assert "HOLD" in page.locator("#candidate").inner_text()
        assert page.locator("#log li").count() <= 8
        page.locator('#deadlines a').first.click()
        assert page.evaluate("location.hash") == "#entry-D-04"
        assert "FIXTURE_MATCH：1" in page.locator("#native-audit").inner_text()
        assert "85%" in page.locator("#native-cap").inner_text()
        assert "最新性 UNKNOWN" in page.locator("#native-stage").inner_text()
        assert not errors and not http, (errors, http)
        print(f"PASS {width}px: 22 assertions, external network requests=0")
        context.close()
    browser.close()
