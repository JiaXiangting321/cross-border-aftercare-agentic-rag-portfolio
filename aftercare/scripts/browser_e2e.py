"""Drive the real homepage, a streaming answer, sources, and evaluation page."""

import argparse
import json
import os
import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from client import ROOT, save_json
from playwright.sync_api import sync_playwright


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label")
    parser.add_argument("--agent-id", type=int)
    parser.add_argument("--evaluation-run", default="acceptance-final-test")
    args = parser.parse_args()
    if args.label and not args.label.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid screenshot label")
    base = os.environ.get("AFTERCARE_URL", "http://127.0.0.1:13820")
    destination = ROOT / "artifacts/screenshots"
    if args.label:
        destination = destination / args.label
    destination.mkdir(parents=True, exist_ok=True)
    video_dir = ROOT / "artifacts/demo"
    if args.label:
        video_dir = video_dir / args.label
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            device_scale_factor=2,
            color_scheme="light",
            locale="zh-CN",
            record_video_dir=str(video_dir),
            record_video_size={"width": 1440, "height": 900},
        )
        response = context.request.post(
            base + "/api/auth/login",
            form={
                "username": os.environ.get(
                    "AFTERCARE_ADMIN_EMAIL", "admin_user@example.com"
                ),
                "password": os.environ.get(
                    "AFTERCARE_ADMIN_PASSWORD", "TestPassword123!"
                ),
            },
        )
        if response.status not in (200, 204):
            raise RuntimeError(f"Login failed: {response.status}")
        # This is an isolated demonstration account, configured through the native API.
        response = context.request.patch(
            base + "/api/user/personalization", data={"name": "售后演示客服"}
        )
        if not response.ok:
            raise RuntimeError(f"Personalization failed: {response.status}")
        page = context.new_page()
        chat_requests: list[str] = []
        page.on(
            "request",
            lambda request: (
                chat_requests.append(request.url)
                if "/api/chat/" in request.url
                else None
            ),
        )
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base + "/app", wait_until="networkidle", timeout=90000)
        page.add_style_tag(content="nextjs-portal { display:none !important }")
        dismiss = page.get_by_role(
            "button", name=re.compile("^(Dismiss|关闭)$"), exact=True
        )
        if dismiss.count():
            dismiss.last.click()
        page.get_by_text("40篇模拟资料", exact=False).wait_for()
        page.screenshot(path=str(destination / "home.png"))
        link = (
            page.locator('a[href*="firstMessage"]')
            .filter(has_text="日本站质量问题")
            .first
        )
        try:
            with page.expect_response(
                lambda result: "/chat/send-chat-message" in result.url, timeout=120000
            ) as answer_response:
                if args.agent_id is None:
                    link.click()
                else:
                    href = link.get_attribute("href")
                    if href is None:
                        raise ValueError("Example link missing")
                    parameters = dict(parse_qsl(urlsplit(href).query))
                    parameters["agentId"] = str(args.agent_id)
                    page.goto(base + "/app?" + urlencode(parameters))
        except Exception:
            page.screenshot(path=str(destination / "browser-failure.png"))
            save_json(
                ROOT / "artifacts/verification/browser-failure.json",
                {
                    "url": page.url,
                    "text": page.locator("body").inner_text(),
                    "chat_requests": chat_requests,
                },
            )
            raise
        response = answer_response.value
        response.finished()
        if response.status != 200:
            raise RuntimeError(f"Chat HTTP failed: {response.status}")
        toolbar = page.get_by_test_id("AgentMessage/toolbar").last
        toolbar.get_by_role("button", name="来源", exact=False).wait_for(timeout=120000)
        page.screenshot(path=str(destination / "answer.png"))
        toolbar.get_by_role("button", name="来源", exact=False).click()
        page.get_by_text(re.compile("JP-RET-V2")).last.wait_for(timeout=30000)
        page.screenshot(path=str(destination / "sources.png"))
        chat_url = page.url
        chat_text = page.locator("body").inner_text()
        page.reload(wait_until="networkidle")
        page.get_by_test_id("AgentMessage/toolbar").last.wait_for(timeout=30000)
        reloaded_text = page.locator("body").inner_text()
        if "质量问题" not in reloaded_text:
            raise AssertionError("Saved conversation disappeared on reload")
        page.goto(
            base + "/admin/aftercare-evaluation",
            wait_until="networkidle",
            timeout=90000,
        )
        page.get_by_text("acceptance-baseline-test", exact=False).wait_for(
            timeout=30000
        )
        page.get_by_text(args.evaluation_run, exact=False).wait_for(timeout=30000)
        page.screenshot(path=str(destination / "evaluation.png"))
        evaluation_text = page.locator("body").inner_text()
        save_json(
            ROOT
            / (
                f"artifacts/verification/browser-e2e-{args.label}.json"
                if args.label
                else "artifacts/verification/browser-e2e.json"
            ),
            {
                "chat_url": chat_url,
                "chat_http_status": response.status,
                "chat_text": chat_text,
                "conversation_reloaded": True,
                "evaluation_text": evaluation_text,
                "page_errors": errors,
                "method": "Agent-driven Playwright, not human review",
            },
        )
        if errors:
            raise AssertionError(f"Browser page errors: {errors}")
        video = page.video
        context.close()
        if video is not None:
            video.save_as(str(video_dir / "aftercare-demo.webm"))
        browser.close()
        print(
            json.dumps(
                {"chat_url": chat_url, "page_errors": errors, "screenshots": 4},
                ensure_ascii=False,
            )
        )


if __name__ == "__main__":
    main()
