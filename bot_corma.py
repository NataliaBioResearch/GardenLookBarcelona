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

        # 2. Clicar "Disponible semanal" i descarregar el PDF mitjançant context.request
        page.wait_for_timeout(2000)
        boto_pdf = page.locator('text=/Disponible/i >> visible=true').first
        boto_pdf.scroll_into_view_if_needed()

        url_pdf_final = None

        def detectar_peticio_pdf(req):
            nonlocal url_pdf_final
            if "servepdf" in req.url.lower():
                url_pdf_final = req.url

        def detectar_resposta_pdf(res):
            nonlocal url_pdf_final
            ct = res.headers.get("content-type", "").lower()
            if "servepdf" in res.url.lower() or "application/pdf" in ct:
                url_pdf_final = res.url

        page.on("request", detectar_peticio_pdf)
        page.on("response", detectar_resposta_pdf)
        boto_pdf.click()

        # Esperar fins a 60 segons a que el servidor de Corma generi l'enllaç servePdf
        for _ in range(60):
            if url_pdf_final:
                break
            page.wait_for_timeout(1000)

        if not url_pdf_final:
            raise RuntimeError("No s'ha detectat la URL del PDF servePdf.")

        # Descarregar directament el PDF fent servir les galetes de sessió del context
        resposta_pdf = context.request.get(url_pdf_final, timeout=60000)
        with open(pdf_path, "wb") as f:
            f.write(resposta_pdf.body())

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

                # 4. Cercar imatge i nom comú per EAN a Corma (només si hi ha coincidència real)
        url_base_cerca = "https://corma.es" + "/intranet/ca/cercar?controller=search&s="
        for prod in unics:
            try:
                page.goto(url_base_cerca + prod["ean"], wait_until="domcontentloaded", timeout=15000)
                if page.locator("#products .product-miniature").count() == 1:
                    img_el = page.query_selector("#products .product-thumbnail img")
                    if img_el:
                        src = img_el.get_attribute("src") or ""
                        if "echgr-40" not in src or "ECHGR" in prod["detall"]:
                            prod["imatge"] = src
                    sub_el = page.query_selector("#products .product-title")
                    if sub_el:
                        prod["nom_comu"] = sub_el.inner_text().strip()
            except Exception:
                pass

        browser.close()

    with open("data/cataleg.json", "w", encoding="utf-8") as f:
        json.dump(unics, f, ensure_ascii=False, indent=2)

if __name__ == "__main__":
    main()
