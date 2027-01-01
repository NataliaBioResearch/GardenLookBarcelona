import csv
import html
import json
import os
import re
import shutil
import time
import unicodedata
from html.parser import HTMLParser

import requests

DIR_FOTOS = "img/plantes"
DIR_PROPIES = "img/plantes_propies"
DIR_DESCARTADES = "img/imatges_descartades"
DIR_PENDENTS = "img/imatges_pendents"
RUTES_CATALEG = ("data/cataleg.json", "data/cataleg_anterior.json")
RUTA_CREDITS = "data/credits_imatges.json"
RUTA_IMATGES_REBUTJADES = "data/imatges_rebutjades.json"
RUTA_IMATGES_PENDENTS = os.path.join(DIR_PENDENTS, "llistat.csv")
API_COMMONS = "https://commons.wikimedia.org/w/api.php"
API_INATURALIST = "https://api.inaturalist.org/v1/taxa"
API_GBIF = "https://api.gbif.org/v1/occurrence/search"
HEADERS = {"User-Agent": "GardenLookBarcelonaBot/2.1 (Contact: gardenlookbarcelona@gmail.com)"}
EXTENSIONS_PERMESES = {".jpg", ".jpeg", ".png"}
NOMS_NO_TAXONOMICS = {
    "col",
    "composicion",
    "crasas",
    "culinaria",
    "helechos",
    "herba",
    "hierba",
    "mix",
    "rosal",
    "tronco",
}


