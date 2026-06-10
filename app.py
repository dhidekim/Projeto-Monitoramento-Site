from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

from monitoring import MonitorResult, check_page, load_page_configs


BASE_DIR = Path(__file__).parent
CONFIG_PATH = Path(os.getenv("SITE_MONITOR_CONFIG", BASE_DIR / "sites.json"))
SCREENSHOT_DIR = BASE_DIR / "screenshots"
DEFAULT_REFRESH_SECONDS = 60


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
            f"Arquivo de configuracao nao encontrado: {CONFIG_PATH}"
        )

    with CONFIG_PATH.open("r", encoding="utf-8") as file:
        data = json.load(file)

    if not isinstance(data, list):
        raise ValueError("O arquivo de configuracao deve conter uma lista de sites.")

    return data


def render_status_banner(results: list[MonitorResult]) -> None:
    failing = [result for result in results if not result.ok]
    if not failing:
        st.markdown(
            "<div class='ok-banner'>Todas as paginas estao operando normalmente.</div>",
            unsafe_allow_html=True,
        )
        return

    failing_names = ", ".join(result.name for result in failing)
    st.markdown(
        (
            "<div class='alert-banner'>"
            "ALERTA: problemas detectados em "
            f"{failing_names}. Verifique os detalhes abaixo."
            "</div>"
        ),
        unsafe_allow_html=True,
    )


def render_page_card(result: MonitorResult) -> None:
    status_label = "OK" if result.ok else "ERRO"
    status_class = "status-ok" if result.ok else "status-error"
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
    metric_3.metric("Ultima verificacao", checked_at)

    check_1, check_2 = st.columns(2)
    check_1.metric("HTML valido", "Sim" if result.html_ok else "Nao")
    check_2.metric("Texto encontrado", "Sim" if result.text_found else "Nao")

    if result.ok:
        st.success(result.message)
    else:
        st.error(result.message)

    if result.screenshot_path and Path(result.screenshot_path).exists():
        st.image(result.screenshot_path, caption=f"Screenshot de {result.name}", use_container_width=True)
    else:
        st.warning("Screenshot ainda nao disponivel para esta pagina.")

    st.divider()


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
        }
        .card-header p {
            margin: 0.35rem 0 0;
            color: #334155;
            word-break: break-all;
        }
        .status-ok,
        .status-error {
            border-radius: 999px;
            color: white;
            font-weight: 700;
            letter-spacing: 0.04em;
            padding: 0.45rem 0.9rem;
            white-space: nowrap;
        }
        .status-ok {
            background: linear-gradient(135deg, #15803d, #22c55e);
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
            color: #166534;
        }
        .alert-banner {
            animation: pulse 1.2s infinite;
            background: linear-gradient(135deg, rgba(220, 38, 38, 0.14), rgba(251, 113, 133, 0.26));
            border: 2px solid rgba(220, 38, 38, 0.5);
            color: #7f1d1d;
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
st.caption("Acompanhamento em tempo real de status HTTP, integridade do HTML, texto esperado e screenshot da pagina.")

with st.sidebar:
    st.header("Configuracao")
    refresh_seconds = st.slider(
        "Atualizacao automatica (segundos)",
        min_value=30,
        max_value=300,
        value=DEFAULT_REFRESH_SECONDS,
        step=15,
    )
    st.caption(f"Arquivo de configuracao: {CONFIG_PATH}")
    st.button("Atualizar agora", use_container_width=True)

inject_refresh(refresh_seconds)

try:
    configs = load_page_configs(load_sites())
except (FileNotFoundError, ValueError, KeyError, json.JSONDecodeError) as exc:
    st.error(f"Falha ao carregar configuracao: {exc}")
    st.stop()

results = [check_page(config, SCREENSHOT_DIR) for config in configs]
last_run = datetime.now().strftime("%d/%m/%Y %H:%M:%S")
ok_count = sum(1 for result in results if result.ok)
error_count = len(results) - ok_count

summary_1, summary_2, summary_3 = st.columns(3)
summary_1.metric("Paginas monitoradas", len(results))
summary_2.metric("Paginas OK", ok_count)
summary_3.metric("Paginas com erro", error_count)

st.write(f"Ultima varredura completa: {last_run}")
render_status_banner(results)

for result in results:
    render_page_card(result)