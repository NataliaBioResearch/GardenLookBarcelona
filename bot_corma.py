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
        browser = p.chromium.launch(headless=True)
        context = browser.new_context(locale="ca-ES", viewport={"width": 1440, "height": 900})
        page = context.new_page()

        # 1. Anar directament a la intranet en català (amb www.)
        url_intranet = "https://corma.es" + "/intranet/ca/"
        page.goto(url_intranet, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(3000)

        # Clicar només el botó "Acceptar" de les galetes si és visible
        try:
            page.locator('button:visible:has-text("Acceptar"), a:visible:has-text("Acceptar")').first.click(timeout=5000)
            page.wait_for_timeout(1000)
        except Exception:
            pass

        # Si el formulari està amagat sota "Inici de sessió" o "El meu compte", l'obrim
        if page.locator('input[type="password"]:visible').count() == 0:
            try:
                page.locator('a:visible:has-text("Inici de sessió"), a:visible:has-text("Accés Clients"), a:visible:has-text("El meu compte")').first.click(timeout=5000)
                page.wait_for_timeout(2000)
            except Exception:
                pass

        # Omplir "Nom d'usuari" i "Contrasenya" pel seu text d'etiqueta exacte
        page.get_by_label("Nom d'usuari").first.fill(CORMA_USER)
        page.get_by_label("Contrasenya").first.fill(CORMA_PASS)
        page.locator('button:visible:has-text("Entreu"), button[type="submit"]:visible').first.click()
        page.wait_for_timeout(5000)

        # 2. Buscar qualsevol element visible que contingui "Disponible" i descarregar el PDF
        boto_pdf = page.locator('text=/Disponible/i >> visible=true').first
        boto_pdf.scroll_into_view_if_needed()

        with page.expect_download(timeout=30000) as download_info:
            boto_pdf.click()
        download = download_info.value
        download.save_as(pdf_path)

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
