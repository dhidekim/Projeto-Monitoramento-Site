from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
import asyncio
import subprocess
import sys
import threading
from typing import Any
import re
import time
import unicodedata

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


DEFAULT_TIMEOUT_SECONDS = 20
REQUEST_RETRIES = 2
RETRY_BACKOFF_BASE_SECONDS = 1.0
BLOCK_INDICATORS = (
    "captcha",
    "you are a bot",
    "request unblock",
    "malicious behavior",
    "incapsula",
    "cloudflare",
)
PLAYWRIGHT_SUPPORTED = not (sys.platform == "win32" and sys.version_info >= (3, 14))

if sys.platform == "win32":
    try:
        asyncio.set_event_loop_policy(asyncio.WindowsProactorEventLoopPolicy())
    except Exception:
        pass


@dataclass(slots=True)
class PageConfig:
    name: str
    url: str
    expected_text: str
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS


@dataclass(slots=True)
class MonitorResult:
    name: str
    url: str
    expected_text: str
    checked_at: datetime
    status_code: int | None
    ok: bool
    html_ok: bool
    text_found: bool
    screenshot_path: str | None
    message: str
    response_time_ms: int | None
    site_ok: bool
    screenshot_ok: bool
    status_level: str


def _slugify(value: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower())
    return normalized.strip("-") or "página"


def check_page(page: PageConfig, screenshot_dir: Path) -> MonitorResult:
    checked_at = datetime.now()
    status_code: int | None = None
    html_ok = False
    text_found = False
    response_time_ms: int | None = None
    screenshot_path: str | None = None
    site_issues: list[str] = []
    screenshot_issues: list[str] = []

    blocked_by_protection = False

    try:
        response = request_with_retry(page.url, page.timeout_seconds)
        status_code = response.status_code
        response_time_ms = int(response.elapsed.total_seconds() * 1000)

        if response.status_code != 200:
            site_issues.append(f"Status HTTP inesperado: {response.status_code}")

        content_type = response.headers.get("Content-Type", "")
        soup = BeautifulSoup(response.text, "html.parser")
        has_html_structure = bool(soup.find("html") or soup.find("body"))
        html_ok = "html" in content_type.lower() and has_html_structure
        if not html_ok:
            site_issues.append("HTML não parece válido ou não foi entregue como text/html")

        page_text = soup.get_text(" ", strip=True)
        raw_html = response.text
        blocked_by_protection = is_bot_block_page(page_text)
        text_found = contains_expected_text(page.expected_text, page_text, raw_html)

    except requests.RequestException as exc:
        site_issues.append(f"Falha na requisição: {exc}")

    # Fallback para sites com conteúdo renderizado via JavaScript.
    if not text_found:
        rendered_text, rendered_error = fetch_rendered_text(
            url=page.url,
            timeout_seconds=page.timeout_seconds,
        )
        if rendered_error is None and rendered_text is not None:
            blocked_by_protection = blocked_by_protection or is_bot_block_page(rendered_text)
            text_found = contains_expected_text(page.expected_text, rendered_text)

    if blocked_by_protection:
        site_issues.append("Acesso bloqueado por proteção anti-bot/CAPTCHA")

    if not text_found and not blocked_by_protection:
        site_issues.append(f'Texto esperado não encontrado: "{page.expected_text}"')

    screenshot_error = capture_screenshot(
        url=page.url,
        output_path=screenshot_dir / f"{_slugify(page.name)}.png",
        timeout_seconds=page.timeout_seconds,
    )
    if screenshot_error is None:
        screenshot_path = str((screenshot_dir / f"{_slugify(page.name)}.png").resolve())
    else:
        screenshot_issues.append(f"Screenshot indisponível: {screenshot_error}")

    site_ok = not site_issues
    screenshot_ok = not screenshot_issues

    if site_ok and screenshot_ok:
        status_level = "OK"
    elif site_ok and not screenshot_ok:
        status_level = "DEGRADADO"
    else:
        status_level = "ERRO"

    issues = site_issues + screenshot_issues
    ok = status_level == "OK"
    message = "OK" if status_level == "OK" else " | ".join(issues)

    return MonitorResult(
        name=page.name,
        url=page.url,
        expected_text=page.expected_text,
        checked_at=checked_at,
        status_code=status_code,
        ok=ok,
        html_ok=html_ok,
        text_found=text_found,
        screenshot_path=screenshot_path,
        message=message,
        response_time_ms=response_time_ms,
        site_ok=site_ok,
        screenshot_ok=screenshot_ok,
        status_level=status_level,
    )


def capture_screenshot(url: str, output_path: Path, timeout_seconds: int) -> str | None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if not PLAYWRIGHT_SUPPORTED:
        return "Screenshot desativado: Playwright instável em Windows com Python 3.14+."

    if _should_use_playwright_subprocess():
        return capture_screenshot_with_subprocess(url, output_path, timeout_seconds)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1024})
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_seconds * 1000)
            page.wait_for_timeout(2500)
            page.screenshot(path=str(output_path), full_page=False)
            browser.close()
        return None
    except (PlaywrightTimeoutError, PlaywrightError, NotImplementedError) as exc:
        return str(exc)
    except Exception as exc:
        return str(exc)


