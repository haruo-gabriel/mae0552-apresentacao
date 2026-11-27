# MAE0552 — Letras de Música Brasileiras via Teoria da Informação

Projeto da disciplina **MAE0552 — Introdução à Teoria da Informação (IME-USP)** investigando a pergunta:

> **Letras de música estão ficando mais repetitivas? (versão brasileira)**

## Estrutura do Repositório

- `data/vagalume/` *(ignorado pelo Git)* — Dataset do Kaggle **Song lyrics from 79 musical genres** (raspado do portal Vagalume por Anderson Neisse):
  - `artists-data.csv` (4.168 artistas, gêneros e popularidade)
  - `lyrics-data.csv` (379.931 letras completas originais e idioma detectado)
- `ref/` — Notas de aula e slides de referência da disciplina (Prof. E. J. Neves, IME-USP).
- `analysis.ipynb` — Pipeline completo de auditoria, limpeza (`156.210` músicas em português de `2.348` artistas), análises estatísticas e geração das 7 figuras vetoriais em `slides/figs/`.
- `slides/slides.tex` e `slides/slides.pdf` — Apresentação Beamer 16:9 (20 slides, 7 apresentadores, 18–20 min).
- `slides/roteiro.md` — Roteiro de fala slide a slide para a equipe.

## Como Reproduzir

1. **Ambiente Python (`.venv`):**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install pandas numpy scipy matplotlib seaborn scikit-learn jupyterlab nbconvert nbformat ipykernel
   ```
2. **Baixar o dataset do Vagalume (Kaggle)** e colocar `artists-data.csv` e `lyrics-data.csv` em `data/vagalume/`.
3. **Executar o notebook e gerar as figuras:**
   ```powershell
   .\.venv\Scripts\jupyter.exe nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 analysis.ipynb
   ```
4. **Compilar os slides Beamer (2 passadas para referências/total de páginas):**
   ```powershell
   cd slides
   pdflatex -interaction=nonstopmode slides.tex
   pdflatex -interaction=nonstopmode slides.tex
   ```
