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
        for pagina in pdf.pages:
            text_linies = (pagina.extract_text() or "").split("\n")
            for linia in text_linies:
                l = netejar(linia)
                if not l:
                    continue

                l_upper = l.upper()
                if l_upper in CATEGORIES_VALIDES:
                    categoria_actual = l_upper
                    continue

                m_ean = re.search(r"\b(\d{13})\b", l)
                m_preus = re.findall(r"(\d+[.,]\d{2})\s*€", l)

                if m_ean and m_preus:
                    ean = m_ean.group(1)
                    if ean in eans_vistos:
                        continue

                    pvp = calcular_pvp(m_preus[0])
                    if pvp <= 0:
                        continue

                    abans_ean = l[:m_ean.start()].strip()
                    abans_ean = re.sub(r"\b\d+x\d+x\d+\b\s*$", "", abans_ean).strip()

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
        text_pagina = page.inner_text("body")
        for linia in text_pagina.split("\n"):
            if " - " in linia and any(c.isdigit() for c in linia) and len(linia) < 65:
                nom_comu = linia.split(" - ")[0].strip()
                break

        if not ja_te_foto:
            imgs = page.query_selector_all("img")
            for img in imgs:
                src = img.get_attribute("data-full-size-image-url") or img.get_attribute("src") or ""
                src_lower = src.lower()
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

def unificar_fotos_mateixa_especie(cataleg):
    fotos_per_especie = {}
    for prod in cataleg:
        img = prod.get("imatge", "")
        nom = prod.get("nom_botanic", "").strip().upper()
        parts = nom.split()
        especie_base = " ".join(parts[:2]) if len(parts) >= 2 else nom
        if img and os.path.exists(img) and especie_base and especie_base not in fotos_per_especie:
            fotos_per_especie[especie_base] = img

    reutilitzades = 0
    for prod in cataleg:
        if not prod.get("imatge"):
            nom = prod.get("nom_botanic", "").strip().upper()
            parts = nom.split()
            especie_base = " ".join(parts[:2]) if len(parts) >= 2 else nom
            if especie_base in fotos_per_especie:
                prod["imatge"] = fotos_per_especie[especie_base]
                reutilitzades += 1

    if reutilitzades > 0:
        print("   Unificades " + str(reutilitzades) + " fotos aprofitant imatges de la mateixa espècie.")

def executar():
    if not CORMA_USER or not CORMA_PASS:
        print("AVÍS: Falten CORMA_USER o CORMA_PASS als Secrets de GitHub.")
        return

    inici = time.time()
    ruta_pdf = os.path.join("tmp_corma", "cataleg_setmanal.pdf")
    ruta_json = "data/cataleg.json"
    ruta_estat = "data/estat_actualitzacio.json"

    # Comprovem si ja estem a mig processar fascicles d'aquesta setmana
    en_curs = False
    if os.path.exists(ruta_estat) and os.path.exists(ruta_json):
        try:
            with open(ruta_estat, "r", encoding="utf-8") as f:
                estat_previ = json.load(f)
            if not estat_previ.get("completat", True):
                en_curs = True
        except Exception:
            pass

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(accept_downloads=True)
        page = context.new_page()
        page.route("**/*.{css,woff,woff2,ttf,mp4}", lambda route: route.abort())

        iniciar_sessio(page)

        cataleg = []
        if en_curs:
            print("2. Continuant fascicles en curs des de data/cataleg.json...")
            with open(ruta_json, "r", encoding="utf-8") as f:
                cataleg = json.load(f)
        else:
            print("2. Descarregant nou PDF del catàleg setmanal...")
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

            if descarregat and os.path.exists(ruta_pdf):
                cataleg = processar_pdf_corma(ruta_pdf)
                print("   Extrets " + str(len(cataleg)) + " articles únics del PDF setmanal.")

            if not cataleg and os.path.exists(ruta_json):
                print("   Mantenint dades prèvies de data/cataleg.json...")
                with open(ruta_json, "r", encoding="utf-8") as f:
                    cataleg = json.load(f)

        if not cataleg:
            print("ERROR: No s'han pogut obtenir dades del PDF.")
            browser.close()
            return

        print("3. Processant fotografies per fascicles de 250 plantes...")
        eans_setmanals = set(str(prod.get("ean", "")) for prod in cataleg if prod.get("ean"))
        total_plantes = len(cataleg)
        FASCICLE_MIDA = 250

        ja_processades = 0
        amb_foto = 0
        noves_en_fascicle = 0

        for prod in cataleg:
            ean = str(prod.get("ean", ""))
            if not ean:
                continue

            ruta_local = "img/plantes/" + ean + ".jpg"
            if os.path.exists(ruta_local) and os.path.getsize(ruta_local) > 2000:
                prod["imatge"] = ruta_local
                prod["revisada"] = True
                amb_foto += 1
                ja_processades += 1
                continue

            if prod.get("revisada"):
                ja_processades += 1
                continue

            if noves_en_fascicle >= FASCICLE_MIDA:
                continue

            ruta_foto, nom_comu = obtenir_dades_fitxa(page, ean)
            prod["revisada"] = True
            noves_en_fascicle += 1
            ja_processades += 1

            if ruta_foto:
                prod["imatge"] = ruta_foto
                amb_foto += 1
            if nom_comu and not prod.get("nom_comu"):
                prod["nom_comu"] = nom_comu

            if noves_en_fascicle % 50 == 0:
                print("   ... " + str(noves_en_fascicle) + "/" + str(FASCICLE_MIDA) + " del fascicle actual revisades")

        unificar_fotos_mateixa_especie(cataleg)

        with open(ruta_json, "w", encoding="utf-8") as f:
            json.dump(cataleg, f, ensure_ascii=False, indent=2)

        pendents = total_plantes - ja_processades
        num_fascicle = math.ceil(ja_processades / FASCICLE_MIDA)
        total_fascicles = math.ceil(total_plantes / FASCICLE_MIDA)
        percentatge = int((ja_processades / total_plantes) * 100) if total_plantes else 100

        estat = {
            "completat": pendents <= 0,
            "fascicle_actual": num_fascicle,
            "total_fascicles": total_fascicles,
            "processades": ja_processades,
            "total": total_plantes,
            "amb_foto": amb_foto,
            "percentatge": percentatge
        }
        with open(ruta_estat, "w", encoding="utf-8") as f:
            json.dump(estat, f, ensure_ascii=False, indent=2)

        if pendents > 0:
            print("📦 FASCICLE " + str(num_fascicle) + "/" + str(total_fascicles) + " COMPLETAT (" + str(percentatge) + "%) en " + str(int(time.time() - inici)) + "s. Queden " + str(pendents) + " plantes per al següent fascicle.")
        else:
            netejar_fotos_antigues(eans_setmanals)
            print("🎉 CATÀLEG SETMANAL 100% COMPLETAT en " + str(int(time.time() - inici)) + "s! (" + str(amb_foto) + " plantes amb foto de " + str(total_plantes) + ").")

        browser.close()

if __name__ == "__main__":
    executar()
