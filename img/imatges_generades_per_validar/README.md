# Imatges generades pendents de validar

El catàleg setmanal pot generar una imatge de referència amb Gemini per cada
producte sense imatge verificable. Revisa el nom/EAN amb `data/imatges_generades.json`.
Cada imatge pendent porta una marca d'aigua amb el nom Garden Look Barcelona.

- Per validar-la, mou `EAN.png` o `EAN.jpg` a `img/imatges_generades_validades/`.
- Per rebutjar-la, mou-la a `img/imatges_descartades/ia/`.
- El següent procés setmanal actualitza l'estat a partir de la carpeta de destí.

Les imatges generades són només material intern de referència: no s'utilitzen
com a imatges del catàleg ni representen necessàriament l'exemplar venut. Com
que el repositori és públic, els fitxers desats aquí també són accessibles
públicament.

Per activar la generació automàtica, configura `GOOGLE_API_KEY` com a secret
d'Actions del repositori. `GEMINI_IMAGE_MODEL` és una variable opcional; si no
es configura, s'utilitza `gemini-2.5-flash-image`.
