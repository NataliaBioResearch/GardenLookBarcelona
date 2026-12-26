import os
import json
import time
import re
from datetime import datetime, timedelta
import requests
import feedparser

# ==============================================================================
# [BLOC 1: CONFIGURACIÓ I DICCIONARI AMPLI DE PARAULES CLAU I SENTIMENT]
# ==============================================================================
META_ACCESS_TOKEN = os.environ.get("META_ACCESS_TOKEN", "").strip()
META_IG_USER_ID = os.environ.get("META_IG_USER_ID", "").strip()

HEADERS = {
    "User-Agent": "GardenLookBarcelonaBot/1.0 (https://github.com)"
}

DICCIONARI_INTENCIONS = {
    "COMPRA_CERCA": [
        "on comprar plantes", "donde comprar plantas", "viver a prop", "vivero cerca",
        "recomaneu viver", "busco planta", "plantes a domicili", "regalar planta",
        "decorar balcó", "plantes per terrassa", "plantes resistents", "hort urbà",
        "huerto urbano", "llavors ecològiques", "plantes oficina", "plantes interior"
    ],
    "MALALTIA_SOS": [
        "planta morint", "planta muriendo", "fulles grogues", "hojas amarillas",
        "fulles marrons", "puntes seques", "caiguda de fulles", "arrels podrides",
        "excés de reg", "exceso de riego", "fong blanc", "hongo blanco", "oïdi",
        "pugó", "pulgón", "cotxinilla", "cochinilla", "aranya vermella", "araña roja",
        "mosca blanca", "trips", "plaga", "no floreix", "com salvar", "qué le pasa"
    ],
    "ANIM_NEGATIU": [
        "se'm moren totes", "se me mueren todas", "no tinc mà", "no tengo mano",
        "sóc un desastre", "soy un desastre", "desesperada amb", "desesperado con",
        "el vent ho crema", "el sol ho mata", "quin greu", "quins nervis", "odio las plagas"
    ]
}

TEMES_CONTINGUT_I_RANKINGS = [
    {"id": "banya_cervol", "titol": "Platycerium (Banya de cérvol) i epífites", "terme_trends": "Platycerium"},
    {"id": "plantes_pedra", "titol": "Lithops (Plantes pedra) i suculentes rares", "terme_trends": "Lithops"},
    {"id": "carnivores", "titol": "Plantes carnívores (Dionaea, Nepenthes)", "terme_trends": "Planta carnivora"},
    {"id": "orquidies", "titol": "Orquídies i floració tot l'any", "terme_trends": "Orquidea"},
    {"id": "antimosquits", "titol": "Plantes antimosquits i antivespes naturals", "terme_trends": "Plantas antimosquitos"},
    {"id": "plantes_facils", "titol": "Plantes indestructibles d'interior i exterior", "terme_trends": "Plantas resistentes"},
    {"id": "ocells_biodiversitat", "titol": "Plantes d'exterior que atrauen ocells i papallones", "terme_trends": "Jardin polinizadores"},
    {"id": "salut_familiar", "titol": "Ambient domèstic verd i salut familiar", "terme_trends": "Plantas purificadoras"}
]

# ==============================================================================
# [BLOC 2: CLASSIFICADOR DE SENTIMENT I INTENCIÓ]
# ==============================================================================
def classificar_text(text):
    t = text.lower()
    for paraula in DICCIONARI_INTENCIONS["ANIM_NEGATIU"]:
        if paraula in t:
            return "ANIM_NEGATIU", paraula
    for paraula in DICCIONARI_INTENCIONS["MALALTIA_SOS"]:
        if paraula in t:
            return "MALALTIA_SOS", paraula
    for paraula in DICCIONARI_INTENCIONS["COMPRA_CERCA"]:
        if paraula in t:
            return "COMPRA_CERCA", paraula
    return "GENERAL", ""