class TextNetejador(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []

    def handle_data(self, data):
        self.parts.append(data)

    def text(self):
        return html.unescape(" ".join(self.parts))


def netejar_html(value):
    parser = TextNetejador()
    parser.feed(value or "")
    return parser.text()


def normalitzar(value):
    value = unicodedata.normalize("NFKD", value.casefold())
    return "".join(char for char in value if not unicodedata.combining(char))


def clau_especie(nom_botanic):
    parts = re.findall(r"[A-Za-zÀ-ÿ]+", nom_botanic or "")
    if not parts or normalitzar(parts[0]) in NOMS_NO_TAXONOMICS:
        return ""
    return " ".join(parts[:2]).strip()


def clau_genere(nom_botanic):
    parts = re.findall(r"[A-Za-zÀ-ÿ]+", nom_botanic or "")
    if not parts or normalitzar(parts[0]) in NOMS_NO_TAXONOMICS:
        return ""
    return parts[0]


def nom_per_cercar_imatge(producte):
    nom = producte.get("nom_botanic", "")
    tokens = re.findall(r"[A-Za-zÀ-ÿ]+", nom)
    if len(tokens) == 1 and normalitzar(tokens[0]) == "citrus":
        detall = normalitzar(producte.get("detall", ""))
        if any(term in detall for term in ("limon", "llimo", "eureka")):
            return "Citrus limon"
        if any(term in detall for term in ("naranja", "taronja", "orange")):
            return "Citrus sinensis"
        return ""
    return nom


def enviar_a_descartades(ean, motiu):
    if not ean:
        return
    os.makedirs(DIR_DESCARTADES, exist_ok=True)
    for extension in EXTENSIONS_PERMESES:
        path = os.path.join(DIR_FOTOS, ean + extension)
        if os.path.isfile(path):
            desti = os.path.join(DIR_DESCARTADES, ean + extension)
            if os.path.exists(desti):
                os.remove(desti)
            shutil.move(path, desti)
    if motiu:
        with open(os.path.join(DIR_DESCARTADES, ean + ".txt"), "w", encoding="utf-8") as f:
            f.write(motiu + "\n")


def generar_llistat_imatges_pendents(productes):
    os.makedirs(DIR_PENDENTS, exist_ok=True)
    with open(RUTA_IMATGES_PENDENTS, "w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["ean", "nom_botanic", "nom_comu", "categoria", "observacio"])
        for planta in productes:
            if planta.get("disponible") is False:
                continue
            imatge = planta.get("imatge", "")
            if not imatge or not os.path.isfile(imatge):
                writer.writerow([
                    planta.get("ean", ""),
                    planta.get("nom_botanic", ""),
                    planta.get("nom_comu", ""),
                    planta.get("categoria", ""),
                    "Cal afegir una imatge verificada",
                ])


def eliminar_imatges_anteriors(ean, excepte=None):
    for extension in EXTENSIONS_PERMESES:
        path = os.path.join(DIR_FOTOS, ean + extension)
        if path != excepte and os.path.isfile(path):
            os.remove(path)


def buscar_imatge_inaturalist(nom_botanic):
    cleaned_name = re.sub(r"""['"“‘][^'"”’]*['"”’]""", "", nom_botanic or "")
    tokens = re.findall(r"[A-Za-zÀ-ÿ]+", cleaned_name)
    if not tokens:
        return None
    taxon_query = " ".join(tokens[:2])
    rank = "species" if len(tokens) > 1 else "genus"
    response = requests.get(
        API_INATURALIST,
        params={"q": taxon_query, "rank": rank, "per_page": 10},
        headers=HEADERS,
        timeout=25,
    )
    response.raise_for_status()

    for taxon in response.json().get("results", []):
        taxon_tokens = re.findall(r"[a-z0-9]+", normalitzar(taxon.get("name", "")))
        query_tokens = re.findall(r"[a-z0-9]+", normalitzar(taxon_query))
        if not any(taxon_tokens[index:index + len(query_tokens)] == query_tokens for index in range(len(taxon_tokens))):
            continue
        photo = taxon.get("default_photo") or {}
        license_code = (photo.get("license_code") or "").lower()
        license_details = {
            "cc0": ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"),
            "cc-by": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
            "cc-by-sa": ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"),
        }.get(license_code)
        if not license_details:
            continue
        image_url = photo.get("medium_url") or photo.get("url")
        if not image_url:
            continue
        image_response = requests.get(image_url, headers=HEADERS, timeout=30)
        image_response.raise_for_status()
        content = image_response.content
        is_jpeg = content.startswith(b"\xff\xd8\xff")
        is_png = content.startswith(b"\x89PNG\r\n\x1a\n")
        if len(content) < 4500 or not (is_jpeg or is_png):
            continue
        photo_id = photo.get("id", "")
        return {
            "content": content,
            "extension": ".png" if is_png else ".jpg",
            "attribution": {
                "title": taxon.get("name", "Plant photo") + " (iNaturalist)",
                "source": f"https://www.inaturalist.org/photos/{photo_id}" if photo_id else image_url,
                "license": license_details[0],
                "license_url": license_details[1],
                "creator": netejar_html(photo.get("attribution", "")),
            },
        }
    return None


def llicencia_gbif(license_value):
    license_key = (license_value or "").strip().casefold().rstrip("/")
    licenses = {
        "cc0_1_0": ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"),
        "cc0 1.0": ("CC0 1.0", "https://creativecommons.org/publicdomain/zero/1.0/"),
        "http://creativecommons.org/publicdomain/zero/1.0": (
            "CC0 1.0",
            "https://creativecommons.org/publicdomain/zero/1.0/",
        ),
        "https://creativecommons.org/publicdomain/zero/1.0": (
            "CC0 1.0",
            "https://creativecommons.org/publicdomain/zero/1.0/",
        ),
        "cc_by_4_0": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
        "cc by 4.0": ("CC BY 4.0", "https://creativecommons.org/licenses/by/4.0/"),
        "http://creativecommons.org/licenses/by/4.0": (
            "CC BY 4.0",
            "https://creativecommons.org/licenses/by/4.0/",
        ),
        "https://creativecommons.org/licenses/by/4.0": (
            "CC BY 4.0",
            "https://creativecommons.org/licenses/by/4.0/",
        ),
        "cc_by_sa_4_0": ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"),
        "cc by-sa 4.0": ("CC BY-SA 4.0", "https://creativecommons.org/licenses/by-sa/4.0/"),
        "http://creativecommons.org/licenses/by-sa/4.0": (
            "CC BY-SA 4.0",
            "https://creativecommons.org/licenses/by-sa/4.0/",
        ),
        "https://creativecommons.org/licenses/by-sa/4.0": (
            "CC BY-SA 4.0",
            "https://creativecommons.org/licenses/by-sa/4.0/",
        ),
    }
    return licenses.get(license_key)


def buscar_imatge_gbif(nom_botanic):
    especie = clau_especie(nom_botanic)
    if not especie:
        return None

    query_tokens = re.findall(r"[a-z0-9]+", normalitzar(especie))
    response = requests.get(
        API_GBIF,
        params={"scientificName": especie, "mediaType": "StillImage", "limit": 30},
        headers=HEADERS,
        timeout=25,
    )
    response.raise_for_status()

    for occurrence in response.json().get("results", []):
        scientific_tokens = re.findall(
            r"[a-z0-9]+",
            normalitzar(occurrence.get("scientificName", "")),
        )
        if scientific_tokens[:len(query_tokens)] != query_tokens:
            continue

        for media in occurrence.get("media", []):
            if media.get("type") != "StillImage":
                continue
            license_details = llicencia_gbif(media.get("license") or occurrence.get("license"))
            image_url = media.get("identifier", "")
            if not license_details or not image_url.startswith(("http://", "https://")):
                continue

            image_response = requests.get(image_url, headers=HEADERS, timeout=30)
            image_response.raise_for_status()
            content = image_response.content
            is_jpeg = content.startswith(b"\xff\xd8\xff")
            is_png = content.startswith(b"\x89PNG\r\n\x1a\n")
            if len(content) < 4500 or not (is_jpeg or is_png):
                continue

            occurrence_key = occurrence.get("key")
            creator = media.get("creator") or occurrence.get("rightsHolder") or ""
            return {
                "content": content,
                "extension": ".png" if is_png else ".jpg",
                "attribution": {
                    "title": netejar_html(media.get("title", "")) or especie + " (GBIF)",
                    "source": (
                        f"https://www.gbif.org/occurrence/{occurrence_key}"
                        if occurrence_key
                        else image_url
                    ),
                    "license": license_details[0],
                    "license_url": license_details[1],
                    "creator": netejar_html(creator),
                },
            }
    return None


def buscar_imatge_commons(nom):
    params_base = {
        "action": "query",
        "generator": "search",
        "gsrnamespace": 6,
        "gsrlimit": 30,
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": 900,
        "format": "json",
    }
    tokens = normalitzar(nom).split()
    termes_no_botanics = {
        "animal", "bird", "butterfly", "crab", "fish", "fiddler",
        "insect", "mollusk", "snail", "spider",
    }

    for query in (f'intitle:"{nom}"', f'"{nom}"'):
        params = {**params_base, "gsrsearch": query}
        response = requests.get(API_COMMONS, params=params, headers=HEADERS, timeout=25)
        response.raise_for_status()
        pages = response.json().get("query", {}).get("pages", {})
        for page in pages.values():
            info = (page.get("imageinfo") or [{}])[0]
            metadata = info.get("extmetadata", {})
            title = page.get("title", "")
            description = netejar_html(metadata.get("ImageDescription", {}).get("value", ""))
            text_candidat = normalitzar(title + " " + description)
            candidate_tokens = re.findall(r"[a-z0-9]+", text_candidat)
            if termes_no_botanics.intersection(candidate_tokens):
                continue
            if not any(candidate_tokens[index:index + len(tokens)] == tokens for index in range(len(candidate_tokens))):
                continue

            license_name = netejar_html(metadata.get("LicenseShortName", {}).get("value", ""))
            license_normalized = normalitzar(license_name)
            if not any(term in license_normalized for term in ("cc by", "cc0", "public domain")):
                continue
            if "noncommercial" in license_normalized or "no derivatives" in license_normalized:
                continue

            original_url = info.get("url", "")
            extension = os.path.splitext(title)[1].lower()
            image_url = info.get("thumburl") or original_url
            if extension not in EXTENSIONS_PERMESES or not image_url:
                continue
            image_response = requests.get(image_url, headers=HEADERS, timeout=30)
            image_response.raise_for_status()
            content = image_response.content
            is_jpeg = content.startswith(b"\xff\xd8\xff")
            is_png = content.startswith(b"\x89PNG\r\n\x1a\n")
            if len(content) < 4500 or not (is_jpeg or is_png):
                continue

            return {
                "content": content,
                "extension": ".png" if is_png else ".jpg",
                "attribution": {
                    "title": title,
                    "source": original_url,
                    "license": license_name,
                    "license_url": metadata.get("LicenseUrl", {}).get("value", ""),
                    "creator": netejar_html(metadata.get("Artist", {}).get("value", "")),
                },
            }
    return None


def buscar_imatge_publica(nom_botanic, imatges_representatives=None):
    especie = clau_especie(nom_botanic)
    if not especie:
        if not clau_genere(nom_botanic):
            return None
        return buscar_imatge_inaturalist(nom_botanic) or buscar_imatge_gbif(nom_botanic)

    image = buscar_imatge_commons(especie)
    if not image:
        image = buscar_imatge_inaturalist(nom_botanic) or buscar_imatge_gbif(nom_botanic)
    if image:
        return image

    genere = clau_genere(nom_botanic)
    if not genere or normalitzar(genere) == normalitzar(especie):
        return None

    if imatges_representatives is None:
        imatges_representatives = {}
    if genere not in imatges_representatives:
        image = (
            buscar_imatge_commons(genere)
            or buscar_imatge_inaturalist(genere)
            or buscar_imatge_gbif(genere)
        )
        if image:
            image.setdefault("attribution", {})["representative"] = True
        imatges_representatives[genere] = image
    image = imatges_representatives[genere]
    if image:
        return image
    return None


def executar():
    species_images = {}
    representative_images = {}
    species_without_images = set()
    if os.path.exists(RUTA_CREDITS):
        with open(RUTA_CREDITS, encoding="utf-8") as credits_file:
            credits = json.load(credits_file)
    else:
        credits = {}
    if os.path.exists(RUTA_IMATGES_REBUTJADES):
        with open(RUTA_IMATGES_REBUTJADES, encoding="utf-8") as f:
            rebutjades = json.load(f)
    else:
        rebutjades = {}
    product_catalogs = {}
    for catalog_path in RUTES_CATALEG:
        if not os.path.exists(catalog_path):
            continue
        with open(catalog_path, encoding="utf-8") as catalog_file:
            product_catalogs[catalog_path] = json.load(catalog_file)

    for catalog_path, products in product_catalogs.items():
        for product in products:
            if product.get("disponible") is False:
                continue
            nom_cerca = nom_per_cercar_imatge(product)
            species_key = clau_especie(nom_cerca)
            ean = product.get("ean", "")
            own_image = os.path.join(DIR_PROPIES, ean + ".jpg")
            if ean and os.path.isfile(own_image):
                product["imatge"] = own_image
                credits.pop(ean, None)
                rebutjades.pop(ean, None)
                continue

            imatge_rebutjada = ean in rebutjades
            if imatge_rebutjada:
                enviar_a_descartades(ean, rebutjades.pop(ean))

            if not species_key:
                product["imatge"] = ""
                if ean:
                    if not imatge_rebutjada:
                        enviar_a_descartades(
                            ean,
                            "Sense nom botànic verificable; cal una imatge pròpia validada.",
                        )
                    credits.pop(ean, None)
                continue

            if imatge_rebutjada:
                product["imatge"] = ""
                credits.pop(ean, None)

            existing_image = product.get("imatge", "")
            if ean in credits and existing_image and os.path.isfile(existing_image):
                continue

            if species_key not in species_images:
                try:
                    species_images[species_key] = buscar_imatge_publica(
                        nom_cerca,
                        representative_images,
                    )
                except requests.RequestException as error:
                    print(f"⚠️ No s'ha pogut cercar {species_key}: {error}")
                    species_images[species_key] = None
                time.sleep(0.8)

            image = species_images[species_key]
            if not image:
                product["imatge"] = ""
                species_without_images.add(species_key)
                if ean:
                    eliminar_imatges_anteriors(ean)
                    credits.pop(ean, None)
                continue

            os.makedirs(DIR_FOTOS, exist_ok=True)
            image_path = os.path.join(DIR_FOTOS, ean + image["extension"])
            with open(image_path, "wb") as image_file:
                image_file.write(image["content"])
            eliminar_imatges_anteriors(ean, excepte=image_path)
            product["imatge"] = image_path
            credits[ean] = image["attribution"]

        with open(catalog_path, "w", encoding="utf-8") as catalog_file:
            json.dump(products, catalog_file, ensure_ascii=False, indent=2)

    with open(RUTA_CREDITS, "w", encoding="utf-8") as credits_file:
        json.dump(credits, credits_file, ensure_ascii=False, indent=2)
    with open(RUTA_IMATGES_REBUTJADES, "w", encoding="utf-8") as f:
        json.dump(rebutjades, f, ensure_ascii=False, indent=2)

    if product_catalogs:
        generar_llistat_imatges_pendents(product_catalogs.get(RUTES_CATALEG[0], []))

    products_available = [
        product
        for products in product_catalogs.values()
        for product in products
        if product.get("disponible") is not False
    ]
    updated = sum(bool(product.get("imatge")) for product in products_available)
    print(f"✅ Imatges públiques aplicades: {updated}/{len(products_available)} registres disponibles.")
    if species_without_images:
        sample = ", ".join(sorted(species_without_images)[:20])
        print(f"⚠️ Sense imatge pública amb llicència adequada: {len(species_without_images)} espècies ({sample}).")


if __name__ == "__main__":
    executar()
