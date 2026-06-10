from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any
import re

import requests
from bs4 import BeautifulSoup
from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError
from playwright.sync_api import sync_playwright


DEFAULT_TIMEOUT_SECONDS = 20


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


def _slugify(value: str) -> str:
    normalized = re.sub(r"[^a-zA-Z0-9]+", "-", value.strip().lower())
    return normalized.strip("-") or "pagina"


def check_page(page: PageConfig, screenshot_dir: Path) -> MonitorResult:
    checked_at = datetime.now()
    status_code: int | None = None
    html_ok = False
    text_found = False
    response_time_ms: int | None = None
    screenshot_path: str | None = None
    issues: list[str] = []

    try:
        response = requests.get(
            page.url,
            timeout=page.timeout_seconds,
            headers={
                "User-Agent": "SiteMonitor/1.0 (+https://localhost)",
            },
        )
        status_code = response.status_code
        response_time_ms = int(response.elapsed.total_seconds() * 1000)

        if response.status_code != 200:
            issues.append(f"Status HTTP inesperado: {response.status_code}")

        content_type = response.headers.get("Content-Type", "")
        soup = BeautifulSoup(response.text, "html.parser")
        has_html_structure = bool(soup.find("html") or soup.find("body"))
        html_ok = "html" in content_type.lower() and has_html_structure
        if not html_ok:
            issues.append("HTML nao parece valido ou nao foi entregue como text/html")

        page_text = soup.get_text(" ", strip=True)
        text_found = page.expected_text.lower() in page_text.lower()
        if not text_found:
            issues.append(f'Texto esperado nao encontrado: "{page.expected_text}"')

    except requests.RequestException as exc:
        issues.append(f"Falha na requisicao: {exc}")

    screenshot_error = capture_screenshot(
        url=page.url,
        output_path=screenshot_dir / f"{_slugify(page.name)}.png",
        timeout_seconds=page.timeout_seconds,
    )
    if screenshot_error is None:
        screenshot_path = str((screenshot_dir / f"{_slugify(page.name)}.png").resolve())
    else:
        issues.append(f"Screenshot indisponivel: {screenshot_error}")

    ok = not issues
    message = "OK" if ok else " | ".join(issues)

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
    )


def capture_screenshot(url: str, output_path: Path, timeout_seconds: int) -> str | None:
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(headless=True)
            page = browser.new_page(viewport={"width": 1440, "height": 1024})
            page.goto(url, wait_until="networkidle", timeout=timeout_seconds * 1000)
            page.screenshot(path=str(output_path), full_page=True)
            browser.close()
        return None
    except (PlaywrightTimeoutError, PlaywrightError) as exc:
        return str(exc)


def load_page_configs(raw_items: list[dict[str, Any]]) -> list[PageConfig]:
    configs: list[PageConfig] = []

    for item in raw_items:
        configs.append(
            PageConfig(
                name=str(item["name"]),
                url=str(item["url"]),
                expected_text=str(item["expected_text"]),
                timeout_seconds=int(item.get("timeout_seconds", DEFAULT_TIMEOUT_SECONDS)),
            )
        )

    return configs