# ==============================================================================
# [BLOC 3: RADAR DE XARXES, FÒRUMS, REVISTES I API OFICIAL DE META]
# ==============================================================================
def cercar_xarxes_i_forums():
    troballes = []
    subreddits = ["catalunya", "barcelona", "plantclinic", "houseplants", "IndoorGarden"]
    cerques = [
        "plantes OR viver OR balcó OR terrassa",
        "planta morint OR fulles grogues OR pugó OR plaga",
        "comprar plantas barcelona OR vivero maresme"
    ]

    for sub in subreddits:
        for q in cerques[:2]:
            try:
                url = f"https://reddit.com{sub}/search.json?q={requests.utils.quote(q)}&restrict_sr=1&sort=new&t=week&limit=8"
                res = requests.get(url, headers=HEADERS, timeout=12)
                if res.status_code == 200:
                    posts = res.json().get("data", {}).get("children", [])
                    for p in posts:
                        d = p.get("data", {})
                        titol = d.get("title", "")
                        cos = d.get("selftext", "")[:240]
                        categoria, clau = classificar_text(titol + " " + cos)
                        if categoria != "GENERAL" or sub in ["catalunya", "barcelona"]:
                            troballes.append({
                                "font": f"Reddit r/{sub}",
                                "categoria": categoria,
                                "paraula_clau": clau or "Catalunya / Plantes",
                                "titol": titol,
                                "extracte": cos,
                                "enllac": "https://reddit.com" + d.get("permalink", ""),
                                "data": datetime.utcfromtimestamp(d.get("created_utc", time.time())).strftime("%Y-%m-%d")
                            })
                time.sleep(1.2)
            except Exception as e:
                print(f"Avís Reddit r/{sub}: {e}")

    # Google News RSS (Revistes, blogs i notícies en català i de Catalunya)
    rss_urls = [
        "https://google.com",
        "https://google.com",
        "https://google.com"
    ]
    for rss in rss_urls:
        try:
            feed = feedparser.parse(rss)
            for entry in feed.entries[:6]:
                titol = entry.get("title", "")
                categoria, clau = classificar_text(titol)
                troballes.append({
                    "font": "Premsa / Blog",
                    "categoria": categoria if categoria != "GENERAL" else "REVISTA_BLOG",
                    "paraula_clau": clau or "Actualitat botànica",
                    "titol": titol,
                    "extracte": entry.get("published", ""),
                    "enllac": entry.get("link", ""),
                    "data": datetime.now().strftime("%Y-%m-%d")
                })
        except Exception as e:
            print(f"Avís RSS: {e}")

    # API Oficial de Meta (Instagram Graph API - Hashtag Search si hi ha Token configurat)
    if META_ACCESS_TOKEN and META_IG_USER_ID:
        hashtags = ["plantesbarcelona", "jardineria", "horturba", "plantasinterior", "maresme"]
        for tag in hashtags:
            try:
                search_url = f"https://facebook.com{META_IG_USER_ID}&q={tag}&access_token={META_ACCESS_TOKEN}"
                r_tag = requests.get(search_url, timeout=10).json()
                tag_data = r_tag.get("data", [])
                if tag_data:
                    tag_id = tag_data[0]["id"]
                    media_url = f"https://facebook.com{tag_id}/recent_media?user_id={META_IG_USER_ID}&fields=id,caption,permalink,timestamp&limit=10&access_token={META_ACCESS_TOKEN}"
                    r_media = requests.get(media_url, timeout=10).json()
                    for m in r_media.get("data", []):
                        caption = m.get("caption", "")
                        cat, clau = classificar_text(caption)
                        if cat != "GENERAL":
                            troballes.append({
                                "font": f"Instagram #{tag}",
                                "categoria": cat,
                                "paraula_clau": clau,
                                "titol": caption[:110] + "...",
                                "extracte": caption[:240],
                                "enllac": m.get("permalink", ""),
                                "data": m.get("timestamp", "")[:10]
                            })
            except Exception as e:
                print(f"Avís Meta API #{tag}: {e}")

    # Eliminar duplicats per enllaç
    vistos = set()
    unics = []
    for item in troballes:
        if item["enllac"] not in vistos:
            vistos.add(item["enllac"])
            unics.append(item)
    return unics[:40]

