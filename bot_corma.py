import os
import re
import json
import math
import time
import pdfplumber
from playwright.sync_api import sync_playwright

os.makedirs("data", exist_ok=True)
os.makedirs("img/plantes", exist_ok=True)
os.makedirs("tmp_corma", exist_ok=True)

CORMA_USER = os.environ.get("CORMA_USER", "")
CORMA_PASS = os.environ.get("CORMA_PASS", "")

URL_PUBLICA = "https://corma.es" + "/ca/"
URL_INTRANET = "https://corma.es" + "/intranet/ca/"
URL_CERCA_BASE = "https://corma.es" + "/intranet/ca/cercar?controller=search&s="

CATEGORIES_VALIDES = {
    "PLANTAS MOTORAS", "SUGGERIMENTS", "PLANTA TEMPORADA", "VIVAÇ",
    "AROMÀTICA", "CACTUS I CRASSES", "ENFILADISSA", "ARBUSTIVA",
    "CONÍFERES", "PALMERES I PALMERIFORMES", "AQUÀTICA", "FRUITERS",
    "ARBRES", "PLANTER HORTÍCOLA", "PLANTA ANUAL", "GRAMÍNIES",
    "BAIX REQUERIMENT HÍDRIC", "INTERIOR", "HERBBIO", "MEDITERRANIA",
    "CHAMELEONIC", "GREEN DANCE", "SKYLIANA", "FLORS D'HIVERN",
    "PLANTA DE FLOR PRIMAVERA", "SANT JORDI", "DIA DE LA MARE",
    "DRY PARADISE", "DIPLADENIAS", "ROSALES", "THE MUSICALS",
    "MADUIXOTS", "COMPOSICIONS CORMA", "NORDIC AUTUM", "GOLDEN TIME"
}

def calcular_pvp(preu_text):
    try:
        net = re.sub(r"[^\d,.]", "", str(preu_text)).replace(",", ".")
        val = float(net)
        if val <= 0:
            return 0.0
        pvp = val * 2.1
        return round(math.ceil(pvp * 10) / 10, 2)
    except Exception:
        return 0.0

def netejar(txt):
    if not txt:
        return ""
    return re.sub(r"\s+", " ", str(txt)).strip()

def processar_pdf_corma(ruta_pdf):
    productes = []
    categoria_actual = "SELECCIÓ SETMANAL"
    eans_vistos = set()

    with pdfplumber.open(ruta_pdf) as pdf:
        for num_pag, pagina in enumerate(pdf.pages, start=1):
            text_linies = (pagina.extract_text() or "").split("\n")
            for linia in text_linies:
                l = netejar(linia)
                if not l:
                    continue

                # Detectar canvi de categoria (ex. AROMÀTICA, INTERIOR, FRUITERS...)
                l_upper = l.upper()
                if l_upper in CATEGORIES_VALIDES:
                    categoria_actual = l_upper
                    continue

                # Buscar línies amb EAN de 13 dígits i preu en €
                m_ean = re.search(r"\b(\d{13})\b", l)
                m_preus = re.findall(r"(\d+[.,]\d{2})\s*€", l)

                if m_ean and m_preus:
                    ean = m_ean.group(1)
                    if ean in eans_vistos:
                        continue

                    pvp = calcular_pvp(m_preus[0])
                    if pvp <= 0:
                        continue

                    # Tot el text abans del volum (ex. 8x4x5) i de l'EAN és Nom Botànic + Codi/Format
                    abans_ean = l[:m_ean.start()].strip()
                    # Treure el volum final tipus 8x4x5 o 15x4x6
                    abans_ean = re.sub(r"\b\d+x\d+x\d+\b\s*$", "", abans_ean).strip()

                    # Separar el nom botànic del codi curt en majúscules (ex. CYCLA 14, ABNOR 20L...)
                    m_codi = re.search(r"\b([A-Z0-9]{4,6}\s+.*)$", abans_ean)
                    if m_codi and m_codi.start() > 2:
                        nom_botanic = abans_ean[:m_codi.start()].strip()
                        detall = m_codi.group(1).strip()
                    else:
                        nom_botanic = abans_ean
                        detall = "Format de viver"

                    if len(nom_botanic) >= 3:
                        eans_vistos.add(ean)
                        productes.append({
                            "ean": ean,
                            "categoria": categoria_actual,
                            "nom_botanic": nom_botanic,
                            "nom_comu": "",
                            "detall": detall,
                            "pvp": pvp,
                            "imatge": ""
                        })

    return productes

