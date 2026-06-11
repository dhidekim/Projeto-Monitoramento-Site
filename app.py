from __future__ import annotations

import json
import os
from datetime import datetime
from html import escape
from pathlib import Path
from typing import Any

import streamlit as st
import streamlit.components.v1 as components

from monitoring import (
    MonitorResult,
    PageConfig,
    build_runtime_error_result,
    check_page,
    load_page_configs,
)


BASE_DIR = Path(__file__).parent
CONFIG_PATH = Path(os.getenv("SITE_MONITOR_CONFIG", BASE_DIR / "sites.json"))
SCREENSHOT_DIR = BASE_DIR / "screenshots"
CACHE_PATH = BASE_DIR / ".last_check_cache.json"
DEFAULT_REFRESH_SECONDS = 300  # 5 minutos


def inject_refresh(interval_seconds: int) -> None:
    components.html(
        f"""
        <script>
            window.setTimeout(function () {{
                window.parent.location.reload();
            }}, {interval_seconds * 1000});
        </script>
        """,
        height=0,
    )


def load_sites() -> list[dict[str, str | int]]:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(
            f"Arquivo de configuração não encontrado: {CONFIG_PATH}"
        )

    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError("O arquivo de configuração deve conter uma lista de sites.")

    return data


def monitor_result_to_dict(result: MonitorResult) -> dict[str, Any]:
    return {
        "name": result.name,
        "url": result.url,
        "expected_text": result.expected_text,
        "checked_at": result.checked_at.isoformat(),
        "status_code": result.status_code,
        "ok": result.ok,
        "html_ok": result.html_ok,
        "text_found": result.text_found,
        "screenshot_path": result.screenshot_path,
        "message": result.message,
        "response_time_ms": result.response_time_ms,
        "site_ok": result.site_ok,
        "screenshot_ok": result.screenshot_ok,
        "status_level": result.status_level,
    }


def monitor_result_from_dict(data: dict[str, Any]) -> MonitorResult:
    return MonitorResult(
        name=str(data["name"]),
        url=str(data["url"]),
        expected_text=str(data["expected_text"]),
        checked_at=datetime.fromisoformat(str(data["checked_at"])),
        status_code=data.get("status_code"),
        ok=bool(data["ok"]),
        html_ok=bool(data["html_ok"]),
        text_found=bool(data["text_found"]),
        screenshot_path=data.get("screenshot_path"),
        message=str(data["message"]),
        response_time_ms=data.get("response_time_ms"),
        site_ok=bool(data["site_ok"]),
        screenshot_ok=bool(data["screenshot_ok"]),
        status_level=str(data["status_level"]),
    )