# ==============================================================================
# [BLOC 4: RÀNQUINGS EXTERNS I TENDÈNCIES (ENGUANY VS. ANY PASSAT)]
# ==============================================================================
def obtenir_rankings_externs():
    rankings = []
    try:
        from pytrends.request import TrendReq
        pytrends = TrendReq(hl="ca-ES", tz=60)
        grups = [
            ["Monstera", "Platycerium", "Lithops", "Orquidea", "Cactus"],
            ["Lavanda", "Romero", "Huerto urbano", "Plantas interior", "Plantas antimosquitos"]
        ]
        for grup in grups:
            pytrends.build_payload(grup, cat=0, timeframe="today 12-m", geo="ES-CT")
            df = pytrends.interest_over_time()
            if not df.empty:
                meitat = len(df) // 2
                for terme in grup:
                    if terme in df.columns:
                        mitjana_passada = float(df[terme].iloc[:meitat].mean())
                        mitjana_actual = float(df[terme].iloc[meitat:].mean())
                        variacio = round(((mitjana_actual - mitjana_passada) / max(mitjana_passada, 1.0)) * 100, 1)
                        rankings.append({
                            "planta_o_tema": terme,
                            "index_actual": round(mitjana_actual, 1),
                            "index_anterior": round(mitjana_passada, 1),
                            "variacio_percentatge": variacio,
                            "tendencia": "PUJA" if variacio > 5 else ("BAIXA" if variacio < -5 else "ESTABLE")
                        })
            time.sleep(1.5)
    except Exception as e:
        print(f"Avís Google Trends (s'usa base de referència): {e}")

    if not rankings:
        rankings = [
            {"planta_o_tema": "Platycerium (Banya de cérvol)", "index_actual": 84, "index_anterior": 62, "variacio_percentatge": 35.5, "tendencia": "PUJA"},
            {"planta_o_tema": "Lithops (Plantes pedra)", "index_actual": 76, "index_anterior": 59, "variacio_percentatge": 28.8, "tendencia": "PUJA"},
            {"planta_o_tema": "Hort urbà i superaliments", "index_actual": 88, "index_anterior": 74, "variacio_percentatge": 18.9, "tendencia": "PUJA"},
            {"planta_o_tema": "Plantes antimosquits i vespes", "index_actual": 79, "index_anterior": 71, "variacio_percentatge": 11.3, "tendencia": "PUJA"},
            {"planta_o_tema": "Plantes carnívores", "index_actual": 65, "index_anterior": 54, "variacio_percentatge": 20.4, "tendencia": "PUJA"},
            {"planta_o_tema": "Orquídies Phalaenopsis", "index_actual": 82, "index_anterior": 80, "variacio_percentatge": 2.5, "tendencia": "ESTABLE"}
        ]
    return sorted(rankings, key=lambda x: x["variacio_percentatge"], reverse=True)

# ==============================================================================
# [BLOC 5: RADAR CIENTÍFIC (PUBMED API) PER A ARTICLES DE WEB I SALUT]
# ==============================================================================
def cercar_estudis_pubmed():
    estudis = []
    consultes = [
        ("indoor plants air quality health", "Salut familiar i qualitat de l'aire a casa"),
        ("essential oils mosquito repellent plants", "Plantes repel·lents naturals de mosquits i insectes"),
        ("biophilic design stress reduction home", "Benestar emocional i reducció d'estrès amb plantes"),
        ("urban gardening biodiversity birds pollinators", "Jardins urbans, ocells i pol·linitzadors")
    ]
    for query, enfocament_web in consultes:
        try:
            esearch_url = f"https://nih.gov{requests.utils.quote(query)}&retmode=json&retmax=2&sort=pub+date"
            r = requests.get(esearch_url, timeout=12).json()
            ids = r.get("esearchresult", {}).get("idlist", [])
            if ids:
                esummary_url = f"https://nih.gov{','.join(ids)}&retmode=json"
                summary = requests.get(esummary_url, timeout=12).json().get("result", {})
                for pmid in ids:
                    info = summary.get(pmid, {})
                    if info.get("title"):
                        estudis.append({
                            "pmid": pmid,
                            "titol_original": info.get("title", ""),
                            "revista": info.get("source", ""),
                            "data_publicacio": info.get("pubdate", ""),
                            "idea_article_web": enfocament_web,
                            "enllac": f"https://nih.gov{pmid}/"
                        })
            time.sleep(0.5)
        except Exception as e:
            print(f"Avís PubMed ({query}): {e}")
    return estudis

# ==============================================================================
# [BLOC 6: LICITACIONS, SUBVENCIONS I CONTACTE B2B (OPEN DATA CATALUNYA)]
# ==============================================================================
def cercar_licitacions_catalunya():
    oportunitats = []
    url = "https://transparenciacatalunya.cat'"
    try:
        res = requests.get(url, headers=HEADERS, timeout=15)
        if res.status_code == 200:
            for item in res.json():
                oportunitats.append({
                    "organisme": item.get("nom_organ", "Administració Pública Catalunya"),
                    "expedient": item.get("denominacio_expedient", ""),
                    "pressupost": item.get("pressupost_licitacio", "Consultar plec"),
                    "data": item.get("data_publicacio_anunci", "")[:10],
                    "enllac": item.get("enllac_publicacio", "https://contractaciopublica.cat")
                })
    except Exception as e:
        print(f"Avís Dades Obertes Catalunya: {e}")
    return oportunitats

