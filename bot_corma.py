import os
import re
import json
import math
import time
import glob
import shutil
from datetime import datetime, timezone

import requests
import pdfplumber
from playwright.sync_api import sync_playwright

# ==============================================================================
# [BLOC 1: CONFIGURACIÓ DE MARGES, CREDENCIALS I DICCIONARI]
# ==============================================================================
MARGE_MULTIPLICADOR = 2.1
DIR_FOTOS = "img/plantes"
DIR_PROPIES = "img/plantes_propies"
DIR_PENDENTS = "img/imatges_pendents"
DIR_TMP = "tmp_descarga"
RUTA_CATALEG = "data/cataleg.json"
RUTA_CATALEG_ANTERIOR = "data/cataleg_anterior.json"

CORMA_USER = os.environ.get("CORMA_USER", "").strip()
CORMA_PASS = os.environ.get("CORMA_PASS", "").strip()

TRADUCCIONS_DIRECTES = {
    "ECHINOCACTUS GRUSONII": "Seient de sogra",
    "PELARGONIUM": "Gerani",
    "VIOLA CORNUTA": "Pensament",
    "VIOLA X WITROCKIANA": "Pensament",
    "OSTEOSPERMUM": "Margarida de botó",
    "PICEA": "Avet",
    "ABIES": "Avet",
    "ALOE VERA": "Àloe vera",
    "ALOE BARBADENSIS": "Àloe vera",
    "MONSTERA DELICIOSA": "Costella d'Adam",
    "SANSEVIERIA TRIFASCIATA": "Llengua de sogra",
    "SANSEVIERIA": "Llengua de sogra",
    "ZAMIOCULCAS ZAMIIFOLIA": "Zamioculca",
    "SPATHIPHYLLUM": "Lliri de la pau",
    "EPIPREMNUM AUREUM": "Pothos",
    "CHLOROPHYTUM COMOSUM": "Cinta",
    "NEPHROLEPIS EXALTATA": "Falguera d'interior",
    "FICUS ELASTICA": "Ficus de cautxú",
    "FICUS LYRATA": "Ficus lira",
    "FICUS BENJAMINA": "Ficus benjamina",
    "LAVANDULA DENTATA": "Lavanda dentada",
    "LAVANDULA ANGUSTIFOLIA": "Lavanda fina",
    "ROSMARINUS OFFICINALIS": "Romaní",
    "SALVIA ROSMARINUS": "Romaní",
    "THYMUS VULGARIS": "Farigola",
    "ORIGANUM VULGARE": "Orenga",
    "SALVIA OFFICINALIS": "Sàlvia",
    "MENTHA SPICATA": "Menta",
    "OCIMUM BASILICUM": "Alfàbrega",
    "CITRUS LIMON": "Llimoner",
    "CITRUS MITIS": "Calamondí",
    "OLEA EUROPAEA": "Olivera",
    "BOUGAINVILLEA": "Buganvíl·lia",
    "JASMINUM": "Gessamí",
    "TRACHELOSPERMUM JASMINOIDES": "Fals gessamí",
    "STRELITZIA NICOLAI": "Ocell del paradís gegant",
    "STRELITZIA REGINAE": "Ocell del paradís",
    "PLATYCERIUM": "Banya de cérvol",
    "LITHOPS": "Planta pedra",
    "DIONAEA MUSCIPULA": "Venus atrapamosques",
    "AEONIUM ARBOREUM": "Aeonium arbori",
    "HIBISCUS ROSA-SINENSIS": "Hibisc",
    "DRACAENA": "Dràcena",
    "STIPA TENUISSIMA": "Pèl d'àngel (Stipa)",
    "GAURA LINDHEIMERI": "Gaura",
    "ERIGERON KARVINSKIANUS": "Margarida de mur",
    "TEUCRIUM FRUTICANS": "Olivella (Teucrium)"
}

PARAULES_CACTUS = [
    "ECHINOCACTUS", "OPUNTIA", "MAMMILLARIA", "FEROCACTUS", "CEREUS",
    "PACHYCEREUS", "ECHINOPSIS", "GYMNOCALYCIUM", "ASTROPHYTUM", "AGAVE",
    "YUCCA", "ALOE", "ECHEVERIA", "CRASSULA", "HAWORTHIA", "AEONIUM",
    "SEMPERVIVUM", "SENECIO", "KALANCHOE", "LITHOPS", "CACTUS"
]

