import os
import re
import json
import math
import pdfplumber
from playwright.sync_api import sync_playwright

CORMA_USER = os.environ.get("CORMA_USER")
CORMA_PASS = os.environ.get("CORMA_PASS")

def calcular_pvp(preu_cost):
    if preu_cost < 1.0:
        pvp = preu_cost * 2.8
    elif preu_cost < 5.0:
        pvp = preu_cost * 2.4
    else:
        pvp = preu_cost * 2.1
    
    enter = math.floor(pvp)
    decimals = pvp - enter
    if decimals <= 0.45:
        return round(enter + 0.50, 2)
    else:
        return round(enter + 0.90, 2)

def main():
    os.makedirs("data", exist_ok=True)
    pdf_path = "data/disponible.pdf"
    productes = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--disable-blink-features=AutomationControlled"]
        )
        context = browser.new_context(
            locale="ca-ES",
            viewport={"width": 1440, "height": 900},
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
        )
        page = context.new_page()

        # 1. Anar a la pàgina exacta d'inici de sessió (amb www.)
        url_login = "https://corma.es" + "/intranet/ca/inici%20de%20sessi%C3%B3"
        page.goto(url_login, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)

        # Clicar el botó "Accept" o "Acceptar" de les galetes
        try:
            page.locator('button:visible:has-text("Accept"), a:visible:has-text("Accept")').first.click(timeout=4000)
            page.wait_for_timeout(1000)
        except Exception:
            pass

        # Omplir la primera casella del formulari (sigui en català o castellà) i la contrasenya
        form = page.locator('form:has(input[type="password"])').first
        form.locator('input[type="text"], input[type="email"]').first.fill(CORMA_USER)
        form.locator('input[type="password"]').first.fill(CORMA_PASS)
        form.locator('button[type="submit"], input[type="submit"]').first.click()
        page.wait_for_timeout(5000)

        # 2. Diagnòstic i clic a "Disponible semanal"
        print("URL actual després de login:", page.url)
        boto_pdf = page.locator('text=/Disponible/i >> visible=true').first
        boto_pdf.scroll_into_view_if_needed()
        print("HTML del botó trobat:", boto_pdf.evaluate("el => el.outerHTML"))

        pdf_descarregat = False

        def guardar_resposta_pdf(response):
            nonlocal pdf_descarregat
            url_r = response.url
            ct = response.headers.get("content-type", "").lower()
            if any(k in url_r.lower() for k in ["pdf", "disponible", "export", "print", "download"]) or "pdf" in ct:
                print(f"Resposta detectada: {url_r} | Type: {ct} | Status: {response.status}")
            if ("application/pdf" in ct or ".pdf" in url_r.lower() or "octet-stream" in ct) and not pdf_descarregat:
                try:
                    dades = response.body()
                    if dades and len(dades) > 1000:
                        with open(pdf_path, "wb") as f:
                            f.write(dades)
                        pdf_descarregat = True
                except Exception as err:
                    print("Error llegint cos resposta:", err)

        page.on("response", guardar_resposta_pdf)
        context.on("page", lambda nova_p: nova_p.on("response", guardar_resposta_pdf))

        try:
            with page.expect_download(timeout=35000) as download_info:
                boto_pdf.click(force=True)
            download = download_info.value
            print("Descàrrega capturada:", download.suggested_filename)
            download.save_as(pdf_path)
            pdf_descarregat = True
        except Exception as e:
            print("Avís expect_download:", e)
            for _ in range(20):
                if pdf_descarregat:
                    break
                page.wait_for_timeout(1000)

        if not pdf_descarregat or not os.path.exists(pdf_path):
            raise RuntimeError("No s'ha pogut capturar el PDF després de clicar Disponible semanal.")

        # 3. Extreure dades del PDF
        categoria_actual = "GENERAL"
        categories_valides = [
            "PLANTAS MOTORAS", "SUGGERIMENTS", "PLANTA TEMPORADA", "VIVAÇ",
            "AROMÀTICA", "CACTUS I CRASSES", "ENFILADISSA", "ARBUSTIVA",
            "CONÍFERES", "PALMERES I PALMERIFORMES", "AQUÀTICA", "FRUITERS",
            "ARBRES", "PLANTER HORTÍCOLA", "PLANTA ANUAL", "GRAMÍNIES",
            "BAIX REQUERIMENT HÍDRIC", "INTERIOR"
        ]

        with pdfplumber.open(pdf_path) as pdf:
            for pagina in pdf.pages:
                text = pagina.extract_text()
                if not text:
                    continue
                for linia in text.split("\n"):
                    linia_neta = linia.strip()
                    if linia_neta in categories_valides:
                        categoria_actual = linia_neta
                        continue
                    
                    match_ean = re.search(r'\b(84\d{11})\b', linia_neta)
                    match_preus = re.findall(r'(\d+,\d{2})\s*€', linia_neta)
                    
                    if match_ean and match_preus:
                        ean = match_ean.group(1)
                        cost = float(match_preus[0].replace(",", "."))
                        pvp = calcular_pvp(cost)
                        
                        abans_ean = linia_neta[:match_ean.start()].strip()
                        parts = re.split(r'\s+(?=[A-Z0-9]{4,6}\s)', abans_ean, maxsplit=1)
                        nom_botanic = parts[0].strip()
                        detall = parts[1].strip() if len(parts) > 1 else ""
                        detall = re.sub(r'\s+\d+x\d+x\d+$', '', detall)

                        productes.append({
                            "ean": ean,
                            "categoria": categoria_actual,
                            "nom_botanic": nom_botanic,
                            "detall": detall,
                            "cost": cost,
                            "pvp": pvp,
                            "imatge": "",
                            "nom_comu": ""
                        })

        vistos = set()
        unics = []
        for prod in productes:
            if prod["ean"] not in vistos:
                vistos.add(prod["ean"])
                unics.append(prod)

        # 4. Cercar imatge i nom comú per EAN a Corma
        url_base_cerca = "https://corma.es" + "/intranet/ca/cercar?controller=search&s="
        for prod in unics:
            try:
                page.goto(url_base_cerca + prod["ean"], wait_until="domcontentloaded", timeout=15000)
                img_el = page.query_selector(".product-thumbnail img, .product-cover img")
                if img_el:
                    prod["imatge"] = img_el.get_attribute("src") or ""
                sub_el = page.query_selector(".product-description h2, .product-title")
                if sub_el:
                    prod["nom_comu"] = sub_el.inner_text().strip()
            except Exception:
                pass

        browser.close()

    with open("data/cataleg.json", "w", encoding="utf-8") as f:
        json.dump(unics, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
