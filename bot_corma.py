import os
import re
import json
import math
import time
import glob
import shutil
import requests
import pdfplumber

# ==============================================================================
# [BLOC 1: CONFIGURACIÓ DE MARGES, DICCIONARI I CATEGORIES]
# ==============================================================================
MARGE_MULTIPLICADOR = 2.1
DIR_FOTOS = "img/plantes"
DIR_PROPIES = "img/plantes_propies"

TRADUCCIONS_DIRECTES = {
    "ECHINOCACTUS GRUSONII": "Seient de sogra",
    "ALOE VERA": "Àloe vera",
    "ALOE BARBADENSIS": "Àloe vera",
    "MONSTERA DELICIOSA": "Costella d'Adam",
    "SANSEVIERIA TRIFASCIATA": "Llengua de sogra",
    "SANSEVIERIA": "Llengua de sogra",
    "SANSEVIERA": "Llengua de sogra",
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
    "PETROSELINUM CRISPUM": "Julivert",
    "ALLIUM SCHOENOPRASUM": "Cibulet",
    "CORIANDRUM SATIVUM": "Coriandre",
    "MELISSA OFFICINALIS": "Melissa",
    "CITRUS LIMON": "Llimoner",
    "CITRUS MITIS": "Calamondí",
    "CITRUS SINENSIS": "Taronger",
    "OLEA EUROPAEA": "Olivera",
    "PUNICA GRANATUM": "Magraner",
    "FICUS CARICA": "Figuera",
    "FRAGARIA": "Maduixera",
    "VACCINIUM": "Nabiu",
    "RIBES": "Groseller",
    "RUBUS IDAEUS": "Gerder",
    "BOUGAINVILLEA": "Buganvíl·lia",
    "JASMINUM": "Gessamí",
    "TRACHELOSPERMUM JASMINOIDES": "Fals gessamí",
    "PASSIFLORA": "Passionera",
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

# ==============================================================================
# [BLOC 2: NETEJA DE NOMS, RECLASSIFICACIÓ I CÀLCUL DE PVP]
# ==============================================================================
def calcular_pvp(preu_base):
    brut = preu_base * MARGE_MULTIPLICADOR
    return round(math.ceil(brut * 10) / 10, 2)

def obtenir_nom_catala(nom_botanic):
    nb = nom_botanic.upper().strip()
    for clau, trad in TRADUCCIONS_DIRECTES.items():
        if nb.startswith(clau) or clau in nb:
            return trad
    parts = nom_botanic.strip().split()
    if len(parts) >= 2:
        return (parts[0] + " " + parts[1]).capitalize()
    return nom_botanic.capitalize()

def classificar_categoria_reial(nom_botanic, cat_original):
    nb = nom_botanic.upper()
    if any(k in nb for k in PARAULES_CACTUS):
        return "CACTUS I CRASSES"
    if "DRACAENA" in nb or "CORDYLINE" in nb:
        return "PLANTES D'INTERIOR"
    if any(k in nb for k in ["DIONAEA", "NEPENTHES", "SARRACENIA", "DROSERA"]):
        return "PLANTES D'INTERIOR"
    return cat_original.strip().upper() if cat_original else "ALTRES"

# ==============================================================================
# [BLOC 3: DESCÀRREGA DE FOTOS BOTÀNIQUES LLIURES (WIKIMEDIA / VIQUIPÈDIA)]
# ==============================================================================
def obtenir_foto_wikimedia(nom_botanic, ruta_desti):
    if not nom_botanic:
        return False
    parts = nom_botanic.strip().split()
    especie = " ".join(parts[:2]) if len(parts) >= 2 else nom_botanic.strip()
    especie = re.sub(r"['\"()]", "", especie).strip()
    if len(especie) < 4:
        return False

    headers = {"User-Agent": "GardenLookBarcelonaBot/2.0 (Contact: gardenlookbarcelona@gmail.com)"}
    url_api = (
        "https://" + "en." + "wikipedia.org" + "/w/api.php?action=query&titles="
        + requests.utils.quote(especie)
        + "&prop=pageimages&format=json&pithumbsize=600&redirects=1"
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

def unificar_fotos_mateixa_especie(cataleg):
    fotos_especie = {}
    for prod in cataleg:
        img = prod.get("imatge", "")
        parts = prod.get("nom_botanic", "").upper().split()
        clau = " ".join(parts[:2]) if len(parts) >= 2 else prod.get("nom_botanic", "").upper()
        if img and os.path.exists(img) and clau not in fotos_especie:
            fotos_especie[clau] = img

    for prod in cataleg:
        if not prod.get("imatge"):
            parts = prod.get("nom_botanic", "").upper().split()
            clau = " ".join(parts[:2]) if len(parts) >= 2 else prod.get("nom_botanic", "").upper()
            if clau in fotos_especie:
                prod["imatge"] = fotos_especie[clau]

# ==============================================================================
# [BLOC 4: LECTURA DEL PDF SETMANAL DE DISPONIBILITAT]
# ==============================================================================
def trobar_pdf_setmanal():
    pdfs = glob.glob("*.pdf") + glob.glob("data/*.pdf")
    if not pdfs:
        return None
    pdfs.sort(key=os.path.getmtime, reverse=True)
    return pdfs[0]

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

                    if len(nom_botanic) < 3:
                        continue

                    cat_reial = classificar_categoria_reial(nom_botanic, categoria_actual)
                    nom_comu = obtenir_nom_catala(nom_botanic)

                    productes.append({
                        "ean": ean,
                        "categoria": cat_reial,
                        "nom_botanic": nom_botanic,
                        "nom_comu": nom_comu,
                        "detall": detall or "Format seleccionat al viver del Maresme",
                        "pvp": calcular_pvp(preu_base),
                        "imatge": ""
                    })
    return productes

# ==============================================================================
# [BLOC 5: EXECUCIÓ PRINCIPAL I EXPORTACIÓ A CATALEG.JSON]
# ==============================================================================
def executar():
    os.makedirs("data", exist_ok=True)
    os.makedirs(DIR_FOTOS, exist_ok=True)
    os.makedirs(DIR_PROPIES, exist_ok=True)

    ruta_pdf = trobar_pdf_setmanal()
    if not ruta_pdf:
        print("⚠️ No s'ha trobat cap PDF setmanal al repositori.")
        return

    print("📄 Processant catàleg setmanal:", ruta_pdf)
    cataleg = extreure_productes_pdf(ruta_pdf)
    print("🌿 Productes extrets del PDF:", len(cataleg))

    especies_consultades = {}
    noves_fotos = 0

    for prod in cataleg:
        ean = prod["ean"]
        ruta_propia = os.path.join(DIR_PROPIES, ean + ".jpg")
        ruta_desti = os.path.join(DIR_FOTOS, ean + ".jpg")

        if os.path.exists(ruta_propia):
            shutil.copy2(ruta_propia, ruta_desti)
            prod["imatge"] = ruta_desti
            continue

        if os.path.exists(ruta_desti) and os.path.getsize(ruta_desti) > 4500:
            prod["imatge"] = ruta_desti
            continue

        parts = prod["nom_botanic"].upper().split()
        clau_especie = " ".join(parts[:2]) if len(parts) >= 2 else prod["nom_botanic"].upper()

        if clau_especie in especies_consultades:
            ruta_previa = especies_consultades[clau_especie]
            if ruta_previa and os.path.exists(ruta_previa):
                shutil.copy2(ruta_previa, ruta_desti)
                prod["imatge"] = ruta_desti
        else:
            if obtenir_foto_wikimedia(prod["nom_botanic"], ruta_desti):
                prod["imatge"] = ruta_desti
                especies_consultades[clau_especie] = ruta_desti
                noves_fotos += 1
                time.sleep(0.25)
            else:
                especies_consultades[clau_especie] = ""

    unificar_fotos_mateixa_especie(cataleg)

    ruta_json = "data/cataleg.json"
    with open(ruta_json, "w", encoding="utf-8") as f:
        json.dump(cataleg, f, ensure_ascii=False, indent=2)

    print("✅ Catàleg actualitzat correctament! Fotos noves de Wikimedia:", noves_fotos)

if __name__ == "__main__":
    executar()