CORRECCIONS_NOMS_BOTANICS = (
    (r"\bATHYRIiUM\b", "Athyrium"),
    (r"\bPUPUREA\b", "purpurea"),
    (r"\bHELYCHRISUM\b", "Helichrysum"),
)

# ==============================================================================
# [BLOC 2: DESCÀRREGA AUTOMÀTICA DEL PDF DE DISPONIBILITAT AMB PLAYWRIGHT]
# ==============================================================================
def descarregar_pdf_automatic():
    if not CORMA_USER or not CORMA_PASS:
        print("⚠️ No s'han configurat CORMA_USER / CORMA_PASS. Buscant PDF local...")
        return None

    os.makedirs(DIR_TMP, exist_ok=True)
    ruta_pdf_descarregat = None

    with sync_playwright() as p:
        navegador = p.chromium.launch(headless=True)
        context = navegador.new_context(accept_downloads=True)
        pagina = context.new_page()

        try:
            print("🌐 Connectant al portal de viver...")
            pagina.goto("https://corma.es", timeout=45000)
            if pagina.locator("input[type='password']").count() > 0:
                pagina.fill("input[type='email'], input[name='email'], input[type='text']", CORMA_USER)
                pagina.fill("input[type='password']", CORMA_PASS)
                pagina.click("button[type='submit'], input[type='submit']")
                pagina.wait_for_load_state("networkidle", timeout=30000)

            boto_pdf = pagina.locator("text=Disponible setmanal").first
            if boto_pdf.count() > 0:
                with pagina.expect_download(timeout=45000) as download_info:
                    boto_pdf.click()
                descarga = download_info.value
                ruta_pdf_descarregat = os.path.join(DIR_TMP, "disponible_setmanal.pdf")
                descarga.save_as(ruta_pdf_descarregat)
                print("✅ PDF 'Disponible setmanal' descarregat:", ruta_pdf_descarregat)

            else:
                print("⚠️ Sessió iniciada però no s'ha trobat el botó directe de PDF a la portada.")
        except Exception as e:
            print("⚠️ Error en la descàrrega automàtica:", str(e))
        finally:
            navegador.close()

    return ruta_pdf_descarregat

# ==============================================================================
# [BLOC 3: NETEJA DE NOMS, CÀLCUL DE PVP I FOTOS LLIURES DE WIKIMEDIA]
# ==============================================================================
def calcular_pvp(preu_base):
    brut = preu_base * MARGE_MULTIPLICADOR
    return round(math.ceil(brut * 10) / 10, 2)

def corregir_nom_botanic(nom_botanic):
    for patro, substitucio in CORRECCIONS_NOMS_BOTANICS:
        nom_botanic = re.sub(patro, substitucio, nom_botanic, flags=re.IGNORECASE)
    return nom_botanic

def obtenir_nom_catala(nom_botanic, detall=""):
    nb = nom_botanic.upper().strip()
    detall_normalitzat = detall.upper()
    if nb == "CITRUS":
        if any(term in detall_normalitzat for term in ("LIMON", "LLIMO", "EUREKA")):
            return "Llimoner"
        if any(term in detall_normalitzat for term in ("NARANJA", "TARONJA", "ORANGE")):
            return "Taronger"
        return "Cítric"
    for clau, trad in TRADUCCIONS_DIRECTES.items():
        if nb.startswith(clau) or clau in nb:
            return trad
    parts = nom_botanic.strip().split()
    if len(parts) >= 2:
        genere = parts[0].capitalize()
        espece = parts[1].replace("/", "").strip()
        return genere if espece in ("SP.", "SP", "HYBRIDA", "HYBRID", "/") else genere + " " + espece
    return nom_botanic.capitalize()