def fetch_rendered_text(url: str, timeout_seconds: int) -> tuple[str | None, str | None]:
    if not PLAYWRIGHT_SUPPORTED:
        return None, "Renderização JS desativada: Playwright instável em Windows com Python 3.14+."

    if _should_use_playwright_subprocess():
        return None, "Renderização JS desativada em thread Streamlit no Windows."

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1366, "height": 768})
            page.goto(url, wait_until="domcontentloaded", timeout=timeout_seconds * 1000)
            page.wait_for_timeout(2000)
            rendered_text = page.inner_text("body")
            browser.close()
            return rendered_text, None
    except (PlaywrightTimeoutError, PlaywrightError, NotImplementedError) as exc:
        return None, str(exc)
    except Exception as exc:
        return None, str(exc)


def is_bot_block_page(text: str) -> bool:
    lowered = text.lower()
    return any(indicator in lowered for indicator in BLOCK_INDICATORS)


def normalize_for_match(text: str) -> str:
    no_accents = "".join(
        char
        for char in unicodedata.normalize("NFKD", text)
        if not unicodedata.combining(char)
    )
    lowered = no_accents.casefold()
    return re.sub(r"\s+", " ", lowered).strip()


def contains_expected_text(expected_text: str, *haystacks: str) -> bool:
    expected_normalized = normalize_for_match(expected_text)
    if not expected_normalized:
        return False

    for haystack in haystacks:
        if expected_normalized in normalize_for_match(haystack):
            return True

    return False


def load_page_configs(raw_items: list[dict[str, Any]]) -> tuple[list[PageConfig], list[str]]:
    configs: list[PageConfig] = []
    errors: list[str] = []

    for index, item in enumerate(raw_items, start=1):
        if not isinstance(item, dict):
            errors.append(f"Item {index}: deve ser um objeto JSON.")
            continue

        name = str(item.get("name", "")).strip()
        url = str(item.get("url", "")).strip()
        expected_text = str(item.get("expected_text", "")).strip()

        timeout_raw = item.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS)
        try:
            timeout_seconds = int(timeout_raw)
            if timeout_seconds <= 0:
                raise ValueError()
        except (TypeError, ValueError):
            errors.append(
                f"Item {index} ({name or 'sem nome'}): timeout_seconds inválido."
            )
            continue

        if not name or not url or not expected_text:
            errors.append(
                f"Item {index}: campos obrigatórios ausentes (name, url, expected_text)."
            )
            continue

        configs.append(
            PageConfig(
                name=name,
                url=url,
                expected_text=expected_text,
                timeout_seconds=timeout_seconds,
            )
        )

    return configs, errors


def build_runtime_error_result(page: PageConfig, message: str) -> MonitorResult:
    return MonitorResult(
        name=page.name,
        url=page.url,
        expected_text=page.expected_text,
        checked_at=datetime.now(),
        status_code=None,
        ok=False,
        html_ok=False,
        text_found=False,
        screenshot_path=None,
        message=message,
        response_time_ms=None,
        site_ok=False,
        screenshot_ok=False,
        status_level="ERRO",
    )


def request_with_retry(url: str, timeout_seconds: int) -> requests.Response:
    last_exception: requests.RequestException | None = None

    for attempt in range(REQUEST_RETRIES + 1):
        try:
            return requests.get(
                url,
                timeout=timeout_seconds,
                headers={
                    "User-Agent": "SiteMonitor/1.0 (+https://localhost)",
                },
            )
        except requests.RequestException as exc:
            last_exception = exc
            if attempt < REQUEST_RETRIES:
                backoff_seconds = RETRY_BACKOFF_BASE_SECONDS * (2 ** attempt)
                time.sleep(backoff_seconds)

    if last_exception is None:
        raise requests.RequestException("Falha desconhecida na requisição")

    raise requests.RequestException(
        f"Falha após {REQUEST_RETRIES + 1} tentativas: {last_exception}"
    ) from last_exception


def _should_use_playwright_subprocess() -> bool:
    return sys.platform == "win32" and threading.current_thread() is not threading.main_thread()


def capture_screenshot_with_subprocess(
    url: str,
    output_path: Path,
    timeout_seconds: int,
) -> str | None:
    script = "\n".join(
        [
            "from playwright.sync_api import sync_playwright",
            "import sys",
            "url, path, timeout = sys.argv[1], sys.argv[2], int(sys.argv[3])",
            "with sync_playwright() as p:",
            "    browser = p.chromium.launch(headless=True)",
            "    page = browser.new_page(viewport={'width': 1440, 'height': 1024})",
            "    page.goto(url, wait_until='domcontentloaded', timeout=timeout * 1000)",
            "    page.wait_for_timeout(2500)",
            "    page.screenshot(path=path, full_page=False)",
            "    browser.close()",
        ]
    )

    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            url,
            str(output_path),
            str(timeout_seconds),
        ],
        capture_output=True,
        text=True,
        timeout=max(timeout_seconds + 10, 30),
    )

    if completed.returncode == 0:
        return None

    error_output = (completed.stderr or completed.stdout or "Erro desconhecido").strip()
    return f"Falha no subprocesso de screenshot: {error_output}"