name: Actualitzar Catàleg Setmanal (Divendres)

on:
  schedule:
    - cron: '0 6 * * 5'
  workflow_dispatch:
    inputs:
      netejar_fotos_antigues:
        description: 'Esborrar fotos antigues i baixar-les netes de Wikimedia? (si / no)'
        required: false
        default: 'no'

permissions:
  contents: write

jobs:
  actualitzar:
    runs-on: ubuntu-latest
    timeout-minutes: 25

    steps:
      - name: Descarregar repositori
        uses: actions/checkout@v4

      - name: Configurar Python
        uses: actions/setup-python@v5
        with:
          python-version: '3.11'

      - name: Instal·lar dependències i navegador
        run: |
          pip install requests pdfplumber playwright
          playwright install chromium

      - name: Netejar fotos antigues si s'ha sol·licitat
        if: ${{ github.event.inputs.netejar_fotos_antigues == 'si' }}
        run: |
          rm -rf img/plantes/*.jpg img/plantes/*.png
          rm -f data/cataleg.json

      - name: Executar robot automàtic del catàleg (PDF + Fotos Wikimedia)
        env:
          CORMA_USER: ${{ secrets.CORMA_USER }}
          CORMA_PASS: ${{ secrets.CORMA_PASS }}
        run: |
          mkdir -p data img/plantes img/plantes_propies
          python bot_corma.py

      - name: Guardar catàleg i fotos a GitHub
        run: |
          git config --local user.email "bot@gardenlookbarcelona.com"
          git config --local user.name "GardenLook Bot"
          git add data/ img/plantes/
          git commit -m "Actualització automàtica divendres: catàleg i fotos netes" || exit 0
          git pull --rebase origin main || true
          git push
