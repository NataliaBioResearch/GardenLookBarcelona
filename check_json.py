import json
import os

with open('data/cataleg.json', 'r', encoding='utf-8') as f:
    cataleg = json.load(f)

count_http = 0
count_http_revisada = 0

for article in cataleg:
    imatge = article.get('imatge', '')
    revisada = article.get('revisada', False)
    if imatge.startswith('http'):
        count_http += 1
        if revisada:
            count_http_revisada += 1

print(f"Total articles: {len(cataleg)}")
print(f"Articles with http image: {count_http}")
print(f"Articles with http image and revisada=True: {count_http_revisada}")