def classificar_categoria_reial(nom_botanic, cat_original):
    nb = nom_botanic.upper()
    categoria = (cat_original or "").strip().upper()
    if any(k in nb for k in ["MIX", "COMPOSICION", "COMPOSICIÓN"]):
        return "MIX"
    if any(k in nb for k in PARAULES_CACTUS):
        return "CACTUS I CRASSES"
    if any(k in nb for k in ["DRACAENA", "CORDYLINE", "DIONAEA", "NEPENTHES", "SARRACENIA", "DROSERA"]):
        return "INTERIOR"
    if categoria == "PLANTAS MOTORAS":
        return "PLANTA DE TEMPORADA"
    if categoria == "SUGGERIMENTS":
        if any(k in nb for k in ["CITRUS", "FRAGARIA", "MALUS", "PRUNUS", "RIBES", "VACCINIUM", "OLEA"]):
            return "FRUITERS"
        if any(k in nb for k in ["MENTHA", "THYMUS", "ROSMARINUS", "SALVIA", "OCIMUM", "ORIGANUM", "ALLIUM"]):
            return "AROMÀTIQUES"
        if any(k in nb for k in ["MONSTERA", "FICUS", "SPATHIPHYLLUM", "ANTHURIUM", "DRACAENA", "NEPHROLEPIS"]):
            return "INTERIOR"
        if any(k in nb for k in ["BOUGAINVILLEA", "HEDERA", "PASSIFLORA", "JASMINUM", "TRACHELOSPERMUM"]):
            return "ENFILADISSA"
        if any(k in nb for k in ["CHAMAEROPS", "PHOENIX", "HOWEA", "WASHINGTONIA", "YUCCA"]):
            return "PALMERES I PALMERIFORMES"
        if any(k in nb for k in ["ABIES", "PICEA", "QUERCUS", "EUCALYPTUS", "ACER", "CUPRESSUS", "PINUS"]):
            return "ARBRES"
        return "ALTRES PLANTES"
    if categoria == "PLANTES D'INTERIOR":
        return "INTERIOR"
    return categoria or "SELECCIÓ SETMANAL"

def deduir_llum(nom_botanic, categoria):
    nb = nom_botanic.upper()
    cat = (categoria or "").upper()
    if "CACTUS" in cat or any(k in nb for k in PARAULES_CACTUS):
        return "Sol directe o molta llum"
    if "INTERIOR" in cat or any(k in nb for k in ["MONSTERA", "SPATHIPHYLLUM", "FICUS", "CALATHEA", "DRACAENA", "NEPHROLEPIS", "ZAMIOCULCAS", "SANSEVIERIA"]):
        return "Interior lluminós sense sol directe"
    if "AROMÀTIQUES" in cat or "FRUITERS" in cat or "TEMPORADA" in cat or "ENFILADISSA" in cat or "PALMERES" in cat or "ARBRES" in cat:
        return "Sol directe o semiombra"
    return "Llum indirecta o semiombra"

def deduir_reg(nom_botanic, categoria):
    nb = nom_botanic.upper()
    cat = (categoria or "").upper()
    if "CACTUS" in cat or any(k in nb for k in PARAULES_CACTUS):
        return "Poc reg (deixar assecar completament el substrat entre regs)"
    if "INTERIOR" in cat:
        return "Moderat (deixar assecar la capa superior del substrat entre regs)"
    if "AROMÀTIQUES" in cat:
        return "Moderat (evitar entollaments)"
    if "FRUITERS" in cat or "ARBRES" in cat or "PALMERES" in cat:
        return "Regular i abundant en períodes de creixement"
    if "TEMPORADA" in cat:
        return "Constant (mantenir el substrat lleugerament humit)"
    return "Moderat"