def iniciar_sessio(page):
    print("1. Iniciant sessió a Corma...")
    page.goto(URL_PUBLICA, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(1500)

    btn_acces = page.query_selector("a:has-text('Acceso Cliente'), a:has-text('Accés Client'), .user-info a")

    if btn_acces:
        btn_acces.click()
        page.wait_for_timeout(1500)

    page.wait_for_selector("input[name='email']", timeout=30000)
    page.fill("input[name='email']", CORMA_USER)
    page.fill("input[name='password']", CORMA_PASS)
    page.click("button#submit-login, button[type='submit']")
    page.wait_for_timeout(3500)
    print("   Sessió iniciada.")

def obtenir_dades_fitxa(page, ean):
    ruta_local = "img/plantes/" + str(ean) + ".jpg"
    ja_te_foto = os.path.exists(ruta_local) and os.path.getsize(ruta_local) > 2000

    try:
        page.goto(URL_CERCA_BASE + str(ean), wait_until="domcontentloaded", timeout=15000)
        page.wait_for_timeout(1200)

        nom_comu = ""
        # Busquem el nom comú si apareix a la fitxa (ex. "Ciclamen de Pèrsia - CYCLA 14")
        text_pagina = page.inner_text("body")
        for linia in text_pagina.split("\n"):
            if " - " in linia and any(c.isdigit() for c in linia) and len(linia) < 65:
                nom_comu = linia.split(" - ")[0].strip()
                break

        if not ja_te_foto:
            # Revisem totes les imatges carregades a la pàgina de resultats
            imgs = page.query_selector_all("img")
            for img in imgs:
                src = img.get_attribute("data-full-size-image-url") or img.get_attribute("src") or ""
                src_lower = src.lower()
                # Filtrem només imatges reals de producte (descartant logos, icones, banners i sense foto)
                if src and ("/img/p/" in src_lower or "corma.es" in src_lower):
                    if not any(k in src_lower for k in ["no-picture", "default", "logo", "icon", "svg", "banner", "conf.png", "megamenu"]):
                        if src.startswith("/"):
                            src = "https://corma.es" + src
                        resp = page.request.get(src, timeout=12000)
                        if resp.ok:
                            dades = resp.body()
                            if len(dades) > 3000:
                                with open(ruta_local, "wb") as f:
                                    f.write(dades)
                                ja_te_foto = True
                                break

        return (ruta_local if ja_te_foto else ""), nom_comu
    except Exception:
        return (ruta_local if ja_te_foto else ""), ""

def netejar_fotos_antigues(eans_setmanals):
    eliminades = 0
    for arxiu in os.listdir("img/plantes"):
        if arxiu.endswith(".jpg"):
            ean_arxiu = arxiu.replace(".jpg", "")
            if ean_arxiu not in eans_setmanals:
                try:
                    os.remove(os.path.join("img/plantes", arxiu))
                    eliminades += 1
                except Exception:
                    pass
    if eliminades > 0:
        print("   Netejades " + str(eliminades) + " fotos de setmanes anteriors.")

def executar():
    if not CORMA_USER or not CORMA_PASS:
        print("AVÍS: Falten CORMA_USER o CORMA_PASS als Secrets de GitHub.")
        return

    inici = time.time()
    ruta_pdf = os.path.join("tmp_corma", "cataleg_setmanal.pdf")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()
        page.route("**/*.{css,woff,woff2,ttf,mp4}", lambda route: route.abort())

        iniciar_sessio(page)

        print("2. Descarregant el PDF del catàleg setmanal...")
        page.goto(URL_INTRANET, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(2000)

        descarregat = False
        enllacos = page.query_selector_all("a")
        for enllac in enllacos:
            href = (enllac.get_attribute("href") or "").lower()
            text = (enllac.inner_text() or "").lower()
            if ".pdf" in href or any(par in text for par in ["tarifa", "catàleg", "catalogo", "disponible", "pdf"]):
                try:
                    with page.expect_download(timeout=30000) as download_info:
                        enllac.click()
                    download = download_info.value
                    download.save_as(ruta_pdf)
                    descarregat = True
                    print("   PDF descarregat correctament.")
                    break
                except Exception:
                    continue

        cataleg = []
        if descarregat and os.path.exists(ruta_pdf):
            cataleg = processar_pdf_corma(ruta_pdf)
            print("   Extrets " + str(len(cataleg)) + " articles únics del PDF setmanal.")

        ruta_json = "data/cataleg.json"
        if not cataleg and os.path.exists(ruta_json):
            print("   Mantenint dades prèvies de data/cataleg.json...")
            with open(ruta_json, "r", encoding="utf-8") as f:
                cataleg = json.load(f)

        if not cataleg:
            print("ERROR: No s'han pogut obtenir dades del PDF.")
            browser.close()
            return

        print("3. Descarregant fotografies per EAN del catàleg setmanal...")
        eans_setmanals = set(str(prod.get("ean", "")) for prod in cataleg if prod.get("ean"))
        amb_foto = 0
        noves = 0

        for prod in cataleg:
            ean = str(prod.get("ean", ""))
            if not ean:
                continue

            ruta_local = "img/plantes/" + ean + ".jpg"
            if os.path.exists(ruta_local) and os.path.getsize(ruta_local) > 2000:
                prod["imatge"] = ruta_local
                amb_foto += 1
                continue

            ruta_foto, nom_comu = obtenir_dades_fitxa(page, ean)
            noves += 1

            if ruta_foto:
                prod["imatge"] = ruta_foto
                amb_foto += 1

            if nom_comu and not prod.get("nom_comu"):
                prod["nom_comu"] = nom_comu

            if noves >= 250:
                print("   Assolit límit segur de 250 consultes per aquesta tanda. Desant progrés...")
                break

        with open(ruta_json, "w", encoding="utf-8") as f:
            json.dump(cataleg, f, ensure_ascii=False, indent=2)

        netejar_fotos_antigues(eans_setmanals)
        print("4. Finalitzat en " + str(int(time.time() - inici)) + "s! Plantes: " + str(len(cataleg)) + " (" + str(amb_foto) + " amb imatge).")
        browser.close()

if __name__ == "__main__":
    executar()

