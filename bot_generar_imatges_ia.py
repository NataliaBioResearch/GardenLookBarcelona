import base64
import binascii
import json
import os
import re
import time
from datetime import datetime, timezone
from io import BytesIO

import requests
from PIL import Image, ImageDraw, ImageFont

RUTES_CATALEG = ("data/cataleg.json", "data/cataleg_anterior.json")
RUTA_ESTATS = "data/imatges_generades.json"
DIR_PENDENTS = "img/imatges_generades_per_validar"
DIR_VALIDES = "img/imatges_generades_validades"
DIR_DESCARTADES = "img/imatges_descartades/ia"
MODEL_PER_DEFECTE = "gemini-2.5-flash-image"
API_GENERATIVE_LANGUAGE = "https://generativelanguage.googleapis.com/v1beta/models"
EXTENSIONS_PERMESES = {".png", ".jpg", ".jpeg"}
ESTATS_REVISATS = {"pendent", "validada", "rebutjada"}
MARCA_AIGUA = "GARDEN LOOK BARCELONA"


def llegir_json(path, valor_per_defecte):
    if not os.path.exists(path):
        return valor_per_defecte
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def desar_estats(estats):
    os.makedirs(os.path.dirname(RUTA_ESTATS), exist_ok=True)
    with open(RUTA_ESTATS, "w", encoding="utf-8") as f:
        json.dump(estats, f, ensure_ascii=False, indent=2)


def cercar_imatge(directory, ean):
    for extension in EXTENSIONS_PERMESES:
        path = os.path.join(directory, ean + extension)
        if os.path.isfile(path):
            return path
    return ""


def reconciliar_estats(estats, productes):
    for planta in productes:
        ean = str(planta.get("ean", "")).strip()
        if not ean:
            continue
        if planta.get("disponible") is False and ean not in estats:
            continue
        estat = estats.setdefault(ean, {})
        validada = cercar_imatge(DIR_VALIDES, ean)
        rebutjada = cercar_imatge(DIR_DESCARTADES, ean)
        pendent = cercar_imatge(DIR_PENDENTS, ean)
        if validada:
            if estat.get("estat") != "validada":
                estat["revisada_el"] = datetime.now(timezone.utc).isoformat()
            estat.update({"estat": "validada", "fitxer": validada})
        elif rebutjada:
            if estat.get("estat") != "rebutjada":
                estat["revisada_el"] = datetime.now(timezone.utc).isoformat()
            estat.update({"estat": "rebutjada", "fitxer": rebutjada})
        elif pendent:
            estat.update({"estat": "pendent", "fitxer": pendent})
        elif estat.get("estat") in ESTATS_REVISATS:
            estat.update({"estat": "perduda", "fitxer": ""})
    return estats


def construir_prompt(planta):
    camps = (
        ("Nom científic", planta.get("nom_botanic")),
        ("Nom comú", planta.get("nom_comu")),
        ("Tipus", planta.get("categoria")),
        ("Descripció", planta.get("descripcio")),
        ("Detall del viver", planta.get("detall")),
    )
    fitxa = "\n".join(f"{label}: {str(value).strip()}" for label, value in camps if value)
    return (
        "Create one clear botanical reference image based only on the catalog record below. "
        "Show the named plant or composition as the main subject in a neutral garden setting. "
        "Follow the supplied description and visible plant characteristics; do not add labels, "
        "text, logos, watermarks, people, or unrelated animals. If the record is a plant mix or "
        "composition, show a plausible arrangement based on its listed contents. "
        "This is a reference illustration, not a photograph of the exact nursery specimen.\n\n"
        + fitxa
    )


def descodificar_imatge_generada(response_data):
    for candidate in response_data.get("candidates", []):
        for part in candidate.get("content", {}).get("parts", []):
            inline = part.get("inlineData") or part.get("inline_data") or {}
            mime_type = inline.get("mimeType") or inline.get("mime_type", "")
            if mime_type not in ("image/png", "image/jpeg"):
                continue
            try:
                image_bytes = base64.b64decode(inline.get("data", ""), validate=True)
            except (binascii.Error, ValueError) as error:
                raise ValueError("Gemini ha retornat dades d'imatge invàlides.") from error
            if mime_type == "image/png" and image_bytes.startswith(b"\x89PNG\r\n\x1a\n"):
                return image_bytes, ".png"
            if mime_type == "image/jpeg" and image_bytes.startswith(b"\xff\xd8\xff"):
                return image_bytes, ".jpg"
            raise ValueError("El format de la imatge no coincideix amb el MIME retornat per Gemini.")
    raise ValueError("Gemini no ha retornat cap imatge a la resposta.")


