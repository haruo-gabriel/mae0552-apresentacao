# MAE0552 — Instruções para Reprodução da Análise

Projeto da disciplina **MAE0552 — Introdução à Teoria da Informação (IME-USP)**:

> **Letras de música estão ficando mais repetitivas? (versão brasileira)**

## Conteúdo deste pacote

- `relatorio.pdf` — Relatório completo do trabalho.
- `slides.pdf` — Slides da apresentação (Beamer 16:9).
- `analysis.ipynb` — Notebook Jupyter com todo o pipeline de limpeza, métricas de Teoria da Informação, testes estatísticos e geração das figuras.
- `data/vagalume/artists-data.csv` e `data/vagalume/lyrics-data.csv` — Dataset original do Vagalume (já incluído; não é necessário baixar do Kaggle).
- `INSTRUCOES.md` — Este arquivo de instruções.

## Pré-requisitos

- **Python 3.9+** instalado (`python3 --version` no macOS/Linux ou `python --version` no Windows).
- Acesso à internet apenas na primeira execução para instalar as bibliotecas Python via `pip`.

---

## Como reproduzir o `analysis.ipynb`

Abra um terminal **dentro da pasta descompactada** (onde estão `analysis.ipynb` e `data/`) e execute o script correspondente ao seu sistema operacional.

### macOS / Linux (`bash` ou `zsh`)

```bash
#!/usr/bin/env bash
set -euo pipefail

# 1. Criar e ativar ambiente virtual
python3 -m venv .venv
source .venv/bin/activate

# 2. Instalar dependências
python -m pip install --upgrade pip
pip install pandas numpy scipy matplotlib seaborn scikit-learn jupyterlab nbconvert nbformat ipykernel

# 3. Executar o notebook de ponta a ponta
jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 analysis.ipynb
```

### Windows (PowerShell)

```powershell
# 1. Criar e ativar ambiente virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 2. Instalar dependências
python -m pip install --upgrade pip
pip install pandas numpy scipy matplotlib seaborn scikit-learn jupyterlab nbconvert nbformat ipykernel

# 3. Executar o notebook de ponta a ponta
jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 analysis.ipynb
```

> **Dica (Windows):** se o PowerShell bloquear a ativação do ambiente virtual (`ExecutionPolicy`), execute antes:
> ```powershell
> Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
> ```

---

## Execução interativa (opcional)

Depois de criar o ambiente virtual e instalar as dependências, você também pode abrir o notebook interativamente:

```bash
# macOS / Linux
source .venv/bin/activate
jupyter lab analysis.ipynb
```

```powershell
# Windows (PowerShell)
.\.venv\Scripts\Activate.ps1
jupyter lab analysis.ipynb
```

---

## Saídas geradas

Ao concluir a execução (cerca de 1–3 minutos, dependendo do computador; semente fixa `SEED = 42`), o notebook:

1. Atualiza todas as células e tabelas de saída dentro de `analysis.ipynb`.
2. Cria automaticamente a pasta `slides/figs/` contendo:
   - `fig1_comp_genero.pdf` até `fig7_ncd_dendrograma.pdf` (as 7 figuras vetoriais usadas nos slides e no relatório);
   - `results_summary.json` (resumo numérico estruturado de todos os resultados).
