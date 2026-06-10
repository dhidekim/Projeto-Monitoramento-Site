# Monitoramento de Sites

Projeto em Python para monitorar uma lista de paginas web e exibir os resultados em um dashboard Streamlit.

## O que o projeto faz

- Verifica se a pagina responde com HTTP 200.
- Confirma se o conteúdo entregue parece HTML valido.
- Procura um texto esperado no corpo da pagina.
- Tira um screenshot atualizado da pagina usando Playwright.
- Exibe um dashboard com status, horário da ultima verificação e screenshot.
- Destaca falhas com um alerta visual chamativo.

## Arquivos principais

- `app.py`: dashboard Streamlit.
- `monitoring.py`: logica de verificação e captura de screenshot.
- `sites.json`: lista de paginas monitoradas.

## Como executar

1. Instale Python 3.11 ou superior.
2. Crie e ative um ambiente virtual.
3. Instale as dependências:

```powershell
py -m pip install -r requirements.txt
py -m playwright install chromium
```

4. Ajuste o arquivo `sites.json` com as URLs e o texto esperado.
5. Inicie o dashboard:

```powershell
py -m streamlit run app.py
```

## Formato do arquivo de configuração

```json
[
  {
    "name": "Meu Site",
    "url": "https://meusite.com.br",
    "expected_text": "Sistema Online",
    "timeout_seconds": 20
  }
]
```

## Observações

- Se o site depender fortemente de JavaScript, o screenshot gerado pelo Playwright ajuda a confirmar o carregamento visual.
- O arquivo de configuração pode ser sobrescrito pela variável de ambiente `SITE_MONITOR_CONFIG`.
- Screenshots sao gravados automaticamente na pasta `screenshots/`.
