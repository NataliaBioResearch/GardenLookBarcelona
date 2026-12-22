import os
import re
import json
import glob
import math
import pandas as pd
from playwright.sync_api import sync_playwright

# Configuració de directoris i credencials
os.makedirs("data", exist_ok=True)
os.makedirs("img/plantes", exist_ok=True)
os.makedirs("tmp_corma", exist_ok=True)

CORMA_USER = os.environ.get("CORMA_USER", "")
CORMA_PASS = os.environ.get("CORMA_PASS", "")

# Fórmula PVP (multiplica el preu base per 2,1 i arrodoneix a 0,10 €)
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

def processar_excel_corma(ruta_excel):
    df = pd.read_excel(ruta_excel, header=None)
    productes = []
    categoria_actual = "SELECCIÓ DE VIVER"

    for _, fila in df.iterrows():
        valors = [netejar_text(x) for x in fila.tolist()]
        no_buits = [v for v in valors if v != ""]
        if not no_buits:
            continue

        # Detectar capçalera de categoria (files amb un sol text llarg en majúscules sense EAN)
        if len(no_buits) == 1 and len(no_buits[0]) > 4 and not re.match(r"^\d{8,14}$", no_buits[0]):
            possible_cat = no_buits[0].upper()
            if not any(k in possible_cat for k in ["TARIFA", "CORMA", "PREU", "PÀGINA", "TOTAL"]):
                categoria_actual = possible_cat
            continue

        # Buscar codi EAN (8 a 14 dígits) a la fila
        ean = ""
        idx_ean = -1
        for idx, v in enumerate(valors):
            if re.match(r"^\d{8,14}$", v):
                ean = v
                idx_ean = idx
                break

        if not ean:
            continue

        # Extreure nom botànic, detall/format i preu base
        resta = [v for i, v in enumerate(valors) if i > idx_ean and v != ""]
        if len(resta) < 2:
            continue

        nom_botanic = resta[0]
        preu_base = 0.0
        detalls = []

        for item in resta[1:]:
            if re.match(r"^\d+([.,]\d{1,2})?\s*€?$", item):
                p = calcular_pvp(item)
                if p > 0:
                    preu_base = p
            else:
                detalls.append(item)

        if preu_base <= 0 or len(nom_botanic) < 3:
            continue

        detall_str = " • ".join(detalls[:2]) if detalls else "Format de viver"
        productes.append({
            "ean": ean,
            "categoria": categoria_actual,
            "nom_botanic": nom_botanic,
            "nom_comu": "",
            "detall": detall_str,
            "pvp": preu_base,
            "imatge": ""
        })

    return productes

def descarregar_foto_planta(page, ean, codi_curt):
    ruta_local = f"img/plantes/{ean}.jpg"
    # Si ja existeix d'una setmana anterior i pesa més de 2 KB, no la tornem a baixar
    if os.path.exists(ruta_local) and os.path.getsize(ruta_local) > 2000:
        return ruta_local

    for terme in [ean, codi_curt]:
        if not terme or len(terme) < 4:
            continue
        try:
            url_cerca = f"https://corma.es{terme}"
            page.goto(url_cerca, wait_until="domcontentloaded", timeout=15000)
            img_el = page.query_selector(".product-thumbnail img, .thumbnail-container img, .product-cover img")
            if img_el:
                src = img_el.get_attribute("data-full-size-image-url") or img_el.get_attribute("src")
                if src and "no-picture" not in src and "default" not in src:
                    resp = page.request.get(src, timeout=15000)
                    if resp.ok:
                        dades = resp.body()
                        if len(dades) > 2000:
                            with open(ruta_local, "wb") as f:
                                f.write(dades)
                            return ruta_local
        except Exception:
            continue
    return ""

def executar():
    if not CORMA_USER or not CORMA_PASS:
        print("AVÍS: Falten CORMA_USER o CORMA_PASS als Secrets de GitHub.")
        return

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()

        print("1. Iniciant sessió a la intranet de Corma...")
        page.goto("https://corma.es", wait_until="networkidle", timeout=30000)
        page.fill("input[name='email']", CORMA_USER)
        page.fill("input[name='password']", CORMA_PASS)
        page.click("button#submit-login, button[type='submit']")
        page.wait_for_load_state("networkidle", timeout=30000)

        print("2. Cercant l'arxiu Excel de tarifa setmanal...")
        page.goto("https://corma.es", wait_until="networkidle", timeout=30000)

        ruta_excel = ""
        enllacos = page.query_selector_all("a[href*='.xls'], a[href*='tarifa'], a[href*='disponible']")
        for enllac in enllacos:
            href = (enllac.get_attribute("href") or "").lower()
            text = (enllac.inner_text() or "").lower()
            if ".xls" in href or "excel" in text or "tarifa" in text:
                try:
                    with page.expect_download(timeout=20000) as download_info:
                        enllac.click()
                    download = download_info.value
                    ruta_excel = os.path.join("tmp_corma", download.suggested_filename)
                    download.save_as(ruta_excel)
                    print(f"   Tarifa descarregada: {ruta_excel}")
                    break
                except Exception:
                    continue

        if not ruta_excel:
            # Si ja hi ha un Excel pujat manualment a la carpeta data/ o arrel, l'aprofita
            locals_xls = glob.glob("*.xlsx") + glob.glob("data/*.xlsx")
            if locals_xls:
                ruta_excel = locals_xls[0]
                print(f"   Usant Excel local trobat: {ruta_excel}")

        if not ruta_excel:
            print("ERROR: No s'ha pogut localitzar l'arxiu Excel de tarifa.")
            browser.close()
            return

        print("3. Processant plantes i calculant PVP...")
        cataleg = processar_excel_corma(ruta_excel)
        print(f"   S'han llegit {len(cataleg)} plantes del catàleg.")

        print("4. Descarregant fotografies reals de les plantes...")
        fotos_noves = 0
        for idx, prod in enumerate(cataleg):
            codi_curt = prod["detall"].split(" ")[0] if prod["detall"] else ""
            ruta_foto = descarregar_foto_planta(page, prod["ean"], codi_curt)
            if ruta_foto:
                prod["imatge"] = ruta_foto
                fotos_noves += 1
            if (idx + 1) % 50 == 0:
                print(f"   Revisades {idx + 1}/{len(cataleg)} plantes ({fotos_noves} amb foto)...")

        with open("data/cataleg.json", "w", encoding="utf-8") as f:
            json.dump(cataleg, f, ensure_ascii=False, indent=2)

        print(f"5. Procés finalitzat! Guardades {len(cataleg)} plantes ({fotos_noves} amb imatge) a data/cataleg.json.")
        browser.close()

if __name__ == "__main__":
    executar()
