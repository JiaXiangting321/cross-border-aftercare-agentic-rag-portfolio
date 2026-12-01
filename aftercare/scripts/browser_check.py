"""Capture the actual authenticated Onyx UI using a local Chromium browser."""

import argparse
import json
import os
import re
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--label", default="original")
    parser.add_argument("--path", default="/app")
    parser.add_argument("--run")
    args = parser.parse_args()
    destination = ROOT / "artifacts/screenshots"
    destination.mkdir(parents=True, exist_ok=True)
    base = os.environ.get("AFTERCARE_URL", "http://127.0.0.1:13820")
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
        context = browser.new_context(
            viewport={"width": 1440, "height": 900},
            locale="zh-CN",
            device_scale_factor=2,
            color_scheme="light",
        )
        result = context.request.post(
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
        if result.status != 204 and result.status != 200:
            raise RuntimeError(f"Browser login failed: {result.status}")
        page = context.new_page()
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.goto(base + args.path, wait_until="networkidle", timeout=90000)
        page.add_style_tag(content="nextjs-portal { display:none !important }")
        dismiss = page.get_by_role(
            "button", name=re.compile("^(Dismiss|关闭)$"), exact=True
        )
        if dismiss.count():
            dismiss.last.click()
        if args.run:
            page.get_by_text(args.run, exact=True).scroll_into_view_if_needed()
        page.screenshot(path=str(destination / f"{args.label}.png"), full_page=False)
        result = {
            "url": page.url,
            "title": page.title(),
            "text": page.locator("body").inner_text(),
            "page_errors": errors,
        }
        (destination / f"{args.label}.json").write_text(
            json.dumps(result, ensure_ascii=False, indent=2)
        )
        print(json.dumps(result, ensure_ascii=False)[:2500])
        browser.close()


if __name__ == "__main__":
    main()
