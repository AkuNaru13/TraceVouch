"""Exercise a disposable Compose workspace using a private test key."""

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from playwright.sync_api import expect, sync_playwright
from qa_browser import launch_browser
from tracevouch_sdk import CaptureProfile, TraceVouchClient


def check_report(browser, page, sdk, base):
    trace_id = uuid4().hex
    hostile = '<img src="https://example.invalid/" onerror="alert(1)">'
    private = "omitted-private-value"
    sdk.upload_trace({
        "id": trace_id, "name": hostile,
        "steps": [
            {"id": "1", "agent_name": "Writer", "action": "save_draft",
             "observation": {"detail": private}, "error": private},
            {"id": "2", "agent_name": hostile, "action": {"input": private},
             "observation": {}},
        ],
        "metadata": {"extra": private, "agent_version": "test-1"}, "final_response": private,
    })
    sdk.run_assertion(trace_id, [
        {"path":"final_response","op":"eq","value":"hidden-expected"},
        {"path":"steps.0.observation.approval","op":"eq","value":True},
        {"path":"steps.0.observation.detail.extra","op":"missing"},
    ])
    page.goto(base + "/trace/" + trace_id)
    guidance = "This field was not recorded. Check the path or capture the field."
    expect(page.get_by_text(guidance, exact=True)).to_be_visible()
    expect(page.get_by_text("Check the field path and indexes.", exact=False)).to_be_visible()
    with page.expect_download() as download:
        page.get_by_role("button", name="Download html", exact=True).click()
    with TemporaryDirectory() as folder:
        path = Path(folder) / "report.html"
        download.value.save_as(path)
        html = path.read_text(encoding="utf8")
        assert private not in html and "hidden-expected" not in html
        offline = browser.new_context(offline=True, viewport={"width":360,"height":740})
        try:
            report = offline.new_page()
            requests = []
            report.on("request", lambda r: requests.append(r.url))
            report.goto(path.as_uri())
            expect(report.locator("h1")).to_have_text(hostile)
            expect(report.get_by_text("Agent version test-1", exact=True)).to_be_visible()
            expect(report.locator("script,img,iframe,link")).to_have_count(0)
            expect(report.locator("strong").first).to_have_text("unknown")
            expect(report.get_by_text(guidance, exact=True)).to_be_visible()
            expect(report.locator("strong.fail")).to_have_count(1)
            expect(report.get_by_text("Save draft", exact=True)).to_be_visible()
            assert report.evaluate("document.body.scrollWidth <= innerWidth")
            assert not any(url.startswith("http") for url in requests)
        finally:
            offline.close()
    print("Offline HTML report, escaping and payload omissions passed")


