import os
import re
import json
import glob
import math
import requests
import pandas as pd
from bs4 import BeautifulSoup

# Creació de carpetes necessàries
os.makedirs("data", exist_ok=True)
os.makedirs("img/plantes", exist_ok=True)

CORMA_USER = os.environ.get("CORMA_USER", "")
CORMA_PASS = os.environ.get("CORMA_PASS", "")

def calcular_pvp(preu_base):
    try:
        val = float(str(preu_base).replace(",", ".").replace("€", "").strip())
        if val <= 0:
            return 0.0
        pvp = val * 2.1
        return round(math.ceil(pvp * 10) / 10, 2)
    except Exception:
        return 0.0

def netejar_text(val):
    if pd.isna(val):
        return ""
    return re.sub(r"\s+", " ", str(val)).strip()

def iniciar_sessio_corma():
    if not CORMA_USER or not CORMA_PASS:
        return None
    sessio = requests.Session()
    sessio.headers.update({"User-Agent": "Mozilla/5.0"})
    url_login = "https://corma.es"
    try:
        r = sessio.get(url_login, timeout=15)
        soup = BeautifulSoup(r.text, "html.parser")
        dades = {"email": CORMA_USER, "password": CORMA_PASS, "submitLogin": "1"}
        for inp in soup.find_all("input", {"type": "hidden"}):
            if inp.get("name"):
                dades[inp["name"]] = inp.get("value", "")
        sessio.post(url_login, data=dades, timeout=15)
        return sessio
    except Exception:
        return None

def descarregar_foto_corma(sessio, ean, codi_curt):
    ruta_local = f"img/plantes/{ean}.jpg"
    if os.path.exists(ruta_local) and os.path.getsize(ruta_local) > 2000:
        return ruta_local
    if not sessio:
        return ""

    for terme in [ean, codi_curt]:
        if not terme or len(terme) < 4:
            continue
        try:
            url_cerca = f"https://corma.es{terme}"
            res = sessio.get(url_cerca, timeout=15)
            soup = BeautifulSoup(res.text, "html.parser")
            img = soup.select_one(".product-thumbnail img, .thumbnail-container img, .product-cover img")
            if img:
                src = img.get("data-full-size-image-url") or img.get("src")
                if src and "no-picture" not in src and "default" not in src:
                    foto = sessio.get(src, timeout=15)
                    if foto.status_code == 200 and len(foto.content) > 2000:
                        with open(ruta_local, "wb") as f:
                            f.write(foto.content)
                        return ruta_local
        except Exception:
            continue
    return ""

def processar_excel(ruta_excel):
    df = pd.read_excel(ruta_excel, header=None)
    productes = []
    categoria_actual = "SELECCIÓ DE VIVER"

    for _, fila in df.iterrows():
        valors = [netejar_text(x) for x in fila.tolist()]
        no_buits = [v for v in valors if v != ""]
        if not no_buits:
            continue

        # Detectar capçalera de categoria
        if len(no_buits) == 1 and len(no_buits[0]) > 4 and not re.match(r"^\d{8,14}$", no_buits[0]):
            possible_cat = no_buits[0].upper()
            if not any(k in possible_cat for k in ["TARIFA", "CORMA", "PREU", "PÀGINA", "TOTAL"]):
                categoria_actual = possible_cat
            continue

        # Detectar EAN (8 a 14 dígits)
        ean = ""
        idx_ean = -1
        for idx, v in enumerate(valors):
            if re.match(r"^\d{8,14}$", v):
                ean = v
                idx_ean = idx
                break

        if not ean:
            continue

        resta = [v for i, v in enumerate(valors) if i > idx_ean and v != ""]
        if len(resta) < 2:
            continue

        nom_botanic = resta[0]
        pvp = 0.0
        detalls = []

        for item in resta[1:]:
            if re.match(r"^\d+([.,]\d{1,2})?\s*€?$", item):
                p = calcular_pvp(item)
                if p > 0:
                    pvp = p
            else:
                detalls.append(item)

        if pvp <= 0 or len(nom_botanic) < 3:
            continue

        detall_str = " • ".join(detalls[:2]) if detalls else "Format de viver"
        productes.append({
            "ean": ean,
            "categoria": categoria_actual,
            "nom_botanic": nom_botanic,
            "nom_comu": "",
            "detall": detall_str,
            "pvp": pvp,
            "imatge": ""
        })

    return productes

def main():
    fitxers_xls = glob.glob("*.xlsx") + glob.glob("data/*.xlsx") + glob.glob("tmp_corma/*.xlsx")
    if not fitxers_xls:
        print("No s'ha trobat cap fitxer Excel (.xlsx) per processar.")
        return

    ruta_excel = fitxers_xls[0]
    print(f"Processant tarifa: {ruta_excel}")
    cataleg = processar_excel(ruta_excel)

    sessio = iniciar_sessio_corma()
    fotos_trobades = 0

    for prod in cataleg:
        codi_curt = prod["detall"].split(" ")[0] if prod["detall"] else ""
        ruta_foto = descarregar_foto_corma(sessio, prod["ean"], codi_curt)
        if ruta_foto:
            prod["imatge"] = ruta_foto
            fotos_trobades += 1

    with open("data/cataleg.json", "w", encoding="utf-8") as f:
        json.dump(cataleg, f, ensure_ascii=False, indent=2)

    print(f"Catàleg generat: {len(cataleg)} plantes ({fotos_trobades} amb fotografia).")

if __name__ == "__main__":
    main()
