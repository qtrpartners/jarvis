"""Local native Firefox launch control; no remote service or credentials."""

import argparse
import json
from pathlib import Path

from playwright.sync_api import Error, sync_playwright


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--directory", type=Path, required=True)
    parser.add_argument("--expect-missing", action="store_true")
    args = parser.parse_args()
    result = {"expected_missing_executable": args.expect_missing}
    with sync_playwright() as runtime:
        profile = args.directory / "profile"
        context = None
        try:
            context = runtime.firefox.launch_persistent_context(
                str(profile), headless=True, proxy={"server": "http://127.0.0.1:9"}
            )
            if args.expect_missing:
                raise AssertionError("ExpectedMissingExecutable")
            browser = context.browser
            assert browser is not None and browser.version == "146.0.1"
            page = context.new_page()
            page.set_content("<p id='ready'>native launch control</p>")
            assert page.locator("#ready").inner_text() == "native launch control"
            result.update(
                launched=True,
                browser_version=browser.version,
                local_DOM_check=True,
                remote_navigation=False,
            )
        except Error as error:
            if not args.expect_missing:
                raise
            assert "Executable doesn't exist" in str(error)
            result.update(launched=False, missing_executable_confirmed=True)
        finally:
            if context is not None:
                context.close()
            result["browser_context_closed"] = True
    print(json.dumps(result))


if __name__ == "__main__":
    main()
