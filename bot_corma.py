import os
import json
from playwright.sync_api import sync_playwright

os.makedirs("img/plantes", exist_ok=True)

CORMA_USER = os.environ.get("CORMA_USER", "")
CORMA_PASS = os.environ.get("CORMA_PASS", "")

URL_PUBLICA = "https://corma.es" + "/ca/"
URL_CERCA_BASE = "https://corma.es" + "/intranet/ca/cercar?controller=search&s="

def iniciar_sessio(page):
    print("1. Accedint a Corma i iniciant sessió de client...")
    page.goto(URL_PUBLICA, wait_until="domcontentloaded", timeout=60000)
    page.wait_for_timeout(2000)

    # Clicar el botó "Accés Clients" si és visible
    btn_acces = page.query_selector("a:has-text('Accés Clients'), .user-info a")
    if btn_acces:
        btn_acces.click()
        page.wait_for_timeout(2000)

    page.wait_for_selector("input[name='email']", timeout=30000)
    page.fill("input[name='email']", CORMA_USER)
    page.fill("input[name='password']", CORMA_PASS)
    page.click("button#submit-login, button[type='submit']")
    page.wait_for_timeout(4000)
    print("   Sessió iniciada correctament.")

def obtenir_dades_fitxa(page, ean):
    ruta_local = "img/plantes/" + str(ean) + ".jpg"
    ja_te_foto = os.path.exists(ruta_local) and os.path.getsize(ruta_local) > 2000

    try:
        page.goto(URL_CERCA_BASE + str(ean), wait_until="domcontentloaded", timeout=20000)
        # Esperem que carregui el resultat de cerca
        targeta = page.query_selector(".product-miniature, .product-container, article")
        if not targeta:
            return (ruta_local if ja_te_foto else ""), ""

        # Intentar extreure el nom comú en català (ex. "Ciclamen de Pèrsia")
        nom_comu = ""
        sub_el = targeta.query_selector("p, .product-description-short, small")
        if sub_el:
            txt = sub_el.inner_text().strip()
            if " - " in txt:
                nom_comu = txt.split(" - ")[0].strip()

        # Descarregar la imatge si encara no la tenim
        if not ja_te_foto:
            imgs = targeta.query_selector_all("img")
            for img in imgs:
                src = img.get_attribute("data-full-size-image-url") or img.get_attribute("src") or ""
                if src and not any(k in src.lower() for k in ["no-picture", "default", "logo", "icon", "svg"]):
                    resp = page.request.get(src, timeout=15000)
                    if resp.ok:
                        dades = resp.body()
                        if len(dades) > 2500:
                            with open(ruta_local, "wb") as f:
                                f.write(dades)
                            ja_te_foto = True
                            break

        return (ruta_local if ja_te_foto else ""), nom_comu
    except Exception:
        return (ruta_local if ja_te_foto else ""), ""

def executar():
    if not CORMA_USER or not CORMA_PASS:
        print("AVÍS: Falten CORMA_USER o CORMA_PASS als Secrets de GitHub.")
        return

    ruta_json = "data/cataleg.json"
    if not os.path.exists(ruta_json):
        print("ERROR: No s'ha trobat data/cataleg.json")
        return

    with open(ruta_json, "r", encoding="utf-8") as f:
        cataleg = json.load(f)

    print("S'han carregat " + str(len(cataleg)) + " plantes de data/cataleg.json.")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        context = browser.new_context()
        page = context.new_page()

        iniciar_sessio(page)

        amb_foto = 0
        # Processem fins a 450 plantes noves per execució per mantenir el temps curt (les que ja tenen foto passen al vol)
        consultes_fetes = 0

        for idx, prod in enumerate(cataleg):
            ean = prod.get("ean", "")
            if not ean:
                continue

            ruta_local = "img/plantes/" + str(ean) + ".jpg"
            if os.path.exists(ruta_local) and os.path.getsize(ruta_local) > 2000:
                prod["imatge"] = ruta_local
                amb_foto += 1
                continue

            if consultes_fetes >= 450:
                continue

            ruta_foto, nom_comu = obtenir_dades_fitxa(page, ean)
            consultes_fetes += 1

            if ruta_foto:
                prod["imatge"] = ruta_foto
                amb_foto += 1
            if nom_comu and not prod.get("nom_comu"):
                prod["nom_comu"] = nom_comu

            if consultes_fetes % 50 == 0:
                print("   Consultades " + str(consultes_fetes) + " fitxes noves (" + str(amb_foto) + " fotos en total)...")
                with open(ruta_json, "w", encoding="utf-8") as f:
                    json.dump(cataleg, f, ensure_ascii=False, indent=2)

        with open(ruta_json, "w", encoding="utf-8") as f:
            json.dump(cataleg, f, ensure_ascii=False, indent=2)

        print("Procés completat! Total plantes amb foto al catàleg: " + str(amb_foto) + " / " + str(len(cataleg)))
        browser.close()

if __name__ == "__main__":
    executar()
