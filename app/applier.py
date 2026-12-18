"""
Apply strategies. Only hosted Greenhouse / Lever forms are automated (via Playwright).
Everything else returns 'manual_required' with the link, because most portals
(LinkedIn, Naukri, Indeed) forbid bots and offer no apply API.
"""
from urllib.parse import urlparse

async def apply(job: dict, resume: dict, dry_run: bool = True) -> tuple[str, str]:
    host = urlparse(job["url"]).netloc
    kind = "greenhouse" if "greenhouse.io" in host else "lever" if "lever.co" in host else None
    if not kind:
        return "manual_required", f"No automated apply for {host}. Open: {job['url']}"
    if dry_run:
        return "dry_run", f"Would auto-apply via {kind} form at {job['url']}"
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        return "error", "playwright not installed (pip install playwright && playwright install chromium)"
    first, _, last = (resume["name"] or "").partition(" ")
    async with async_playwright() as p:
        b = await p.chromium.launch(headless=True)
        page = await b.new_page()
        try:
            await page.goto(job["url"], timeout=30000)
            if kind == "lever" and not job["url"].rstrip("/").endswith("/apply"):
                await page.goto(job["url"].rstrip("/") + "/apply", timeout=30000)
            fills = {"first_name": first, "last_name": last, "name": resume["name"],
                     "email": resume["email"], "phone": resume["phone"]}
            for field, val in fills.items():
                if not val: continue
                loc = page.locator(f'input[name="{field}"], input[id="{field}"], input[name="{field.replace("_"," ")}"]')
                if await loc.count(): await loc.first.fill(val)
            await page.locator('input[type="file"]').first.set_input_files(resume["path"])
            await page.locator('button[type="submit"], input[type="submit"]').first.click()
            await page.wait_for_timeout(4000)
            body = (await page.inner_text("body")).lower()
            if "thank" in body or "submitted" in body or "received" in body:
                return "submitted", "Confirmation text found"
            return "needs_review", "Submitted but no confirmation seen (extra required questions or captcha?)"
        except Exception as e:
            return "error", str(e)[:300]
        finally:
            await b.close()
