#!/usr/bin/env python3
"""Real Chromium end-to-end test for the browser demo (requires Playwright)."""

from __future__ import annotations

import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]


def http_request(port: int, method: str, path: str) -> tuple[int, dict[str, str], bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    connection.request(method, path)
    response = connection.getresponse()
    body = response.read()
    headers = {key.lower(): value for key, value in response.getheaders()}
    status = response.status
    connection.close()
    return status, headers, body


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def main() -> None:
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    env = os.environ.copy()
    env.update({"PORT": str(port), "HOST": "0.0.0.0"})
    payload = (
        "MCMX browser E2E: mixed context and WebAssembly.\n"
        "Unicode: Смешанный контекст, λ, 测试.\n"
    ).encode("utf-8") * 100
    filename = "browser-λ-测试.txt"

    with tempfile.TemporaryDirectory(prefix="mcmx-browser-e2e-") as temporary:
        temp = Path(temporary)
        source = temp / filename
        expected_archive = temp / "expected.mcmx"
        source.write_bytes(payload)
        subprocess.run(
            ["node", "node/cli.js", "-z0", str(source), str(expected_archive)],
            cwd=ROOT,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=120,
        )
        expected = expected_archive.read_bytes()
        server_log = (temp / "server.log").open("wb")
        server = subprocess.Popen(
            ["node", "scripts/serve.js"],
            cwd=ROOT,
            env=env,
            stdout=server_log,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15
            while True:
                if server.poll() is not None:
                    raise RuntimeError("Demo server exited before becoming ready")
                try:
                    if http_request(port, "GET", "/web/")[0] == 200:
                        break
                except OSError:
                    pass
                if time.monotonic() >= deadline:
                    raise RuntimeError("Demo server readiness timeout")
                time.sleep(0.1)

            assert http_request(port, "GET", "/package.json")[0] == 404
            assert http_request(port, "GET", "/..%2f..%2fetc%2fpasswd")[0] == 404
            method_status, method_headers, _ = http_request(port, "POST", "/web/")
            assert method_status == 405 and method_headers.get("allow") == "GET, HEAD"
            head_status, head_headers, head_body = http_request(port, "HEAD", "/dist/mcmx.wasm")
            assert head_status == 200 and head_body == b""
            assert head_headers.get("content-type") == "application/wasm"
            assert head_headers.get("x-content-type-options") == "nosniff"

            page_errors: list[str] = []
            console_errors: list[str] = []
            failed_requests: list[str] = []
            request_urls: list[str] = []
            wasm_responses: list[tuple[int, str]] = []
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch(headless=True, args=["--no-sandbox"])
                context = browser.new_context(accept_downloads=True)
                page = context.new_page()
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                page.on(
                    "console",
                    lambda message: console_errors.append(message.text)
                    if message.type == "error"
                    else None,
                )
                page.on(
                    "requestfailed",
                    lambda request: failed_requests.append(
                        f"{request.url}: {request.failure}",
                    ),
                )
                page.on("request", lambda request: request_urls.append(request.url))
                page.on(
                    "response",
                    lambda response: wasm_responses.append(
                        (response.status, response.headers.get("content-type", "")),
                    )
                    if response.url.endswith("/dist/mcmx.wasm")
                    else None,
                )

                page.goto(f"{base}/web/", wait_until="networkidle", timeout=120_000)
                page.wait_for_function(
                    "document.getElementById('status').textContent.includes('WASM готов')",
                    timeout=120_000,
                )
                assert page.locator("#run").is_enabled() is False
                assert wasm_responses and wasm_responses[0][0] == 200
                assert wasm_responses[0][1].startswith("application/wasm")

                def choose(name: str, data: bytes) -> None:
                    page.locator("#file-input").set_input_files(
                        {"name": name, "mimeType": "application/octet-stream", "buffer": data},
                    )

                def run_and_wait(success: str) -> None:
                    page.locator("#run").click()
                    page.wait_for_function(
                        "text => document.getElementById('status').textContent.includes(text)",
                        arg=success,
                        timeout=120_000,
                    )
                    page.locator("#result").wait_for(state="visible")

                def download() -> tuple[str, bytes]:
                    with page.expect_download(timeout=30_000) as information:
                        page.locator("#download").click()
                    item = information.value
                    path = item.path()
                    assert path is not None
                    return item.suggested_filename, Path(path).read_bytes()

                choose(filename, payload)
                page.locator("#level").select_option("z")
                page.locator("#memory").select_option("0")
                run_and_wait("Архив создан")
                archive_name, archive = download()
                assert archive_name == filename + ".mcmx"
                assert archive == expected, "Browser and Node archives differ"

                page.locator("#mode-decompress").click()
                choose("browser-roundtrip.mcmx", archive)
                run_and_wait("Файл восстановлен")
                restored_name, restored = download()
                assert restored_name == filename
                assert restored == payload

                choose("broken.mcmx", b"not an mcmx archive")
                page.locator("#run").click()
                page.wait_for_function(
                    "document.getElementById('status').classList.contains('error')",
                    timeout=30_000,
                )
                assert "Not an MCMX archive" in page.locator("#status").text_content()
                assert page.locator("#result").is_hidden()
                assert page.locator("#run").is_enabled()

                # The same module must remain usable after a handled error.
                choose("browser-after-error.mcmx", archive)
                run_and_wait("Файл восстановлен")
                _, restored_after_error = download()
                assert restored_after_error == payload

                assert not page_errors, page_errors
                assert not console_errors, console_errors
                assert not failed_requests, failed_requests
                assert all(
                    url.startswith(base) or url.startswith(("blob:", "data:"))
                    for url in request_urls
                ), request_urls
                version = browser.version
                context.close()
                browser.close()

            print(
                json.dumps(
                    {
                        "result": "PASS",
                        "browser": f"Chromium {version}",
                        "inputBytes": len(payload),
                        "archiveBytes": len(archive),
                        "checks": [
                            "WASM load and MIME",
                            "browser compression equals Node archive",
                            "download and exact decompression",
                            "Unicode filename",
                            "malformed-input error and recovery",
                            "public-file allowlist and GET/HEAD-only server",
                            "no browser page/console/request errors",
                        ],
                    },
                    ensure_ascii=False,
                    indent=2,
                ),
            )
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=10)
            server_log.close()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Browser E2E failed: {error}", file=sys.stderr)
        raise