def preservar_dades_revisades(productes, catalegs_anteriors):
    anteriors_per_ean = {}
    for cataleg in catalegs_anteriors:
        for planta in cataleg:
            if planta.get("ean"):
                anteriors_per_ean.setdefault(planta["ean"], planta)

    for planta in productes:
        anterior = anteriors_per_ean.get(planta.get("ean"))
        if anterior:
            if anterior.get("revisada"):
                for camp in ("nom_botanic", "nom_comu", "categoria", "descripcio", "reg", "llum"):
                    if anterior.get(camp):
                        planta[camp] = anterior[camp]
                planta["nom_botanic"] = corregir_nom_botanic(planta.get("nom_botanic", ""))
                if not planta.get("detall") and anterior.get("detall"):
                    planta["detall"] = anterior["detall"]
                if not planta.get("imatge") or not planta.get("imatge").startswith("img/"):
                    planta["revisada"] = False
                else:
                    planta["revisada"] = True
                planta["revisada"] = True
            else:
                for camp in ("reg", "llum"):
                    if anterior.get(camp) and not planta.get(camp):
                        planta[camp] = anterior[camp]
        
        if not planta.get("reg"):
            planta["reg"] = deduir_reg(planta.get("nom_botanic", ""), planta.get("categoria", ""))
        if not planta.get("llum"):
            planta["llum"] = deduir_llum(planta.get("nom_botanic", ""), planta.get("categoria", ""))
    return productes


def actualitzar_disponibilitat(productes, catalegs_anteriors, data_actual=None):
    data_actual = data_actual or datetime.now(timezone.utc).date().isoformat()
    disponibles_per_ean = {}
    for planta in productes:
        ean = str(planta.get("ean", "")).strip()
        if not ean:
            continue
        planta["disponible"] = True
        planta["darrera_disponibilitat"] = data_actual
        if not planta.get("reg"):
            planta["reg"] = deduir_reg(planta.get("nom_botanic", ""), planta.get("categoria", ""))
        if not planta.get("llum"):
            planta["llum"] = deduir_llum(planta.get("nom_botanic", ""), planta.get("categoria", ""))
        disponibles_per_ean[ean] = planta

    històriques_per_ean = {}
    for cataleg in catalegs_anteriors:
        for planta in cataleg:
            ean = str(planta.get("ean", "")).strip()
            if ean and ean not in disponibles_per_ean:
                històriques_per_ean.setdefault(ean, dict(planta))

    for planta in històriques_per_ean.values():
        planta["disponible"] = False
        if not planta.get("reg"):
            planta["reg"] = deduir_reg(planta.get("nom_botanic", ""), planta.get("categoria", ""))
        if not planta.get("llum"):
            planta["llum"] = deduir_llum(planta.get("nom_botanic", ""), planta.get("categoria", ""))
        disponibles_per_ean[str(planta["ean"]).strip()] = planta

    return list(disponibles_per_ean.values())


def obtenir_foto_wikimedia(nom_botanic, ruta_desti):
    if not nom_botanic:
        return False
    parts = nom_botanic.strip().split()
    especie = " ".join(parts[:2]) if len(parts) >= 2 else nom_botanic.strip()
    especie = re.sub(r"['\"()]", "", especie).strip()
    if len(especie) < 4:
        return False

    headers = {"User-Agent": "GardenLookBarcelonaBot/2.1 (Contact: gardenlookbarcelona@gmail.com)"}
    url_api = (
        "https://ca.wikipedia.org/w/api.php?action=query&generator=search&gsrsearch="
        + requests.utils.quote(especie)
        + "&gsrnamespace=0&gsrlimit=3&prop=pageimages&piprop=thumbnail&pithumbsize=600&format=json&redirects=1"
    )
    try:
        res = requests.get(url_api, headers=headers, timeout=10)
        if res.status_code == 200:
            pages = res.json().get("query", {}).get("pages", {})
            for _, page_data in pages.items():
                thumb = page_data.get("thumbnail", {}).get("source", "")
                if thumb and not thumb.lower().endswith(".svg"):
                    img_res = requests.get(thumb, headers=headers, timeout=12)
                    if img_res.status_code == 200 and len(img_res.content) > 4500:
                        with open(ruta_desti, "wb") as f:
                            f.write(img_res.content)
                        return True
    except Exception:
        pass
    return False

