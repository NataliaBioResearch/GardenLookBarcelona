import json
import os

with open('data/cataleg.json', 'r', encoding='utf-8') as f:
    cataleg = json.load(f)

for article in cataleg:
    imatge = article.get('imatge', '')
    revisada = article.get('revisada', False)
    if imatge.startswith('http'):
        print(f"EAN: {article.get('ean')} | Image: {imatge} | Revisada: {revisada}")
