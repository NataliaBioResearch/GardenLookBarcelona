import json
import os

with open('data/cataleg.json', 'r', encoding='utf-8') as f:
    cataleg = json.load(f)

DIR_PROPIES = "img/plantes_propies"
DIR_VALIDES_IA = "img/imatges_generades_validades"

only_in_fotos = 0
for article in cataleg:
    if article.get('revisada'):
        ean = article.get('ean')
        path_propia = os.path.join(DIR_PROPIES, f"{ean}.jpg")
        path_valida_ia = os.path.join(DIR_VALIDES_IA, f"{ean}.jpg")
        
        if not os.path.exists(path_propia) and not os.path.exists(path_valida_ia):
            only_in_fotos += 1
            # print(f"EAN: {ean} is revisada but not in validades folders")

print(f"Articles marked as revisada but not in source 'validades' folders: {only_in_fotos}")
