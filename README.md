# GardenLookBarcelona

## Actualitzar el catàleg manualment

El catàleg també es pot actualitzar fora de l'execució setmanal:

1. Obre **Actions** al repositori i selecciona **Actualitzar Catàleg Setmanal (Divendres)**.
2. Prem **Run workflow**, selecciona la branca `main` i deixa `netejar_fotos_antigues` a `no` per defecte.
3. Prem **Run workflow** per executar la importació del PDF més recent de CORMA i el procés habitual de catàleg i imatges.

L'opció `si` elimina les fotos locals actuals abans de tornar-les a cercar; fes-la servir només quan vulguis reconstruir-les.
La generació d'imatges de referència amb Gemini també s'executa si el secret `GOOGLE_API_KEY` està configurat.

Cada importació reflecteix les plantes que apareixen al PDF més recent. Per a les fitxes que hi continuen,
es conserven els camps revisats manualment associats al mateix EAN; les fitxes absents del PDF no es mantenen
com a disponibles, però resten a l'històric amb les seves dades i imatges. El catàleg públic mostra per defecte
només les plantes del PDF actual; activa «Mostrar també fitxes no disponibles» per consultar l'històric.
Les fitxes històriques no es poden afegir a la comanda. La data «darrera disponibilitat» només es registra
per a plantes observades en una importació nova; per a les fitxes prèvies a aquesta funció pot ser desconeguda.

## Article botànic mensual

El workflow **Esborrany mensual de ciència botànica** s'executa el primer dia de cada mes i també es pot
llançar manualment des de **Actions** amb un període `AAAA-MM`. Cerca estudis de botànica i horticultura a
PubMed publicats durant el mes indicat, els resumeix en català amb Gemini i crea un esquema SVG original.
Cal configurar `GOOGLE_API_KEY` com a secret d'Actions; `GEMINI_TEXT_MODEL` és una variable opcional.

El workflow obre un PR en esborrany, no publica directament. Revisa el resum, les cites, el text i el gràfic;
només en fusionar el PR apareixerà a **Revista i Guies**. L'esquema es genera a partir de les idees clau de
l'article i no reutilitza imatges dels editors.
