# Monitoramento de Sites

Dashboard em Python para monitorar sites com verificação de disponibilidade e qualidade da pagina.

## Recursos

- Verifica status HTTP (esperado: 200).
- Mede tempo de resposta.
- Valida estrutura HTML.
- Procura texto esperado (comparação flexível de caixa/acentos/espaços).
- Captura screenshot da pagina.
- Exibe resultados em dashboard Streamlit com:
  - cards por site
  - quadro de resumo (com opção de ocultar)
  - atualização automática
  - exibição da ultima checagem mesmo durante nova atualização

## Requisitos

- Python 3.12 recomendado (Windows e macOS).
- `pip` habilitado.
- Git (opcional, apenas para clonar).

## Estrutura principal

- `app.py`: interface e dashboard.
- `monitoring.py`: motor de monitoramento.
- `sites.json`: lista de sites monitorados.
- `requirements.txt`: dependências Python.

## Configuração dos sites

Edite o `sites.json`:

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

Campos:

- `name`: nome amigável no dashboard.
- `url`: URL completa (com `http://` ou `https://`).
- `expected_text`: texto esperado na pagina.
- `timeout_seconds`: timeout por site em segundos.

## Como rodar no Windows

No PowerShell, dentro da pasta do projeto:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium
python -m streamlit run app.py --server.headless true --server.port 8501
```

Abra no navegador:

- `http://localhost:8501`

## Como rodar no macOS

No Terminal, dentro da pasta do projeto:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m playwright install chromium
python -m streamlit run app.py --server.headless true --server.port 8501
```

Abra no navegador:

- `http://localhost:8501`

## Uso rapido

1. Ajuste o `sites.json` com os sites que deseja monitorar.
2. Inicie o dashboard.
3. No painel lateral, defina o intervalo de atualização automática.
4. Use a opção para mostrar/ocultar o quadro de resumo.

## Variável de ambiente opcional

Voce pode usar outro arquivo de configuração sem alterar o `sites.json`:

- `SITE_MONITOR_CONFIG`: caminho para um JSON no mesmo formato.

Exemplo no Windows (PowerShell):

```powershell
$env:SITE_MONITOR_CONFIG="C:\caminho\meus-sites.json"
python -m streamlit run app.py
```

Exemplo no macOS:

```bash
export SITE_MONITOR_CONFIG="/Users/voce/meus-sites.json"
python -m streamlit run app.py
```

## Saídas geradas

- Screenshots sao salvos em `screenshots/`.
- O ultimo estado de checagem e salvo localmente para evitar tela vazia durante refresh.

## Solução de problemas

- Erro de Playwright no primeiro uso:
  - Rode novamente `python -m playwright install chromium`.
- Porta 8501 em uso:
  - Troque a porta, por exemplo `--server.port 8502`.
- Python nao encontrado:
  - No Windows, tente `py -3.12`.
  - No macOS, confirme com `python3.12 --version`.

## Dica para contribuição

Arquivos locais e gerados em runtime (como `.venv`, `screenshots` e cache local) estão no `.gitignore` e nao precisam ser enviados ao repositório.
