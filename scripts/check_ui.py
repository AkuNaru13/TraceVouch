"""Exercise local synthetic demos in Edge with both dev servers running."""

import os
from uuid import uuid4

from playwright.sync_api import expect, sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch(channel="msedge")
    page = browser.new_page()
    page.goto("http://127.0.0.1:5173/signup")
    page.get_by_label("Email", exact=True).fill(f"{uuid4().hex}@example.com")
    password = uuid4().hex
    page.get_by_label("Password", exact=True).fill(password)
    if key := os.getenv("API_TOKEN"):
        page.get_by_label("API key", exact=True).fill(key)
    page.get_by_role("button", name="Sign up", exact=True).click()
    expect(page.get_by_text("Trace dashboard")).to_be_visible()
    for key, status in [
        ("email-draft", "pass"),
        ("email-sent", "fail"),
        ("code-approval", "unknown"),
        ("page-published", "fail"),
    ]:
        page.get_by_label("Demo scenario").select_option(key)
        page.get_by_role("button", name="Run demo", exact=True).click()
        expect(page.locator("section.panel .badge").first).to_have_text(status)
    expect(page.get_by_text("Dismiss guide")).to_be_hidden()
    assert page.evaluate("Object.keys(sessionStorage).every(k => !k.includes('@'))")
    usage = page.get_by_role("region", name="Usage and budgets")
    expect(usage.locator("summary").first).to_contain_text("simulated")
    usage.locator("summary").first.click()
    usage.locator("summary").filter(has_text="Demo usage").click()
    expect(usage.get_by_text("Excluded from spending totals", exact=False)).to_be_visible()
    expect(usage.get_by_role("table")).to_have_count(0)
    expect(usage.get_by_text("No recorded spending yet.", exact=False)).to_be_visible()
    usage.locator("summary").first.click()
    totals = page.get_by_label("Trace totals")
    unknown = totals.get_by_role("button", name="Unknown")
    unknown.click()
    panel = page.locator("section.panel")
    expect(panel.locator("h2").first).to_have_text("Coding agent · Check change approval")
    expect(panel.locator(".badge").first).to_have_text("unknown")
    page.get_by_role("button", name="View Coding agent · Check change approval").click()
    expect(page.get_by_text("Trace history")).to_be_visible()
    page.go_back()
    expect(unknown).to_have_attribute("aria-pressed", "true")
    expect(panel.locator(".badge").first).to_have_text("unknown")
    totals.get_by_role("button", name="All traces").click()
    expect(panel.locator(".badge").first).to_have_text("fail")
    page.get_by_text("Replay", exact=True).click()
    expect(page.get_by_text("Recorded replay", exact=False)).to_be_visible()
    for fmt in ["json", "csv"]:
        with page.expect_download() as dl:
            page.get_by_text("↓ " + fmt, exact=True).click()
        assert dl.value.path().stat().st_size > 0
    page.set_viewport_size({"width": 360, "height": 740})
    assert page.evaluate("document.body.scrollWidth <= window.innerWidth")
    page.get_by_role("button", name="Account", exact=True).click()
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Password", exact=True).fill(password)
    dialog.get_by_label("Type DELETE to confirm").fill("DELETE")
    dialog.get_by_role("button", name="Delete account permanently").click()
    expect(page).to_have_url("http://127.0.0.1:5173/login")
    assert page.evaluate("""["jwt", "apiKey", "tracevouch.guide"].every(
        k => sessionStorage.getItem(k) === null)""")
    browser.close()