# ==============================================================================
# [BLOC 4: LECTURA DEL PDF I ACTUALITZACIÓ DE DATA/CATALEG.JSON]
# ==============================================================================
def extreure_productes_pdf(ruta_pdf):
    productes = []
    vistos_ean = set()
    categoria_actual = "SELECCIÓ SETMANAL"

    with pdfplumber.open(ruta_pdf) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            for linia in text.splitlines():
                linia_neta = linia.strip()
                if not linia_neta:
                    continue
                if linia_neta.isupper() and len(linia_neta) > 4 and not re.search(r"\d{8,13}", linia_neta):
                    if not any(x in linia_neta for x in ["TARIFA", "DISPONIBLE", "CAJA", "PISO", "CARRO", "OBSERV"]):
                        categoria_actual = linia_neta

                match_ean = re.search(r"\b(84\d{11})\b", linia_neta)
                match_preus = re.findall(r"\b(\d+[.,]\d{2})\b", linia_neta)

                if match_ean and match_preus:
                    ean = match_ean.group(1)
                    if ean in vistos_ean:
                        continue
                    vistos_ean.add(ean)

                    preu_base = float(match_preus[-1].replace(",", "."))
                    if preu_base <= 0.2:
                        continue

                    abans_ean = linia_neta[:match_ean.start()].strip()
                    parts_nom = re.split(r"\s{2,}|\bM\d+\b|\bC\d+\b|\bH\d+\b", abans_ean)
                    nom_botanic = parts_nom[0].strip() if parts_nom else abans_ean
                    detall = abans_ean[len(nom_botanic):].strip()
                    nom_botanic = corregir_nom_botanic(nom_botanic)

                    if len(nom_botanic) < 3:
                        continue

                    cat_reial = classificar_categoria_reial(nom_botanic, categoria_actual)
                    productes.append({
                        "ean": ean,
                        "categoria": cat_reial,
                        "nom_botanic": nom_botanic,
                        "nom_comu": obtenir_nom_catala(nom_botanic, detall),
                        "detall": detall or "Format seleccionat al viver del Maresme",
                        "cost": preu_base,
                        "pvp": calcular_pvp(preu_base),
                        "imatge": "",
                        "reg": deduir_reg(nom_botanic, cat_reial),
                        "llum": deduir_llum(nom_botanic, cat_reial)
                    })
    return productes

