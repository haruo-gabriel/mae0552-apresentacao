# mae0552-apresentacao

Data analysis project using the **Conjunto de Dados de Séries Temporais de Músicas Brasileiras** dataset from Zenodo.

## Dataset

Source: [Zenodo Record 12733931](https://zenodo.org/records/12733931?preview_file=gpt_result.zip)

The record contains:
- `musicas_perifericas.csv` — Brazilian songs metadata, Spotify audio features, and lyrics.
- `musicas_perifericas_emocoes.csv` — Emotion scores (Raiva, Medo, Alegria, Tristeza, Surpresa) from BERT and GPT.
- `treino_avaliacao.csv` — Training and evaluation dataset with processed lyrics, emotions, and genre.
- `gpt_result.zip` — Raw GPT output files per song.

### How to Download the Dataset

The `data/` directory is ignored by Git (`.gitignore`). To download the dataset locally:

#### Option A: Manual Download
1. Visit [https://zenodo.org/records/12733931?preview_file=gpt_result.zip](https://zenodo.org/records/12733931?preview_file=gpt_result.zip).
2. Download the files (`musicas_perifericas.csv`, `musicas_perifericas_emocoes.csv`, `treino_avaliacao.csv`, and `gpt_result.zip`).
3. Place them inside a `data/` folder in the project root (and optionally extract `gpt_result.zip` into `data/gpt_result/`).

#### Option B: Download via PowerShell
Run the following command from the project root:

```powershell
$record = Invoke-RestMethod -Uri "https://zenodo.org/api/records/12733931"
New-Item -ItemType Directory -Force -Path "data" | Out-Null
foreach ($file in $record.files) {
    $out = Join-Path "data" $file.key
    Write-Host "Downloading $($file.key)..."
    Invoke-WebRequest -Uri $file.links.self -OutFile $out
}
```

To extract `gpt_result.zip` cleanly on Windows (handling UTF-8 filenames):
```powershell
.\.venv\Scripts\python.exe -c "import zipfile, os, re, shutil; z=zipfile.ZipFile('data/gpt_result.zip'); [shutil.copyfileobj(z.open(i), open(os.path.join('data/gpt_result', re.sub(r'[<>:\"|?*]', '_', i.filename)), 'wb')) for i in z.infolist() if not i.filename.startswith('__MACOSX') and not i.is_dir() and not os.makedirs(os.path.dirname(os.path.join('data/gpt_result', re.sub(r'[<>:\"|?*]', '_', i.filename))), exist_ok=True)]"
```

## Environment Setup

1. Create and activate the virtual environment:
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install the analysis dependencies:
   ```powershell
   pip install jupyterlab ipykernel pandas matplotlib seaborn
   ```

3. Launch Jupyter:
   ```powershell
   jupyter lab analysis.ipynb
   ```
