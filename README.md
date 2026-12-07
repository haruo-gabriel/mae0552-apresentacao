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
   - **macOS / Linux:**
     ```bash
     python3 -m venv .venv
     source .venv/bin/activate
     pip install pandas numpy scipy matplotlib seaborn scikit-learn jupyterlab nbconvert nbformat ipykernel kagglehub
     ```
   - **Windows (PowerShell):**
     ```powershell
     python -m venv .venv
     .\.venv\Scripts\Activate.ps1
     pip install pandas numpy scipy matplotlib seaborn scikit-learn jupyterlab nbconvert nbformat ipykernel kagglehub
     ```
2. **Dataset do Vagalume (Kaggle):** o notebook baixa sozinho na primeira execução (via `kagglehub`, dataset público `neisse/scrapped-lyrics-from-6-genres`, sem login) e copia `artists-data.csv` e `lyrics-data.csv` para `data/vagalume/`. Se preferir, baixe manualmente e coloque os dois arquivos nessa pasta.
3. **Executar o notebook e gerar as figuras:**
   - **macOS / Linux:**
     ```bash
     .venv/bin/jupyter nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 analysis.ipynb
     ```
   - **Windows (PowerShell):**
     ```powershell
     .\.venv\Scripts\jupyter.exe nbconvert --to notebook --execute --inplace --ExecutePreprocessor.timeout=600 analysis.ipynb
     ```
4. **Compilar os slides Beamer (2 passadas para referências/total de páginas):**
   ```bash
   cd slides
   pdflatex -interaction=nonstopmode slides.tex
   pdflatex -interaction=nonstopmode slides.tex
   ```
   *(Ou use `latexmk -pdf slides.tex`.)*

## Configuração do Ambiente LaTeX

O arquivo `slides/slides.tex` usa `pdflatex` com a classe `beamer` e os pacotes `babel` (`brazil`), `lmodern`, `amsmath`, `amssymb`, `booktabs`, `graphicx`, `tikz` (`pgf`), `xcolor` e `colortbl`.

### Opção 1: TinyTeX (leve, macOS / Linux / Windows)

1. **Instalar o TinyTeX:**
   - **macOS / Linux:**
     ```bash
     curl -sL "https://yihui.org/tinytex/install-bin-unix.sh" | sh
     ```
     Certifique-se de que `~/.local/bin` (ou `~/Library/TinyTeX/bin/universal-darwin` no macOS) está no seu `PATH`.
   - **Windows (PowerShell):**
     ```powershell
     Invoke-WebRequest -Uri "https://yihui.org/tinytex/install-bin-windows.bat" -OutFile "install-tinytex.bat"
     .\install-tinytex.bat
     ```

2. **Atualizar o `tlmgr` e instalar os pacotes necessários:**
   ```bash
   tlmgr update --self
   tlmgr install beamer pgf colortbl translator babel-portuges lm booktabs xcolor amsmath amsfonts
   ```

### Opção 2: Distribuições Completas

- **macOS:** [MacTeX](https://www.tug.org/mactex/) (`brew install --cask mactex`), ou BasicTeX (`brew install --cask basictex`) seguido do comando `tlmgr install` acima.
- **Linux (Ubuntu/Debian):**
  ```bash
  sudo apt install texlive-latex-base texlive-latex-recommended texlive-latex-extra texlive-lang-portuguese texlive-fonts-recommended
  ```
- **Windows:** [MiKTeX](https://miktex.org/download) (com instalação automática de pacotes habilitada) ou [TeX Live](https://www.tug.org/texlive/).