def load_cached_run() -> tuple[list[MonitorResult], str] | None:
    if not CACHE_PATH.exists():
        return None

    try:
        raw_data = json.loads(CACHE_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return None

    if not isinstance(raw_data, dict):
        return None

    last_run = raw_data.get("last_run")
    raw_results = raw_data.get("results")
    if not isinstance(last_run, str) or not isinstance(raw_results, list):
        return None

    results: list[MonitorResult] = []
    for item in raw_results:
        if not isinstance(item, dict):
            continue
        try:
            results.append(monitor_result_from_dict(item))
        except (KeyError, TypeError, ValueError):
            continue

    if not results:
        return None

    return results, last_run


def save_cached_run(results: list[MonitorResult], last_run: str) -> None:
    payload = {
        "last_run": last_run,
        "results": [monitor_result_to_dict(result) for result in results],
    }
    CACHE_PATH.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def render_status_banner(results: list[MonitorResult]) -> None:
    errors = [result for result in results if result.status_level == "ERRO"]
    degraded = [result for result in results if result.status_level == "DEGRADADO"]

    if not errors and not degraded:
        st.markdown(
            "<div class='ok-banner'>Todas as páginas estão operando normalmente.</div>",
            unsafe_allow_html=True,
        )
        return

    erro_names = ", ".join(result.name for result in errors) if errors else "nenhuma"
    degraded_names = ", ".join(result.name for result in degraded) if degraded else "nenhuma"
    st.markdown(
        (
            "<div class='alert-banner'>"
            "ALERTA: páginas com erro: "
            f"{erro_names}. Páginas degradadas: {degraded_names}."
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def render_page_card(result: MonitorResult) -> None:
    status_label = result.status_level
    status_class = {
        "OK": "status-ok",
        "DEGRADADO": "status-degraded",
        "ERRO": "status-error",
    }.get(result.status_level, "status-error")
    checked_at = result.checked_at.strftime("%d/%m/%Y %H:%M:%S")
    response_label = (
        f"{result.response_time_ms} ms"
        if result.response_time_ms is not None
        else "n/d"
    )
    status_code_label = str(result.status_code) if result.status_code is not None else "n/d"

    st.markdown(
        f"""
        <div class='monitor-card'>
            <div class='card-header'>
                <div>
                    <h3>{result.name}</h3>
                    <p><a href='{result.url}' target='_blank'>{result.url}</a></p>
                </div>
                <span class='{status_class}'>{status_label}</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    metric_1, metric_2, metric_3 = st.columns(3)
    metric_1.metric("Status HTTP", status_code_label)
    metric_2.metric("Resposta", response_label)
    metric_3.metric("Última verificação", checked_at)

    check_1, check_2 = st.columns(2)
    check_1.metric("HTML válido", "Sim" if result.html_ok else "Não")
    check_2.metric("Texto encontrado", "Sim" if result.text_found else "Não")

    if result.status_level == "OK":
        st.success(result.message)
    elif result.status_level == "DEGRADADO":
        st.warning(result.message)
    else:
        st.error(result.message)

    if result.screenshot_path and Path(result.screenshot_path).exists():
        st.image(result.screenshot_path, caption=f"Screenshot de {result.name}", use_container_width=True)
    else:
        st.warning("Screenshot ainda não disponível para esta página.")

    st.divider()


def render_summary_board(results: list[MonitorResult], show_summary: bool) -> None:
    if not show_summary:
        st.caption("Quadro de resumo oculto.")
        return

    st.markdown("<div class='summary-title'>Resumo rápido da checagem</div>", unsafe_allow_html=True)

    rows: list[str] = []
    for result in results:
        status_badge_class = {
            "OK": "summary-badge-ok",
            "DEGRADADO": "summary-badge-degraded",
            "ERRO": "summary-badge-error",
        }.get(result.status_level, "summary-badge-error")

        http_label = str(result.status_code) if result.status_code is not None else "n/d"
        response_label = f"{result.response_time_ms} ms" if result.response_time_ms is not None else "n/d"
        checked_label = result.checked_at.strftime("%d/%m/%Y %H:%M:%S")
        html_label = "Sim" if result.html_ok else "Nao"
        text_label = "Sim" if result.text_found else "Nao"

        rows.append(
            "<tr>"
            f"<td><a href='{escape(result.url)}' target='_blank'>{escape(result.name)}</a></td>"
            f"<td>{http_label}</td>"
            f"<td>{response_label}</td>"
            f"<td>{checked_label}</td>"
            f"<td>{html_label}</td>"
            f"<td>{text_label}</td>"
            f"<td><span class='summary-badge {status_badge_class}'>{escape(result.status_level)}</span></td>"
            "</tr>"
        )

    st.markdown(
        (
            "<div class='summary-board'>"
            "<div class='summary-scroll'>"
            "<table class='summary-table'>"
            "<thead><tr>"
            "<th>Nome do site</th>"
            "<th>Status HTTP</th>"
            "<th>Tempo de resposta</th>"
            "<th>Última verificação</th>"
            "<th>HTML válido</th>"
            "<th>Texto encontrado</th>"
            "<th>Resultado</th>"
            "</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody>"
            "</table>"
            "</div>"
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def run_parallel_checks(configs: list[PageConfig]) -> list[MonitorResult]:
    results: list[MonitorResult] = []

    for config in configs:
        try:
            results.append(check_page(config, SCREENSHOT_DIR))
        except Exception as exc:
            results.append(
                build_runtime_error_result(
                    config,
                    f"Falha inesperada durante verificação: {exc}",
                )
            )

    return results


def render_dashboard(results: list[MonitorResult], last_run: str) -> None:
    ok_count = sum(1 for result in results if result.status_level == "OK")
    degraded_count = sum(1 for result in results if result.status_level == "DEGRADADO")
    error_count = sum(1 for result in results if result.status_level == "ERRO")

    summary_1, summary_2, summary_3, summary_4 = st.columns(4)
    summary_1.metric("Páginas monitoradas", len(results))
    summary_2.metric("Páginas OK", ok_count)
    summary_3.metric("Páginas degradadas", degraded_count)
    summary_4.metric("Páginas com erro", error_count)

    st.write(f"Última varredura completa: {last_run}")
    render_status_banner(results)
    render_summary_board(results, st.session_state.get("show_summary", True))

    cols = st.columns(3, gap="medium")
    for idx, result in enumerate(results):
        with cols[idx % 3]:
            render_page_card(result)


st.set_page_config(
    page_title="Monitoramento de Sites",
    page_icon="\U0001F6A8",
    layout="wide",
)

st.markdown(
    """
    <style>
        .stApp {
            background:
                radial-gradient(circle at top left, rgba(8, 145, 178, 0.18), transparent 30%),
                linear-gradient(135deg, #f8fafc 0%, #eef6ff 55%, #fff7ed 100%);
        }
        .stApp [data-testid="stMain"] {
            color: #0f172a;
        }
        .stApp [data-testid="stMain"] h1,
        .stApp [data-testid="stMain"] h2,
        .stApp [data-testid="stMain"] h3,
        .stApp [data-testid="stMain"] p,
        .stApp [data-testid="stMain"] label,
        .stApp [data-testid="stMain"] span,
        .stApp [data-testid="stMain"] li,
        .stApp [data-testid="stMain"] div {
            color: #0f172a;
        }
        .stApp [data-testid="stMain"] [data-testid="stMetricLabel"] *,
        .stApp [data-testid="stMain"] [data-testid="stMetricValue"] *,
        .stApp [data-testid="stMain"] [data-testid="stAlert"] * {
            color: #0f172a !important;
        }
        .stApp [data-testid="stMain"] [data-testid="stMetricLabel"] {
            font-size: 0.9rem !important;
        }
        .stApp [data-testid="stMain"] [data-testid="stMetricValue"] {
            font-size: 1.3rem !important;
        }
        .monitor-card {
            background: rgba(255, 255, 255, 0.82);
            border: 1px solid rgba(15, 23, 42, 0.08);
            border-radius: 20px;
            padding: 1.25rem 1.5rem;
            box-shadow: 0 18px 40px rgba(15, 23, 42, 0.08);
            margin-top: 0.75rem;
        }
        .card-header {
            display: flex;
            align-items: flex-start;
            justify-content: space-between;
            gap: 1rem;
        }
        .card-header h3 {
            margin: 0;
            color: #0f172a;
            font-size: 1.5rem;
        }
        .card-header p {
            margin: 0.35rem 0 0;
            color: #334155;
            word-break: break-all;
            font-size: 0.95rem;
        }
        .status-ok,
        .status-degraded,
        .status-error {
            border-radius: 999px;
            color: white !important;
            font-weight: 700;
            font-size: 0.95rem;
            letter-spacing: 0.04em;
            padding: 0.45rem 0.9rem;
            white-space: nowrap;
        }
        .status-ok {
            background: linear-gradient(135deg, #15803d, #22c55e);
        }
        .status-degraded {
            background: linear-gradient(135deg, #b45309, #f59e0b);
        }
        .status-error {
            background: linear-gradient(135deg, #b91c1c, #ef4444);
        }
        .ok-banner,
        .alert-banner {
            border-radius: 18px;
            font-size: 1rem;
            font-weight: 700;
            margin: 0.5rem 0 1rem;
            padding: 1rem 1.25rem;
        }
        .ok-banner {
            background: linear-gradient(135deg, rgba(22, 163, 74, 0.12), rgba(74, 222, 128, 0.2));
            border: 1px solid rgba(22, 163, 74, 0.25);
            color: #166534 !important;
        }
        .summary-title {
            color: #0f172a;
            font-size: 1.05rem;
            font-weight: 700;
            margin: 0.5rem 0 0.45rem;
        }
        .summary-board {
            background: rgba(255, 255, 255, 0.86);
            border: 1px solid rgba(15, 23, 42, 0.1);
            border-radius: 16px;
            box-shadow: 0 10px 30px rgba(15, 23, 42, 0.07);
            margin-bottom: 0.75rem;
            padding: 0.35rem;
        }
        .summary-scroll {
            overflow-x: auto;
        }
        .summary-table {
            border-collapse: collapse;
            min-width: 980px;
            width: 100%;
        }
        .summary-table thead th {
            background: linear-gradient(135deg, rgba(8, 145, 178, 0.12), rgba(37, 99, 235, 0.08));
            color: #0f172a;
            font-size: 0.83rem;
            font-weight: 700;
            letter-spacing: 0.01em;
            padding: 0.65rem 0.6rem;
            position: sticky;
            text-align: left;
            top: 0;
            z-index: 1;
        }
        .summary-table tbody td {
            border-top: 1px solid rgba(148, 163, 184, 0.28);
            color: #0f172a;
            font-size: 0.84rem;
            padding: 0.6rem;
            vertical-align: middle;
        }
        .summary-table tbody tr:nth-child(even) {
            background: rgba(248, 250, 252, 0.85);
        }
        .summary-table a {
            color: #0369a1 !important;
            text-decoration: none;
        }
        .summary-table a:hover {
            text-decoration: underline;
        }
        .summary-badge {
            border-radius: 999px;
            color: #fff !important;
            display: inline-block;
            font-size: 0.75rem;
            font-weight: 700;
            padding: 0.22rem 0.65rem;
            white-space: nowrap;
        }
        .summary-badge-ok {
            background: linear-gradient(135deg, #15803d, #22c55e);
        }
        .summary-badge-degraded {
            background: linear-gradient(135deg, #b45309, #f59e0b);
        }
        .summary-badge-error {
            background: linear-gradient(135deg, #b91c1c, #ef4444);
        }
        .alert-banner {
            animation: pulse 1.2s infinite;
            background: linear-gradient(135deg, rgba(220, 38, 38, 0.14), rgba(251, 113, 133, 0.26));
            border: 2px solid rgba(220, 38, 38, 0.5);
            color: #7f1d1d !important;
        }
        @keyframes pulse {
            0% { box-shadow: 0 0 0 0 rgba(220, 38, 38, 0.35); }
            70% { box-shadow: 0 0 0 16px rgba(220, 38, 38, 0); }
            100% { box-shadow: 0 0 0 0 rgba(220, 38, 38, 0); }
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Dashboard de Monitoramento de Sites")
st.caption("Acompanhamento em tempo real de status HTTP, integridade do HTML, texto esperado e screenshot da página.")

with st.sidebar:
    st.header("Configuração")
    refresh_seconds = st.slider(
        "Atualização automática (segundos)",
        min_value=60,
        max_value=600,
        value=DEFAULT_REFRESH_SECONDS,
        step=20,
    )
    st.session_state["show_summary"] = st.toggle(
        "Mostrar quadro de resumo",
        value=st.session_state.get("show_summary", True),
    )
    st.caption(f"Arquivo de configuração: {CONFIG_PATH}")
    if st.button("Atualizar agora", use_container_width=True):
        st.rerun()

inject_refresh(refresh_seconds)

try:
    configs, config_errors = load_page_configs(load_sites())
except (FileNotFoundError, ValueError, KeyError, json.JSONDecodeError) as exc:
    st.error(f"Falha ao carregar configuração: {exc}")
    st.stop()

if config_errors:
    for config_error in config_errors:
        st.warning(f"Configuração ignorada: {config_error}")

if not configs:
    st.error("Nenhuma configuração válida encontrada em sites.json.")
    st.stop()

cached_run = load_cached_run()
cached_results: list[MonitorResult] = []
cached_last_run = ""
if cached_run is not None:
    cached_results, cached_last_run = cached_run

status_placeholder = st.empty()
dashboard_placeholder = st.empty()

if cached_results:
    with dashboard_placeholder.container():
        render_dashboard(cached_results, cached_last_run)
    status_placeholder.info("Atualizando checagem... exibindo último resultado válido.")
else:
    status_placeholder.info("Executando primeira checagem...")

results_by_url = {result.url: result for result in cached_results}
ordered_urls = [config.url for config in configs]

for idx, config in enumerate(configs, start=1):
    try:
        current_result = check_page(config, SCREENSHOT_DIR)
    except Exception as exc:
        current_result = build_runtime_error_result(
            config,
            f"Falha inesperada durante verificação: {exc}",
        )

    results_by_url[config.url] = current_result
    current_results = [
        results_by_url[url]
        for url in ordered_urls
        if url in results_by_url
    ]

    with dashboard_placeholder.container():
        render_dashboard(current_results, cached_last_run or "em atualização")

    status_placeholder.info(f"Atualizando checagem... {idx}/{len(configs)} páginas processadas.")

final_results = [
    results_by_url[url]
    for url in ordered_urls
    if url in results_by_url
]

last_run = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
save_cached_run(final_results, last_run)

with dashboard_placeholder.container():
    render_dashboard(final_results, last_run)

status_placeholder.success("Checagem concluída. Painel atualizado com os dados mais recentes.")