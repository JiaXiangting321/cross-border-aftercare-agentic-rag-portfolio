"""Verify the adaptive Agent in the native UI, including reload and sources."""

import argparse
import os
import re
from urllib.parse import parse_qsl, urlencode, urlsplit

from client import ROOT, save_json
from playwright.sync_api import sync_playwright

MESSAGE = "日本站自营台灯2026-10-12付款、2026-11-01签收，2026-12-01申请无理由退货，未使用且配件齐全，是否在常规退货窗口？请计算日期差。"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--agent-id", type=int, default=6)
    parser.add_argument("--label", required=True)
    parser.add_argument("--default-entry", action="store_true")
    parser.add_argument("--evaluation-run")
    args = parser.parse_args()
    if not args.label.replace("-", "").replace("_", "").isalnum():
        raise ValueError("Invalid label")
    destination = ROOT / "artifacts/screenshots" / args.label
    destination.mkdir(parents=True, exist_ok=False)
    base = os.environ.get("AFTERCARE_URL", "http://127.0.0.1:13820")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            device_scale_factor=2,
            locale="zh-CN",
            color_scheme="light",
        )
        login = context.request.post(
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
        if not login.ok:
            raise RuntimeError(f"Login failed: {login.status}")
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        query = urlencode(
            {
                "agentId": args.agent_id,
            }
        )
        entry = base + "/app" if args.default_entry else base + "/app?" + query
        page.goto(entry, wait_until="networkidle", timeout=90000)
        agent = context.request.get(base + f"/api/persona/{args.agent_id}").json()
        heading = "跨境电商售后知识助手" if args.agent_id == 0 else agent["name"]
        page.get_by_text(heading, exact=True).last.wait_for()
        composer = page.locator('[contenteditable="true"],textarea').last
        composer.fill(MESSAGE)
        with page.expect_response(
            lambda response: "/chat/send-chat-message" in response.url, timeout=180000
        ) as pending:
            composer.press("Enter")
        response = pending.value
        request_payload = response.request.post_data_json
        response_body = response.body()
        toolbar = page.get_by_test_id("AgentMessage/toolbar").last
        toolbar.wait_for(timeout=180000)
        steps = page.get_by_text(re.compile(r"^\d+ 个步骤$"))
        if steps.count():
            steps.last.click()
        page.add_style_tag(content="nextjs-portal { display:none !important }")
        page.screenshot(path=str(destination / "answer.png"))
        text = page.locator("body").inner_text()
        source = toolbar.get_by_text("来源", exact=False)
        source_opened = bool(source.count())
        if source.count():
            source.click()
            page.screenshot(path=str(destination / "sources.png"))
        chat_url = page.url
        page.reload(wait_until="networkidle")
        page.get_by_test_id("AgentMessage/toolbar").last.wait_for(timeout=30000)
        steps = page.get_by_text(re.compile(r"^\d+ 个步骤$"))
        if steps.count():
            steps.last.click()
        restored = page.locator("body").inner_text()
        session_id = dict(parse_qsl(urlsplit(page.url).query)).get("chatId")
        saved_session = context.request.get(
            base + "/api/chat/get-chat-session/" + str(session_id)
        ).json()
        page.screenshot(path=str(destination / "restored.png"))
        evaluation_visible = None
        if args.evaluation_run:
            page.goto(
                base + "/admin/aftercare-evaluation",
                wait_until="networkidle",
                timeout=90000,
            )
            page.get_by_text(args.evaluation_run, exact=False).first.wait_for(
                timeout=30000
            )
            evaluation_visible = (
                args.evaluation_run in page.locator("body").inner_text()
            )
            page.screenshot(path=str(destination / "evaluation.png"))
        report = {
            "agent_id": args.agent_id,
            "default_entry": args.default_entry,
            "chat_url": chat_url,
            "chat_http_status": response.status,
            "response_body_bytes": len(response_body),
            "evaluation_run_visible": evaluation_visible,
            "requested_model": request_payload.get("llm_override"),
            "agent_model_configuration_id": agent["default_model_configuration_id"],
            "saved_persona_id": saved_session.get("persona_id"),
            "page_errors": errors,
            "text": text,
            "restored_text": restored,
            "date_tool_visible": "售后日期计算" in text,
            "date_tool_restored": "售后日期计算" in restored,
            "source_sidebar_opened": source_opened,
            "conversation_restored": "2026-12-01" in restored,
            "method": "Agent-driven native browser check, not human review",
        }
        save_json(
            ROOT / "artifacts/verification" / f"browser-{args.label}.json", report
        )
        if (
            response.status != 200
            or saved_session.get("persona_id") != args.agent_id
            or errors
            or (args.evaluation_run is not None and not evaluation_visible)
            or not report["conversation_restored"]
            or not report["date_tool_visible"]
            or not report["date_tool_restored"]
            or not source_opened
        ):
            raise AssertionError(
                "Native Agentic UI checks failed; inspect saved screenshots and report"
            )
        print(
            {
                key: value
                for key, value in report.items()
                if key not in ("text", "restored_text")
            }
        )
        context.close()
        browser.close()


if __name__ == "__main__":
    main()
