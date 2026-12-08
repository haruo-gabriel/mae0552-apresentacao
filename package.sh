#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BUNDLE_NAME="mae0552-entrega"
OUTPUT_ZIP="${1:-$ROOT_DIR/${BUNDLE_NAME}.zip}"

# Convert relative output path to absolute path before changing directories
if [[ "$OUTPUT_ZIP" != /* ]]; then
  OUTPUT_ZIP="$(pwd)/$OUTPUT_ZIP"
fi

REQUIRED_FILES=(
  "$ROOT_DIR/data/vagalume/artists-data.csv"
  "$ROOT_DIR/data/vagalume/lyrics-data.csv"
  "$ROOT_DIR/relatorio/relatorio.pdf"
  "$ROOT_DIR/slides/slides.pdf"
  "$ROOT_DIR/analysis.ipynb"
  "$ROOT_DIR/INSTRUCOES.md"
)

for file in "${REQUIRED_FILES[@]}"; do
  if [[ ! -f "$file" ]]; then
    echo "Erro: arquivo obrigatório não encontrado: $file" >&2
    exit 1
  fi
done

STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT

BUNDLE_DIR="$STAGE_DIR/$BUNDLE_NAME"
mkdir -p "$BUNDLE_DIR/data/vagalume"

ln -s "$ROOT_DIR/data/vagalume/artists-data.csv" "$BUNDLE_DIR/data/vagalume/artists-data.csv"
ln -s "$ROOT_DIR/data/vagalume/lyrics-data.csv"  "$BUNDLE_DIR/data/vagalume/lyrics-data.csv"
ln -s "$ROOT_DIR/relatorio/relatorio.pdf"        "$BUNDLE_DIR/relatorio.pdf"
ln -s "$ROOT_DIR/slides/slides.pdf"              "$BUNDLE_DIR/slides.pdf"
ln -s "$ROOT_DIR/analysis.ipynb"                 "$BUNDLE_DIR/analysis.ipynb"
ln -s "$ROOT_DIR/INSTRUCOES.md"                  "$BUNDLE_DIR/INSTRUCOES.md"

rm -f "$OUTPUT_ZIP"

echo "Compactando arquivos em: $OUTPUT_ZIP ..."
(
  cd "$STAGE_DIR"
  zip -r -9 -q "$OUTPUT_ZIP" "$BUNDLE_NAME"
)

echo ""
echo "Pacote criado com sucesso!"
echo "Arquivo: $OUTPUT_ZIP"
echo "Tamanho: $(du -h "$OUTPUT_ZIP" | cut -f1)"
echo ""
echo "Conteúdo:"
unzip -l "$OUTPUT_ZIP"