def main():
    key = os.environ["API_TOKEN"]
    sdk = TraceVouchClient(api_key=key, agent_version="review-2.0")
    email = uuid4().hex + "@example.com"
    password = uuid4().hex
    name = "UI " + uuid4().hex
    with sync_playwright() as pw:
        browser = launch_browser(pw)
        page = browser.new_page()
        page.set_default_timeout(15000)
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        base = "http://127.0.0.1:5173"
        page.goto(base + "/scenarios")
        expect(page).to_have_url(base + "/login", timeout=30_000)
        page.get_by_role("link", name="Sign up").click()
        for action in ("Sign up", "Log in"):
            page.get_by_label("Email", exact=True).fill(email)
            page.get_by_label("Password", exact=True).fill(password)
            page.get_by_label("API key", exact=True).fill(key)
            page.get_by_role("button", name=action, exact=True).click()
            expect(page.get_by_text("Trace dashboard")).to_be_visible()
            if action == "Sign up":
                page.get_by_role("button", name="Log out").click()
                expect(page).to_have_url(base + "/login", timeout=30_000)
        sdk.login(email, password)
        assert sdk.get_me()["email"] == email
        assert sdk.list_my_traces()["items"] == []
        expect(page.get_by_text("Dismiss guide")).to_be_visible()
        page.get_by_text("Dismiss guide").click()
        assert page.evaluate("Object.keys(sessionStorage).every(k => !k.includes('@'))")
        page.evaluate("sessionStorage.setItem('guide:old@example.com', 'dismissed')")
        page.reload()
        expect(page.get_by_text("Trace dashboard")).to_be_visible()
        assert page.evaluate("sessionStorage.getItem('guide:old@example.com') === null")
        expect(page.get_by_text("Dismiss guide")).to_be_hidden()
        page.get_by_role("link", name="Scenarios").click()
        page.get_by_role("button", name="Save", exact=True).click()
        expect(page.get_by_role("alert")).to_contain_text("name")
        page.get_by_label("Scenario name").fill(name)
        page.get_by_label("Agent name").fill("Orders")
        page.get_by_label("Action", exact=True).fill("Check ownership")
        page.get_by_label("Observation").fill("pass")
        page.get_by_label("Expected verdict").select_option("pass")
        page.get_by_role("button", name="Add row").click()
        handles = page.get_by_text("Drag step")
        # Keep both handles away from Chrome's drag auto-scroll zones.
        handles.evaluate_all("""([first, last]) => {
            const middle = (first.getBoundingClientRect().top +
                            last.getBoundingClientRect().bottom) / 2;
            window.scrollBy({top: middle - innerHeight / 2, behavior: "instant"});
        }""")
        expect(handles.first).to_be_in_viewport(ratio=1)
        expect(handles.last).to_be_in_viewport(ratio=1)
        handles.first.hover()
        page.mouse.down()
        box = handles.last.bounding_box()
        page.mouse.move(box["x"] + 10, box["y"] + 10, steps=18)
        page.mouse.move(box["x"] + 18, box["y"] + 10)
        page.mouse.up()
        expect(page.get_by_label("Action", exact=True).last).to_have_value(
            "Check ownership"
        )
        page.get_by_label("Move step 2 up").click()
        expect(page.get_by_text("2 words", exact=True)).to_be_visible()
        page.get_by_label("Select row 2").check()
        page.keyboard.press("Delete")
        expect(page.get_by_text("Remove row")).to_have_count(1)
        page.keyboard.press("Control+z")
        expect(page.get_by_text("Remove row")).to_have_count(2)
        page.get_by_text("More actions").click()
        page.get_by_role("button", name="Redo").click()
        expect(page.get_by_text("Remove row")).to_have_count(1)
        page.keyboard.press("Control+s")
        expect(page.locator("output")).to_contain_text("Saved")
        saved = next(s for s in sdk.list_scenarios() if s["name"] == name)
        assert saved in sdk.list_my_scenarios()["items"]
        page.get_by_label("Observation").fill("fail")
        page.get_by_role("button", name="Save", exact=True).click()
        expect(page.get_by_label("Observation")).to_have_value("fail")
        page.get_by_role("button", name="Revision history").click()
        page.get_by_label("Saved revision").select_option("1")
        page.get_by_role("button", name="Run revision").click()
        expect(page.locator("output")).to_contain_text("Revision 1 · pass")
        expect(page.get_by_label("Observation")).to_have_value("fail")
        page.get_by_role("button", name="Load into editor").click()
        expect(page.get_by_label("Observation")).to_have_value("pass")
        assert sdk.run_scenario(saved["id"])["verdict"] == "fail"
        page.get_by_role("button", name="Save", exact=True).click()
        expect(page.locator("output")).to_contain_text("Saved")
        assert sdk.run_scenario(saved["id"])["revision"] == 3
        assert sdk.run_scenario(saved["id"])["verdict"] == "pass"
        page.get_by_role("button", name="Run scenario", exact=True).first.click()
        expect(page.locator("output")).to_contain_text("Expectations matched")
        expect(page.get_by_text("Scenario complete · pass")).to_be_visible()
        page.get_by_role("button", name="Run history", exact=True).click()
        runs = page.get_by_role("region", name="Saved runs")
        runs.get_by_role("button").filter(has_text="Revision 1").first.click()
        runs.get_by_role("button", name="Set as baseline").click()
        expect(runs).to_contain_text("Baseline · Revision 1")
        runs.get_by_role("button").filter(has_text="Revision 2").first.click()
        expect(runs.get_by_label("Baseline comparison")).to_contain_text("Observed pass → fail")
        runs.get_by_role("button", name="Clear baseline").click()
        expect(runs.get_by_label("Baseline comparison")).to_have_count(0)
        expect(runs).to_contain_text("Expected pass · Observed fail")
        expect(page.get_by_label("Observation")).to_have_value("pass")
        page.get_by_role("button", name="Run history", exact=True).click()
        page.get_by_text("More actions").click()
        page.get_by_text("Duplicate scenario").click()
        expect(page.get_by_label("Scenario name")).to_have_value(name + " - copy")
        page.keyboard.press("Control+z")
        page.get_by_role("checkbox", name=name).check()
        with page.expect_download() as download:
            page.get_by_role("button", name="Export selected as JSON").click()
        records = json.loads(download.value.path().read_text(encoding="utf8"))
        assert records == [saved]
        records.append({**saved, "name": name + " copy"})
        records[-1]["steps"][0]["action"] = {"apiKey": "synthetic-export-canary"}
        records.append({"name": ""})
        page.get_by_label("Scenario JSON file", exact=True).set_input_files(
            {
                "name": "cases.json",
                "mimeType": "application/json",
                "buffer": json.dumps(records).encode(),
            }
        )
        expect(page.locator("output")).to_contain_text("Imported 1")
        expect(page.get_by_role("alert")).to_contain_text("Item 3")
        page.get_by_role("checkbox", name=name + " copy").check()
        with page.expect_download() as sanitized:
            page.get_by_role("button", name="Export selected as JSON").click()
        exported = sanitized.value.path().read_text(encoding="utf8")
        assert "synthetic-export-canary" not in exported and "[REDACTED]" in exported
        page.get_by_role("button", name="Batch Run").click()
        expect(page.locator("tbody tr")).to_have_count(2)
        expect(page.locator("#batch-results")).to_contain_text("Matched")
        other = next(s for s in sdk.list_scenarios() if s["name"] == name + " copy")
        other["name"] += " revised"
        sdk.update_scenario(other["id"], other)
        page.get_by_role("button", name="Batch Run").click()
        expect(page.get_by_role("alert")).to_contain_text("Scenario changed")
        expect(page.locator("#batch-results")).to_have_count(0)
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_text("More actions").click()
        page.get_by_role("button", name="Delete", exact=True).click()
        expect(page.locator("output")).to_contain_text("deleted")
        page.get_by_role("link", name="Import trace").click()
        before = sdk.list_traces()
        assert sdk.import_trace_csv(",Orders,check,ok,pass")["valid"] == 1
        page.get_by_role("button", name="CSV", exact=True).click()
        upload = page.get_by_label("Trace CSV", exact=True)
        page.get_by_role("button", name="Use sample CSV").click()
        expect(upload).to_have_value(r"C:\fakepath\sample.csv")
        valid_csv = b",Orders,check,ok,fail"
        for content in [valid_csv + b"\n2,Orders,check,ok,invalid", valid_csv]:
            upload.set_input_files(
                {"name": "steps.csv", "mimeType": "text/csv", "buffer": content}
            )
            validate = page.get_by_role("button", name="Validate", exact=True)
            expect(validate).to_be_enabled(timeout=5000)
            validate.click()
            expect(page.locator("table tbody tr")).to_have_count(1)
            if content != valid_csv:
                expect(page.get_by_role("alert")).to_contain_text("Row 2")
                expect(page.get_by_text("Create Scenario from Trace")).to_have_count(0)
                page.get_by_text("Discard preview").click()
        expect(page.get_by_text("Validated · Not saved")).to_be_visible()
        saved_cases = sdk.list_scenarios()
        page.get_by_text("Create Scenario from Trace").click()
        expect(page.get_by_label("Expected verdict")).to_have_value("fail")
        assert sdk.list_traces() == before and sdk.list_scenarios() == saved_cases
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_role("link", name="Import trace").click()
        upload = page.get_by_label("Trace JSON", exact=True)
        expect(upload).to_be_visible()
        validate = page.get_by_role("button", name="Validate", exact=True)
        expect(validate).to_be_disabled()
        page.get_by_role("button", name="Use sample JSON").click()
        expect(upload).to_have_value(r"C:\fakepath\sample.json")
        validate.click()
        expect(page.get_by_text("Validated · Not saved")).to_be_visible()
        expect(upload).to_have_value(r"C:\fakepath\sample.json")
        actions = page.get_by_role("list", name="Recorded actions")
        expect(actions.locator("strong")).to_have_text(
            ["Read thread", "Compose reply", "Send email"]
        )
        raw = page.locator(".preview-json pre")
        expect(raw).to_be_hidden()
        page.get_by_text("View validated JSON", exact=True).click()
        expect(raw).to_be_visible()
        assert json.loads(raw.inner_text())["steps"][-1]["action"] == "send_email"
        page.get_by_role("button", name="Discard preview").click()
        expect(upload).to_have_value("")
        upload.set_input_files(Path("data/demos/order_cancel.json"))
        expect(validate).to_be_enabled(timeout=5000)
        validate.click()
        expect(page.get_by_text("Validated · Not saved")).to_be_visible()
        assert sdk.list_traces() == before
        assert sdk.validate_trace(
            json.loads(Path("data/demos/order_cancel.json").read_text())
        )["valid"]
        page.get_by_role("button", name="Save validated trace").click()
        expect(page.locator("output")).to_have_text("Saved")
        expect(page.get_by_text("Trace imported", exact=True)).to_be_visible()
        expect(page.get_by_role("button", name="Import another trace")).to_be_enabled()
        expect(page.get_by_role("button", name="Save validated trace")).to_have_count(0)
        page.get_by_role("button", name="Create Scenario from Trace").click()
        expect(page.get_by_role("textbox", name="Action")).to_have_count(3)
        page.get_by_text("Save scenario").click()
        expect(page.locator("output")).to_contain_text("Saved")
        trace = sdk.get_trace("order-cancel")
        del trace["result"]
        trace["id"] = uuid4().hex
        trace["steps"][0]["action"] = "Changed"
        reply_only, masked, removed = (uuid4().hex for _ in range(3))
        original = {**trace, "steps": sdk.get_trace("order-cancel")["steps"]}
        duplicate = uuid4().hex
        sdk.upload_trace({**original, "id":duplicate})
        sdk.upload_trace({**original,"id":reply_only,"final_response":"Different reply"})
        sdk.upload_trace({**original,"id":masked,"final_response":{"password":"private-value"}})
        sdk.upload_trace({**original,"id":removed,"steps":original["steps"][:-1]})
        sdk.upload_trace(trace)
        page.goto(base + "/diff")
        page.get_by_label("Baseline").select_option("order-cancel")
        for candidate, verdict in [(reply_only, "fail"), (masked, "unknown"), (removed,"fail")]:
            page.get_by_label("Candidate").select_option(candidate)
            page.get_by_role("button", name="Compare").click()
            expect(page.locator("output")).to_have_text(verdict)
            if candidate == masked:
                expect(page.get_by_text("Masked values cannot be compared.",exact=False)).to_be_visible()
                expect(page.locator("main")).not_to_contain_text("private-value")
            if candidate == reply_only:
                expect(page.get_by_text('"Different reply"',exact=True)).to_be_visible()
        page.get_by_label("Candidate").select_option("order-cancel")
        expect(page.get_by_role("button", name="Compare")).to_be_disabled()
        expect(page.get_by_text("Choose two different recordings.")).to_be_visible()
        for candidate, status in [(duplicate, "pass"), (trace["id"], "fail")]:
            page.get_by_label("Candidate").select_option(candidate)
            page.get_by_role("button", name="Compare").click()
            expect(page.locator("output")).to_have_text(status)
        expect(page.locator("table")).to_be_visible()
        page.get_by_role("button", name="Create scenario from diff").click()
        expect(page.get_by_role("textbox", name="Action")).to_have_value("Changed")
        page.once("dialog", lambda dialog: dialog.accept())
        page.get_by_role("link", name="Dashboard").click()
        expect(
            page.locator("article button").filter(has_text="Timeline").first
        ).to_be_visible()
        page.get_by_label("Search traces").fill("no matching synthetic trace")
        expect(page.get_by_label("Trace cards").locator("article")).to_have_count(0)
        expect(page.get_by_text("Execution timeline")).to_have_count(0)
        page.get_by_label("Search traces").fill("  ORDER-CANCEL  ")
        expect(page.get_by_label("Trace cards").locator("article")).to_have_count(1)
        page.get_by_label("Search traces").fill("")
        page.get_by_label("Trace totals").get_by_role("button", name="Unknown").click()
        expect(page.get_by_label("Trace cards").locator("article")).to_have_count(0)
        page.get_by_label("Trace totals").get_by_role("button", name="Unscored").click()
        expect(page.get_by_label("Trace cards").locator("article")).to_have_count(6)
        page.locator("article button").filter(has_text="View").first.click()
        expect(page.get_by_text("Execution timeline")).to_be_visible()
        expect(page.get_by_text("Back to dashboard")).to_be_visible()
        page.locator("summary").filter(has_text="Create assertion").click()
        page.get_by_label("Expected value").fill("Changed")
        page.get_by_role("button", name="Run checks").click()
        expect(page.get_by_text("Checks complete · pass")).to_be_visible()
        assert sdk.get_trace(trace["id"])["result"]["verdict"] == "pass"
        for op, label, value, status in [
            ("regex", "Expected value", "^Chang.d$", "pass"),
            ("missing", "Field path", "metadata.nonexistent", "pass"),
            ("forbidden_action", "Forbidden action", "Changed", "fail"),
        ]:
            page.get_by_label("Condition", exact=True).select_option(op)
            page.get_by_label(label, exact=True).fill(value)
            page.get_by_role("button", name="Run checks").click()
            expect(page.get_by_text("Checks complete · " + status)).to_be_visible()
            result = sdk.get_trace(trace["id"])["result"]
            assert result["verdict"] == status and result["results"][0]["rule"]["op"] == op
        page.get_by_text("Back to dashboard").click()
        unscored = page.get_by_label("Trace totals").get_by_role("button", name="Unscored")
        expect(unscored).to_have_attribute("aria-pressed", "true")
        expect(page.get_by_label("Trace cards").locator("article")).to_have_count(5)
        expect(page.get_by_text("Execution timeline")).to_be_visible()
        page.get_by_label("Trace totals").get_by_role("button", name="All traces").click()
        expect(page.get_by_label("Trace cards").locator("article")).to_have_count(6)
        page.screenshot(path="build/dashboard.png")
        sdk.run_assertion(
            trace["id"],
            [
                {"path": "steps.0.action", "op": "eq", "value": "Changed"},
                {"path": "steps.1.action", "op": "eq", "value": "Mismatch"},
            ],
        )
        page.locator("article button").filter(has_text="Timeline").first.click()
        expect(page).to_have_url(base + "/timeline/" + trace["id"])
        verdicts = page.get_by_role("list", name="Step verdicts")
        expect(verdicts.locator(".badge")).to_have_text(["pass", "fail", "unknown"])
        slider = page.get_by_label("Step timeline")
        expect(slider).to_have_value("2")
        detail = page.get_by_role("region", name="Selected step")
        expect(detail).to_contain_text("Mismatch")
        slider.press("ArrowRight")
        expect(slider).to_have_value("3")
        verdicts.get_by_role("button").first.click()
        expect(slider).to_have_value("1")
        with page.expect_download() as png:
            page.get_by_text("Export PNG").click()
        assert png.value.path().read_bytes().startswith(b"\x89PNG")
        for width in (768, 360):
            page.set_viewport_size({"width": width, "height": 820})
            expect(detail).to_be_visible()
            expect(page.locator("canvas")).to_have_count(0)

            slider = page.get_by_label("Step timeline")
            slider.press("Home")
            detail.dispatch_event(
                "touchstart",
                {"touches": [{"identifier": 1, "clientX": 240, "clientY": 50}]},
            )
            detail.dispatch_event(
                "touchend",
                {"changedTouches": [{"identifier": 1, "clientX": 40, "clientY": 50}]},
            )
            expect(slider).to_have_value("2")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("button", name="Back to dashboard").click()
        expect(page.get_by_text("Trace dashboard")).to_be_visible()
        long_trace = {
            **trace,
            "id": uuid4().hex,
            "steps": [{**trace["steps"][0], "id": str(i)} for i in range(11)],
        }
        sdk.upload_trace(long_trace)
        page.emulate_media(reduced_motion="reduce")
        page.set_viewport_size({"width": 1280, "height": 850})
        page.goto(base + "/timeline/" + long_trace["id"])
        expect(verdicts.locator("li")).to_have_count(10)
        expect(page.locator(".step-face")).to_have_css("animation-name", "none")
        page.get_by_role("button", name="Next steps").click()
        expect(verdicts.locator("li")).to_have_count(1)
        page.keyboard.press("Escape")
        expect(page.get_by_text("Trace dashboard")).to_be_visible()
        literal = "<script>alert(1)</script>"
        trace["id"] = uuid4().hex
        trace["steps"][0]["action"] = literal
        trace["steps"][1]["action"] = "cancel_order"
        sdk.upload_trace(trace)
        dialogs = []
        page.on(
            "dialog", lambda dialog: (dialogs.append(dialog.type), dialog.dismiss())
        )
        page.goto(base + "/trace/" + trace["id"])
        expect(page.locator("article").get_by_text(literal, exact=True)).to_be_visible()
        expect(page.get_by_text("Cancel order", exact=True).first).to_be_visible()
        assert sdk.get_trace(trace["id"])["steps"][1]["action"] == "cancel_order"
        assert not dialogs and not page.locator("main script").count()

        @sdk.tool(capture=CaptureProfile("review", ("approved", "signed")))
        def read_context():
            return {"approved": False, "signed": "private raw response"}

        @sdk.record("Research assistant")
        def research():
            sdk.record_usage(model="synthetic", input_tokens=2000, output_tokens=1000,
                             input_per_million=2, output_per_million=6)
            read_context()

        @sdk.record("Coordinator")
        def coordinate():
            read_context()
            research()

        sdk.upload_trace({
            "id": uuid4().hex, "name": "Partial measurement", "final_response": None,
            "steps": [{"id": "s", "agent_name": "Partial agent", "action": "call", "observation": "ok"}],
            "metadata": {"spans": [{"agent_name": "Partial agent", "partial_usage": True}]},
        })
        coordinate()
        recorded = sdk.list_my_traces(limit=1)["items"][0]
        assert recorded["name"] == "Coordinator"
        assert sdk.get_trace(recorded["id"])["metadata"]["agent_version"] == "review-2.0"
        assert "private raw response" not in json.dumps(sdk.get_trace(recorded["id"]))
        result = sdk.run_assertion(recorded["id"], [
            {"path":"steps.1.observation.signals.approved","op":"eq","value":False},
            {"path":"steps.1.observation.signals.signed","op":"missing"},
        ])
        assert [r["status"] for r in result["results"]] == ["pass", "unknown"]
        assert result["results"][1]["evidence"]["reason"] == "not_captured"
        page.goto(base + "/timeline/" + recorded["id"])
        calls = page.get_by_role("region", name="Agent calls")
        expect(calls.get_by_role("listitem")).to_have_count(4)
        expect(calls.get_by_text("Research assistant", exact=True)).to_be_visible()
        calls.get_by_role("button", name="Step 2", exact=True).click()
        expect(page.get_by_label("Selected step")).to_contain_text("Research assistant")
        coverage = page.get_by_role("region", name="Capture profile")
        expect(coverage).to_contain_text("approved · No")
        expect(coverage).to_contain_text("Not captured · signed")
        page.set_viewport_size({"width": 360, "height": 760})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_role("button", name="Back to dashboard").click()
        versions = page.get_by_label("Agent version", exact=True)
        versions.select_option("review-2.0")
        cards = page.get_by_label("Trace cards").locator("article")
        expect(cards).to_have_count(1)
        expect(cards.first).to_contain_text("Version review-2.0")
        versions.select_option("")
        expect(cards.first).to_be_visible()
        expect(cards.filter(has_text="Version review-2.0")).to_have_count(0)
        versions.select_option("*")
        panel = page.get_by_role("region", name="Usage and budgets")
        panel.locator("summary").click()
        expect(panel.get_by_role("table")).to_contain_text("Research assistant")
        expect(panel.locator("summary")).to_contain_text("Partial data")
        expect(panel.get_by_role("table").get_by_role("row").filter(has_text="Partial agent")).to_contain_text("Unknown")
        panel.get_by_label("Budget for").select_option("Research assistant")
        panel.get_by_label("Monthly USD").fill("0.01")
        panel.get_by_role("button", name="Save budget").click()
        expect(panel.locator("output")).to_contain_text("Budget reached")
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        panel.get_by_role("button", name="Remove budget").click()
        expect(panel.get_by_text("Budget removed")).to_be_visible()

        # SimpleSpanProcessor exports the tool before its parent, in separate requests.
        provider = TracerProvider()
        provider.add_span_processor(SimpleSpanProcessor(OTLPSpanExporter(**sdk.otlp_http_options())))
        tracer = provider.get_tracer("tracevouch.local")
        try:
            with tracer.start_as_current_span("invoke_agent", attributes={
                "gen_ai.operation.name": "invoke_agent", "gen_ai.agent.name": "Email assistant",
            }) as root:
                trace_id = format(root.get_span_context().trace_id, "032x")
                with tracer.start_as_current_span("execute_tool", attributes={
                    "gen_ai.operation.name": "execute_tool", "gen_ai.tool.name": "save_draft",
                }):
                    pass
        finally:
            provider.shutdown()
        exported = sdk.get_trace(trace_id)
        assert exported["steps"][0]["agent_name"] == "Email assistant"
        assert sdk.run_assertion(trace_id,[{"path":"steps.0.action","op":"eq","value":"save_draft"}])["verdict"]=="pass"
        page.goto(base+"/timeline/"+trace_id)
        expect(calls.get_by_role("listitem")).to_have_count(2)
        expect(calls.get_by_text("Save draft",exact=True)).to_be_visible()
        print("OpenTelemetry HTTP exporter, parent merge and timeline passed")
        check_report(browser, page, sdk, base)
        for index in range(21):
            sdk.upload_trace({
                "id": f"paging-{index}", "name": f"Paging sample {index}", "metadata":{"completed": True},
                "steps": [{"id":"s","agent_name":"A","action":"check","observation":"ok"}],
                "final_response": None,
            })
        page.goto(base + "/dashboard")
        cards = page.get_by_label("Trace cards").locator("article")
        expect(cards).to_have_count(20)
        sdk.upload_trace({
            "id": "live-insert", "name": "Live insert",
            "steps": [{"id":"s","agent_name":"Refresh agent","action":"read","observation":"ok"}],
            "metadata": {"spans":[{"agent_name":"Refresh agent","partial_usage":True}]},
            "final_response": None,
        })
        page.get_by_role("button", name="Next",exact=True).click()
        expect(cards.first).to_contain_text("Paging sample 0")
        page.get_by_role("button",name="Previous",exact=True).click()
        expect(cards.first).to_contain_text("Paging sample 20")
        # Both searches start on page one, so the cursor alone cannot distinguish them.
        page.get_by_label("Search traces").fill("paging-")
        expect(page.get_by_text("20 of 21 traces", exact=True)).to_be_attached()
        # Inspect the pending state in the same browser task, before the debounce.
        next_page = page.get_by_role("button", name="Next", exact=True)
        expect(next_page).to_be_enabled()
        assert next_page.evaluate("""button => {
            const input = document.querySelector('[aria-label="Search traces"]');
            Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set.call(input, 'paging-20');
            input.dispatchEvent(new Event('input', { bubbles: true }));
            return Promise.resolve().then(() => button.disabled);
        }""")
        expect(cards).to_have_count(1)
        expect(cards.first).to_contain_text("Paging sample 20")
        # A failed search must not leave the previous match available for action.
        page.route("**/api/dashboard/traces?*q=offline-check*", lambda route: route.fulfill(
            status=503, json={"detail": "Search temporarily unavailable"}
        ))
        page.get_by_label("Search traces").fill("offline-check")
        alert = page.get_by_label("Trace cards").get_by_role("alert")
        expect(alert).to_be_visible()
        expect(cards).to_have_count(0)
        page.get_by_label("Search traces").fill("")
        expect(alert).to_have_count(0)
        expect(cards.first).to_contain_text("Paging sample 20")
        panel.locator("summary").click()
        expect(panel.get_by_role("table")).not_to_contain_text("Refresh agent")
        page.get_by_role("button",name="Refresh",exact=True).click()
        expect(panel.get_by_role("table")).to_contain_text("Refresh agent")
        expect(cards.first).to_contain_text("Live insert")
        # Retrying the same preview must clear the stale error after success.
        page.route("**/api/traces/by-id/live-insert?*", lambda route: route.fulfill(
            status=503, json={"detail": "Preview temporarily unavailable"}
        ), times=1)
        refresh = page.get_by_role("button", name="Refresh", exact=True)
        refresh.click()
        preview_error = page.get_by_text("Preview temporarily unavailable", exact=False)
        expect(preview_error).to_be_visible()
        refresh.click()
        expect(preview_error).to_have_count(0)
        expect(page.get_by_text("Execution timeline")).to_be_visible()
        print("Live pagination, cross-page search, preview retry and usage refresh passed")
        page.goto(base + "/diff")
        expect(page.get_by_label("Baseline")).to_have_value("paging-19")
        expect(page.get_by_label("Candidate")).to_have_value("paging-20")
        page.get_by_label("Candidate").select_option("live-insert")
        expect(page.get_by_text("These traces start", exact=False)).to_be_visible()
        rule = {"path":"steps.*.action", "op":"forbidden_action", "value":"send_email"}
        sdk.run_assertion("paging-20", [rule])
        page.goto(base + "/trace/paging-20")
        expect(page.get_by_text("No calls found across 1 step.", exact=True)).to_be_visible()
        sdk.run_assertion("paging-20", [{**rule, "value":"check"}])
        page.reload()
        expect(page.get_by_text("Called at step 1.", exact=True)).to_be_visible()
        sdk.upload_trace({"id":"numbered","name":"Numeric IDs","final_response":"ok",
            "steps":[{"id":str(i),"agent_name":"A","action":"read","observation":"ok"} for i in (1,2)]})
        sdk.run_assertion("numbered", [
            {"path":"steps.1.action","op":"eq","value":"other"},
            {"step_id":"2","path":"action","op":"eq","value":"write"}])
        page.goto(base + "/timeline/numbered")
        expect(page.locator(".rule-pair")).to_have_count(2)
        page.get_by_role("button",name="Previous step").click()
        expect(page.locator(".rule-pair")).to_have_count(0)
        # Start with a whole page of distinct agents. Older traces introduce a match.
        for i in range(20):
            sdk.upload_trace({"id":f"unique-{i}","name":f"Unique {i}","final_response":"ok",
                "steps":[{"id":"1","agent_name":f"Distinct {i}","action":"read","observation":"ok"}]})
        page.goto(base + "/diff")
        expect(page.get_by_label("Baseline")).to_have_value("unique-18")
        page.get_by_role("button",name="Compare",exact=True).click()
        expect(page.locator("section output")).to_be_visible()
        page.get_by_role("button",name="Load older traces").click()
        expect(page.get_by_label("Candidate").locator('option[value="numbered"]')).to_have_count(1)
        expect(page.get_by_label("Baseline")).to_have_value("unique-18")
        expect(page.get_by_label("Candidate")).to_have_value("unique-19")
        expect(page.locator("section output")).to_be_visible()
        fixtures = [{"name": f"Cursor {i}", "steps": [{
            "id":"s","agent_name":"QA","action":"read",
            "observation":"ok","expected_verdict":"pass",
        }]} for i in range(101)]
        imported = sdk._request("POST", "/scenarios/import", json=fixtures)
        assert len(imported["created"]) == 101
        expected = sdk.list_scenarios()
        page.goto(base + "/scenarios")
        expect(page.locator(".saved-case")).to_have_count(len(expected), timeout=15000)
        expect(page.get_by_role("checkbox", name="Cursor 0", exact=True)).to_have_count(1)
        print("Scenario editor loaded multiple cursor pages")

        page.goto(base + "/import")
        for attempt in range(2):
            page.get_by_role("button", name="Use sample JSON").click()
            page.get_by_role("button", name="Validate", exact=True).click()
            page.get_by_role("button", name="Save validated trace").click()
            if attempt == 0:
                expect(page.locator("output")).to_have_text("Saved")
                original = sdk.get_trace("email-sent")
                page.get_by_role("button", name="Import another trace").click()
            else:
                expect(page.get_by_role("alert")).to_contain_text("already saved")
                save_copy = page.get_by_role("button", name="Import as new trace")
                page.route("**/api/traces/validate", lambda route: route.fulfill(
                    json={"valid": False, "errors": ["Trace exceeds 100 KiB"], "redacted": {}}
                ), times=1)
                save_copy.click()
                expect(page.get_by_role("alert")).to_contain_text("100 KiB")
                expect(page.locator(".import-meta code")).to_have_text("email-sent")
                expect(page.locator("output")).to_contain_text("Not saved")
                save_copy.click()
                expect(page.locator("output")).to_have_text("Saved")
                copy_id = page.locator(".import-meta code").inner_text()
                assert copy_id != "email-sent" and len(copy_id) <= len("email-sent")
                assert sdk.get_trace(copy_id)["steps"] == original["steps"]
                assert sdk.get_trace("email-sent") == original
                print("Duplicate import preserved the original and saved a separate copy")
        page.get_by_role("button", name="Log out").click()
        expect(page).to_have_url(base + "/login", timeout=30_000)
        assert page.evaluate("""["jwt", "apiKey", "tracevouch.guide"].every(
            k => sessionStorage.getItem(k) === null)""")
        sdk.logout()
        assert not errors, errors
        # Synthetic page with the live API policy. No third-party scripts.
        health = "http://127.0.0.1:8000/health"
        policy = page.request.get(health).headers["content-security-policy"]
        page.route(
            health,
            lambda route: route.fulfill(
                headers={"Content-Security-Policy": policy},
                content_type="text/html",
                body="<script>window.executed = true</script>",
            ),
        )
        with page.expect_response("**/csp-report") as reported:
            page.goto(health)
        assert reported.value.status == 204
        assert page.evaluate("window.executed === undefined")
        browser.close()


if __name__ == "__main__":
    main()