def executar():
    os.makedirs("data", exist_ok=True)
    os.makedirs(DIR_FOTOS, exist_ok=True)
    os.makedirs(DIR_PROPIES, exist_ok=True)
    os.makedirs(DIR_PENDENTS, exist_ok=True)

    catalegs_anteriors = []
    for ruta in (RUTA_CATALEG, RUTA_CATALEG_ANTERIOR):
        if os.path.exists(ruta):
            with open(ruta, encoding="utf-8") as f:
                catalegs_anteriors.append(json.load(f))

    if os.path.exists(RUTA_CATALEG) and not os.path.exists(RUTA_CATALEG_ANTERIOR):
        shutil.copy2(RUTA_CATALEG, RUTA_CATALEG_ANTERIOR)
    elif os.path.exists(RUTA_CATALEG_ANTERIOR) and not os.path.exists(RUTA_CATALEG):
        shutil.copy2(RUTA_CATALEG_ANTERIOR, RUTA_CATALEG)

    ruta_pdf = descarregar_pdf_automatic()
    if not ruta_pdf:
        pdfs = glob.glob("*.pdf") + glob.glob("data/*.pdf")
        if not pdfs:
            print("⚠️ No s'ha trobat cap PDF setmanal. Regenerant el catàleg existent amb els camps 'reg' i 'llum'...")
            ruta_base = RUTA_CATALEG_ANTERIOR if os.path.exists(RUTA_CATALEG_ANTERIOR) else RUTA_CATALEG
            if os.path.exists(ruta_base):
                with open(ruta_base, encoding="utf-8") as f:
                    cataleg_existent = json.load(f)
                for prod in cataleg_existent:
                    nb = prod.get("nom_botanic", "")
                    cat = prod.get("categoria", "")
                    if not prod.get("reg"):
                        prod["reg"] = deduir_reg(nb, cat)
                    if not prod.get("llum"):
                        prod["llum"] = deduir_llum(nb, cat)
                    if "cost" not in prod and "pvp" in prod:
                        prod["cost"] = round(prod["pvp"] / MARGE_MULTIPLICADOR, 2)
                with open(RUTA_CATALEG, "w", encoding="utf-8") as f:
                    json.dump(cataleg_existent, f, ensure_ascii=False, indent=2)
                shutil.copy2(RUTA_CATALEG, RUTA_CATALEG_ANTERIOR)
                print("✅ Catàleg regenerat amb èxit amb els camps 'reg' i 'llum':", len(cataleg_existent), "plantes.")
                return
            else:
                print("⚠️ No s'ha trobat cap catàleg anterior ni PDF.")
                return
        pdfs.sort(key=os.path.getmtime, reverse=True)
        ruta_pdf = pdfs[0]

    cataleg = extreure_productes_pdf(ruta_pdf)
    if not cataleg:
        print("⚠️ El PDF no contenia productes vàlids. Es manté el catàleg anterior.")
        if os.path.exists(RUTA_CATALEG_ANTERIOR):
            shutil.copy2(RUTA_CATALEG_ANTERIOR, RUTA_CATALEG)
        return

    preservar_dades_revisades(cataleg, catalegs_anteriors)
    
    # Map previ de revisats per EAN
    anteriors_per_ean = {}
    for cat_ant in catalegs_anteriors:
        for p in cat_ant:
            if p.get("ean"):
                anteriors_per_ean[p["ean"]] = p

    especies_consultades = {}
    noves_fotos = 0

    for prod in cataleg:
        ean = prod["ean"]
        ruta_propia = os.path.join(DIR_PROPIES, ean + ".jpg")
        ruta_desti = os.path.join(DIR_FOTOS, ean + ".jpg")
        ruta_pendent = os.path.join(DIR_PENDENTS, ean + ".jpg")
        anterior = anteriors_per_ean.get(ean, {})

        # 1. Si existeix a la carpeta d'imatges validades (DIR_PROPIES)
        if os.path.exists(ruta_propia):
            shutil.copy2(ruta_propia, ruta_desti)
            prod["imatge"] = ruta_desti
            prod["revisada"] = True
            continue

        # 2. Si ja existeix a DIR_FOTOS amb mida vàlida i el producte anterior estava marcat com a revisat
        if anterior.get("revisada") and os.path.exists(ruta_desti) and os.path.getsize(ruta_desti) > 4500:
            prod["imatge"] = ruta_desti
            # Només marquem com revisada si realment tenim imatge local
            prod["revisada"] = True if (ruta_desti and ruta_desti.startswith("img/")) else False
            continue
        ruta_png = os.path.join(DIR_FOTOS, ean + ".png")
        if anterior.get("revisada") and os.path.exists(ruta_png) and os.path.getsize(ruta_png) > 4500:
            prod["imatge"] = ruta_png
            # Només marquem com revisada si realment tenim imatge local
            prod["revisada"] = True if (ruta_png and ruta_png.startswith("img/")) else False
            continue

        # 3. Qualsevol imatge no provinent directament del catàleg original net validat o carpeta d'imatges validades (nova cercada/descarregada)
        prod["revisada"] = False
        parts = prod["nom_botanic"].upper().split()
        clau_especie = " ".join(parts[:2]) if len(parts) >= 2 else prod["nom_botanic"].upper()

        if clau_especie in especies_consultades:
            ruta_previa = especies_consultades[clau_especie]
            if ruta_previa and os.path.exists(ruta_previa):
                shutil.copy2(ruta_previa, ruta_pendent)
                prod["imatge"] = ruta_pendent
                prod["revisada"] = False
            else:
                prod["imatge"] = ""
                prod["revisada"] = False
        else:
            if obtenir_foto_wikimedia(prod["nom_botanic"], ruta_pendent):
                prod["imatge"] = ruta_pendent
                prod["revisada"] = False
                especies_consultades[clau_especie] = ruta_pendent
                noves_fotos += 1
                time.sleep(0.25)
            else:
                especies_consultades[clau_especie] = ""
                prod["imatge"] = ""
                prod["revisada"] = False

    cataleg = actualitzar_disponibilitat(cataleg, catalegs_anteriors)

    with open(RUTA_CATALEG, "w", encoding="utf-8") as f:
        json.dump(cataleg, f, ensure_ascii=False, indent=2)
    shutil.copy2(RUTA_CATALEG, RUTA_CATALEG_ANTERIOR)

    print("✅ Base de dades actualitzada:", len(cataleg), "plantes | Fotos noves netes:", noves_fotos)


if __name__ == "__main__":
    executar()