def afegir_marca_aigua(image_bytes, extensio):
    with Image.open(BytesIO(image_bytes)) as original:
        imatge = original.convert("RGBA")

    amplada, alcada = imatge.size
    mida_base = min(amplada, alcada)
    marge = max(4, round(mida_base * 0.025))
    padding = max(4, round(mida_base * 0.015))
    mida_font = max(8, min(36, round(mida_base * 0.035)))
    font = ImageFont.load_default(size=mida_font)
    capa_marca = Image.new("RGBA", imatge.size, (0, 0, 0, 0))
    dibuix = ImageDraw.Draw(capa_marca)
    caixa_text = dibuix.textbbox((0, 0), MARCA_AIGUA, font=font)
    ample_text = caixa_text[2] - caixa_text[0]
    alt_text = caixa_text[3] - caixa_text[1]

    while ample_text + 2 * padding > amplada - 2 * marge and mida_font > 8:
        mida_font -= 1
        font = ImageFont.load_default(size=mida_font)
        caixa_text = dibuix.textbbox((0, 0), MARCA_AIGUA, font=font)
        ample_text = caixa_text[2] - caixa_text[0]
        alt_text = caixa_text[3] - caixa_text[1]

    ample_caixa = ample_text + 2 * padding
    alt_caixa = alt_text + 2 * padding
    esquerra = max(0, amplada - marge - ample_caixa)
    superior = max(0, alcada - marge - alt_caixa)
    dibuix.rounded_rectangle(
        (esquerra, superior, esquerra + ample_caixa, superior + alt_caixa),
        radius=max(3, alt_caixa // 3),
        fill=(22, 48, 32, 190),
    )
    dibuix.text(
        (esquerra + padding - caixa_text[0], superior + padding - caixa_text[1]),
        MARCA_AIGUA,
        font=font,
        fill=(255, 255, 255, 245),
    )
    imatge = Image.alpha_composite(imatge, capa_marca)

    sortida = BytesIO()
    if extensio == ".jpg":
        imatge.convert("RGB").save(sortida, format="JPEG", quality=95, optimize=True)
    else:
        imatge.save(sortida, format="PNG", optimize=True)
    return sortida.getvalue()


def generar_imatge(planta, api_key, model):
    endpoint = f"{API_GENERATIVE_LANGUAGE}/{model}:generateContent"
    response = requests.post(
        endpoint,
        headers={"x-goog-api-key": api_key},
        json={
            "contents": [{"parts": [{"text": construir_prompt(planta)}]}],
            "generationConfig": {"responseModalities": ["TEXT", "IMAGE"]},
        },
        timeout=(20, 180),
    )
    response.raise_for_status()
    return descodificar_imatge_generada(response.json())


def ean_valid(ean):
    return bool(re.fullmatch(r"[A-Za-z0-9_-]+", ean))


def executar():
    estats = llegir_json(RUTA_ESTATS, {})
    cataleg = llegir_json(RUTES_CATALEG[0], [])
    estats = reconciliar_estats(estats, cataleg)
    desar_estats(estats)

    api_key = os.environ.get("GOOGLE_API_KEY", "").strip()
    if not api_key:
        print("⚠️ GOOGLE_API_KEY no està configurada; no es generen imatges aquesta setmana.")
        return

    model = os.environ.get("GEMINI_IMAGE_MODEL", "").strip() or MODEL_PER_DEFECTE
    os.makedirs(DIR_PENDENTS, exist_ok=True)
    generades = 0
    pendents = []

    for planta in cataleg:
        if planta.get("disponible") is False:
            continue
        imatge = planta.get("imatge", "")
        if imatge and os.path.isfile(imatge):
            continue
        ean = str(planta.get("ean", "")).strip()
        if not ean:
            print("⚠️ S'omet una fitxa sense EAN perquè no es pot registrar la imatge generada.")
            continue
        if not ean_valid(ean):
            print(f"⚠️ S'omet l'EAN no vàlid per generar un nom de fitxer: {ean}")
            continue

        estat = estats.get(ean, {}).get("estat", "")
        if estat in ESTATS_REVISATS:
            if estat == "pendent":
                pendents.append(ean)
            continue

        contingut, extensio = generar_imatge(planta, api_key, model)
        contingut = afegir_marca_aigua(contingut, extensio)
        path = os.path.join(DIR_PENDENTS, ean + extensio)
        with open(path, "wb") as f:
            f.write(contingut)
        estats[ean] = {
            "estat": "pendent",
            "fitxer": path,
            "model": model,
            "generada_el": datetime.now(timezone.utc).isoformat(),
            "prompt": construir_prompt(planta),
        }
        desar_estats(estats)
        generades += 1
        pendents.append(ean)
        time.sleep(1)

    print(
        f"✅ Imatges IA noves: {generades} | Pendents de validació: {len(pendents)} "
        f"| No publicades al catàleg."
    )


if __name__ == "__main__":
    executar()