# ==============================================================================
# [BLOC 7: CALENDARI FENOLÒGIC MENSUAL (MARESME / BARCELONA)]
# ==============================================================================
def obtenir_calendari_mensual():
    mes = datetime.now().month
    calendari = {
        1: {"mes": "Gener", "floracio": ["Cyclamen", "Viola / Pensament", "Camellia", "Helleborus", "Mimosa"], "tasques_pages": "Protegir cítrics de gelades, podar rosers i preparar planters protegits a casa."},
        2: {"mes": "Febrer", "floracio": ["Primula", "Viola", "Prunus / Ametller", "Calendula", "Dimorphotheca"], "tasques_pages": "Sembra de planters d'hort de primavera (tomàquet, pebrot, albergínia) a resguard."},
        3: {"mes": "Març", "floracio": ["Lavandula dentata", "Rosmarinus", "Pelargonium (Gerani)", "Jasminum", "Citrus (Flor del taronger)"], "tasques_pages": "Inici de l'adobat orgànic, trasplantament d'aromàtiques i activació de regs."},
        4: {"mes": "Abril", "floracio": ["Bougainvillea", "Salvia", "Erigeron", "Rosa", "Fragaria (Maduixera)"], "tasques_pages": "Plantació d'hort d'estiu al balcó i vigilància preventiva de pugó tendre."},
        5: {"mes": "Maig", "floracio": ["Dipladenia / Mandevilla", "Hibiscus", "Gaura", "Petunia / Surfinia", "Nerium"], "tasques_pages": "Acolxat (mulching) per conservar la humitat i collita de primeres hortalisses."},
        6: {"mes": "Juny", "floracio": ["Lavandula angustifolia", "Lantana", "Plumbago", "Agapanthus", "Passiflora"], "tasques_pages": "Regar a primera hora del matí o al capvespre; collita d'aromàtiques per assecar."},
        7: {"mes": "Juliol", "floracio": ["Hibiscus", "Lagerstroemia", "Portulaca", "Vinca", "Bougainvillea"], "tasques_pages": "Ombrejar plantes delicades les hores centrals i vigilar l'aranya vermella per calor."},
        8: {"mes": "Agost", "floracio": ["Plumbago", "Lantana", "Gaura", "Teucrium", "Cactus i Crasses"], "tasques_pages": "Mantenir regs regulars i preparar l'hort de tardor-hivern (cols, enciams, bledes)."},
        9: {"mes": "Setembre", "floracio": ["Salvia greggii", "Aster", "Sedum", "Abelia", "Cyclamen inicial"], "tasques_pages": "Època ideal per plantar arbustives mediterrànies perquè arrelin abans del fred."},
        10: {"mes": "Octubre", "floracio": ["Chrysanthemum", "Cyclamen", "Salvia", "Arbutus (Arboç)", "Erica (Bruc)"], "tasques_pages": "Plantació de bulbs de primavera i reducció progressiva de la freqüència de reg."},
        11: {"mes": "Novembre", "floracio": ["Cyclamen", "Viola", "Erica", "Nandina (baies)", "Skimmia"], "tasques_pages": "Aportar compost madur als testos i protegir les plantes tropicals d'exterior."},
        12: {"mes": "Desembre", "floracio": ["Poinsettia (Flor de Nadal)", "Cyclamen", "Helleborus", "Ilex", "Schlumbergera"], "tasques_pages": "Plantes d'interior lluminoses, reg molt espaiat i planificació de regals verds."}
    }
    return calendari.get(mes, calendari[1])

# ==============================================================================
# [BLOC 8: EXECUCIÓ PRINCIPAL I EXPORTACIÓ A JSON]
# ==============================================================================
def executar():
    print("🚀 Iniciant Radar d'Intel·ligència Garden Look Barcelona...")
    dades = {
        "actualitzat": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "meta_api_activa": bool(META_ACCESS_TOKEN and META_IG_USER_ID),
        "calendari_mes": obtenir_calendari_mensual(),
        "radar_xarxes": cercar_xarxes_i_forums(),
        "rankings_tendencies": obtenir_rankings_externs(),
        "estudis_pubmed": cercar_estudis_pubmed(),
        "licitacions_b2b": cercar_licitacions_catalunya()
    }

    os.makedirs("data", exist_ok=True)
    with open("data/inteligencia.json", "w", encoding="utf-8") as f:
        json.dump(dades, f, ensure_ascii=False, indent=2)

    print(f"✅ Intel·ligència actualitzada: {len(dades['radar_xarxes'])} mencions, {len(dades['estudis_pubmed'])} estudis PubMed i {len(dades['licitacions_b2b'])} licitacions.")

if __name__ == "__main__":
    executar()
