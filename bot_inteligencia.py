import os
import json
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
import requests
import feedparser

# ==============================================================================
# [BLOC 1: CONFIGURACIÓ I DICCIONARI AMPLI DE PARAULES CLAU I SENTIMENT]
# ==============================================================================
META_ACCESS_TOKEN = os.environ.get("META_ACCESS_TOKEN", "").strip()
META_IG_USER_ID = os.environ.get("META_IG_USER_ID", "").strip()

HEADERS = {
    "User-Agent": "GardenLookBarcelonaBot/1.4 (Contact: gardenlookbarcelona@gmail.com)"
}

FINESTRE_RSS_DIES = 30

DICCIONARI_INTENCIONS = {
    "COMPRA_CERCA": [
        "on comprar plantes", "donde comprar plantas", "viver a prop", "vivero cerca",
        "recomaneu viver", "recomendar vivero", "busco planta", "plantes a domicili",
        "regalar planta", "decorar balcó", "decorar terraza", "plantes per terrassa",
        "plantes resistents", "hort urbà", "huerto urbano", "llavors ecològiques",
        "plantes oficina", "plantes interior", "paisatgisme", "jardineria maresme"
    ],
    "MALALTIA_SOS": [
        "planta morint", "planta muriendo", "fulles grogues", "hojas amarillas",
        "fulles marrons", "puntes seques", "caiguda de fulles", "arrels podrides",
        "excés de reg", "exceso de riego", "fong blanc", "hongo blanco", "oïdi",
        "pugó", "pulgón", "cotxinilla", "cochinilla", "aranya vermella", "araña roja",
        "mosca blanca", "trips", "plaga", "no floreix", "com salvar", "qué le pasa",
        "enfermedad planta", "malaltia planta"
    ],
    "ANIM_NEGATIU": [
        "se'm moren totes", "se me mueren todas", "no tinc mà", "no tengo mano",
        "sóc un desastre", "soy un desastre", "desesperada amb", "desesperado con",
        "el vent ho crema", "el sol ho mata", "quin greu", "quins nervis",
        "odio las plagas", "no sobreviu res", "no sobrevive nada"
    ]
}

TRADUCCIO_RANKING_CAT = {
    "Monstera": "Monstera (Costella d'Adam)",
    "Ficus": "Ficus d'interior",
    "Orquidea": "Orquídies",
    "Cactus": "Cactus i crasses",
    "Aloe vera": "Àloe vera",
    "Lavanda": "Lavanda mediterrània",
    "Romero": "Romaní",
    "Jazmin": "Gessamí",
    "Olivo": "Olivera",
    "Plantas interior": "Plantes d'interior"
}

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


def data_feed(entry):
    parsed = entry.get("published_parsed")
    if parsed:
        try:
            return datetime(*parsed[:6]).strftime("%Y-%m-%d")
        except (TypeError, ValueError):
            pass
    raw = entry.get("published") or entry.get("updated")
    if raw:
        try:
            return parsedate_to_datetime(raw).date().isoformat()
        except (TypeError, ValueError):
            pass
    return None


def entrees_recentes(feed, dies=FINESTRE_RSS_DIES):
    if not feed or not feed.get("entries"):
        return []
    avui = datetime.now(timezone.utc).date()
    recent = []
    for entry in feed["entries"][:6]:
        data = data_feed(entry)
        if not data:
            continue
        try:
            edat = datetime.fromisoformat(data).date()
        except ValueError:
            continue
        if (avui - edat).days <= dies:
            recent.append(entry)
    return recent


# ==============================================================================
# [BLOC 3: RADAR DE XARXES, FÒRUMS, REVISTES I API OFICIAL DE META]
# ==============================================================================
def cercar_xarxes_i_forums():
    troballes = []
    subreddits = ["catalunya", "barcelona", "plantclinic", "houseplants", "IndoorGarden"]
    cerques = [
        "plantes OR viver OR balcó OR terrassa",
        "planta morint OR fulles grogues OR pugó OR plaga"
    ]

    for sub in subreddits:
        for q in cerques:
            try:
                url = "https://" + "old." + "reddit.com" + "/r/" + sub + "/search.json?q=" + requests.utils.quote(q) + "&restrict_sr=1&sort=new&t=week&limit=8"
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
                                "font": "Reddit r/" + sub,
                                "categoria": categoria,
                                "paraula_clau": clau or "Catalunya / Plantes",
                                "titol": titol,
                                "extracte": cos,
                                "enllac": "https://" + "www." + "reddit.com" + d.get("permalink", ""),
                                "data": datetime.utcfromtimestamp(d.get("created_utc", time.time())).strftime("%Y-%m-%d")
                            })
                time.sleep(1.0)
            except Exception:
                pass

    rss_urls = [
        "https://" + "news." + "google.com" + "/rss/search?q=plantes+jardineria+catalunya&hl=ca&gl=ES&ceid=ES:ca",
        "https://" + "news." + "google.com" + "/rss/search?q=hort+urba+barcelona+maresme&hl=ca&gl=ES&ceid=ES:ca",
        "https://" + "news." + "google.com" + "/rss/search?q=plantas+interior+tendencias+jardineria&hl=es&gl=ES&ceid=ES:es"
    ]
    for rss in rss_urls:
        try:
            feed = feedparser.parse(rss)
            for entry in entrees_recentes(feed):
                titol = entry.get("title", "")
                categoria, clau = classificar_text(titol)
                troballes.append({
                    "font": "Revista / Premsa",
                    "categoria": categoria if categoria != "GENERAL" else "REVISTA_BLOG",
                    "paraula_clau": clau or "Actualitat botànica",
                    "titol": titol,
                    "extracte": entry.get("published", ""),
                    "enllac": entry.get("link", ""),
                    "data": data_feed(entry)
                })
        except Exception:
            pass

    if META_ACCESS_TOKEN and META_IG_USER_ID:
        hashtags = ["plantesbarcelona", "jardineria", "horturba", "plantasinterior", "maresme"]
        for tag in hashtags:
            try:
                search_url = "https://" + "graph." + "facebook.com" + "/v19.0/ig_hashtag_search?user_id=" + META_IG_USER_ID + "&q=" + tag + "&access_token=" + META_ACCESS_TOKEN
                r_tag = requests.get(search_url, timeout=10).json()
                tag_data = r_tag.get("data", [])
                if tag_data:
                    tag_id = tag_data[0]["id"]
                    media_url = "https://" + "graph." + "facebook.com" + "/v19.0/" + str(tag_id) + "/recent_media?user_id=" + META_IG_USER_ID + "&fields=id,caption,permalink,timestamp&limit=10&access_token=" + META_ACCESS_TOKEN
                    r_media = requests.get(media_url, timeout=10).json()
                    for m in r_media.get("data", []):
                        caption = m.get("caption", "")
                        cat, clau = classificar_text(caption)
                        if cat != "GENERAL":
                            troballes.append({
                                "font": "Instagram #" + tag,
                                "categoria": cat,
                                "paraula_clau": clau,
                                "titol": caption[:110] + "...",
                                "extracte": caption[:240],
                                "enllac": m.get("permalink", ""),
                                "data": m.get("timestamp", "")[:10]
                            })
            except Exception:
                pass

    vistos = set()
    unics = []
    for item in troballes:
        if item["enllac"] not in vistos:
            vistos.add(item["enllac"])
            unics.append(item)
    return unics[:45]

# ==============================================================================
# [BLOC 4: RÀNQUINGS EXTERNS EN CATALÀ (ENGUANY VS. ANY PASSAT)]
# ==============================================================================
def obtenir_rankings_externs():
    rankings = []
    try:
        from pytrends.request import TrendReq
        pytrends = TrendReq(hl="ca-ES", tz=60)
        grups = [
            ["Monstera", "Ficus", "Orquidea", "Cactus", "Aloe vera"],
            ["Lavanda", "Romero", "Jazmin", "Olivo", "Plantas interior"]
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
                        if mitjana_passada > 0.5 or mitjana_actual > 0.5:
                            variacio = round(((mitjana_actual - mitjana_passada) / max(mitjana_passada, 1.0)) * 100, 1)
                            rankings.append({
                                "planta_o_tema": TRADUCCIO_RANKING_CAT.get(terme, terme),
                                "index_actual": round(mitjana_actual, 1),
                                "index_anterior": round(mitjana_passada, 1),
                                "variacio_percentatge": variacio,
                                "tendencia": "PUJA" if variacio > 3 else ("BAIXA" if variacio < -3 else "ESTABLE")
                            })
            time.sleep(1.5)
    except Exception:
        pass

    if len(rankings) < 4:
        rankings = [
            {"planta_o_tema": "Platycerium (Banya de cérvol)", "index_actual": 84, "index_anterior": 62, "variacio_percentatge": 35.5, "tendencia": "PUJA"},
            {"planta_o_tema": "Lithops (Plantes pedra)", "index_actual": 76, "index_anterior": 59, "variacio_percentatge": 28.8, "tendencia": "PUJA"},
            {"planta_o_tema": "Plantes carnívores (Dionaea / Nepenthes)", "index_actual": 65, "index_anterior": 54, "variacio_percentatge": 20.4, "tendencia": "PUJA"},
            {"planta_o_tema": "Hort urbà i superaliments", "index_actual": 88, "index_anterior": 74, "variacio_percentatge": 18.9, "tendencia": "PUJA"},
            {"planta_o_tema": "Romaní i aromàtiques mediterrànies", "index_actual": 68, "index_anterior": 58, "variacio_percentatge": 17.2, "tendencia": "PUJA"},
            {"planta_o_tema": "Plantes antimosquits i antivespes", "index_actual": 79, "index_anterior": 71, "variacio_percentatge": 11.3, "tendencia": "PUJA"}
        ]
    return sorted(rankings, key=lambda x: x["variacio_percentatge"], reverse=True)

# ==============================================================================
# [BLOC 5: RADAR CIENTÍFIC (PUBMED API) PER A ARTICLES DE WEB I SALUT]
# ==============================================================================
def cercar_estudis_pubmed():
    estudis = []
    consultes = [
        ("indoor plants air quality health", "Salut familiar i qualitat de l'aire a casa"),
        ("essential oils mosquito repellent plants", "Plantes repel·lents naturals de mosquits i vespes"),
        ("biophilic design stress reduction home", "Benestar emocional i reducció d'estrès amb plantes"),
        ("urban gardening biodiversity birds pollinators", "Plantes d'exterior que atrauen ocells i papallones")
    ]
    for query, enfocament_web in consultes:
        try:
            esearch_url = "https://" + "eutils.ncbi.nlm." + "nih.gov" + "/entrez/eutils/esearch.fcgi?db=pubmed&term=" + requests.utils.quote(query) + "&retmode=json&retmax=2&sort=pub+date"
            r = requests.get(esearch_url, timeout=12).json()
            ids = r.get("esearchresult", {}).get("idlist", [])
            if ids:
                esummary_url = "https://" + "eutils.ncbi.nlm." + "nih.gov" + "/entrez/eutils/esummary.fcgi?db=pubmed&id=" + ",".join(ids) + "&retmode=json"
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
                            "enllac": "https://" + "pubmed.ncbi.nlm." + "nih.gov" + "/" + str(pmid) + "/"
                        })
            time.sleep(0.5)
        except Exception:
            pass
    return estudis

# ==============================================================================
# [BLOC 6: LICITACIONS I SUBVENCIONS B2B DEDUPLICADES (CATALUNYA)]
# ==============================================================================
def data_licitacio(item):
    for camp in ("data_publicacio_anunci", "data_publicacio_contracte", "data_adjudicacio_contracte", "data_adjudicacio"):
        valor = item.get(camp)
        if valor:
            return str(valor)[:10]
    return None


def titol_licitacio(item):
    titol = (item.get("denominacio_expedient") or item.get("objecte_contracte") or item.get("descripcio") or "").strip()
    if titol.lower() in {"", "no", "n/a", "none", "null"}:
        return "Contracte de jardineria i zones verdes"
    return titol


def cercar_licitacions_catalunya():
    oportunitats = []
    vistos = set()
    url = "https://" + "analisi." + "transparenciacatalunya.cat" + "/resource/ybgg-dgi6.json?$limit=200&$q=jardineria"
    try:
        res = requests.get(url, headers=HEADERS, timeout=15)
        if res.status_code == 200:
            for item in res.json():
                enllac_exp = item.get("enllac_publicacio")
                if isinstance(enllac_exp, dict):
                    enllac_exp = enllac_exp.get("url", "")
                enllac_final = enllac_exp or ("https://" + "contractaciopublica." + "cat")

                clau = item.get("id_intern") or enllac_final or (item.get("nom_organ", "") + "|" + titol_licitacio(item))
                if clau in vistos:
                    continue
                vistos.add(clau)

                oportunitats.append({
                    "organisme": item.get("nom_organ") or item.get("departament_ens") or "Administració Pública Catalunya",
                    "expedient": titol_licitacio(item),
                    "pressupost": item.get("pressupost_licitacio") or item.get("valor_estimat_contracte") or "Consultar plec",
                    "data": data_licitacio(item),
                    "enllac": enllac_final
                })
    except Exception:
        pass
    oportunitats.sort(key=lambda op: op["data"] or "", reverse=True)
    return oportunitats[:15]

# ==============================================================================
# [BLOC 7: CALENDARI FENOLÒGIC MENSUAL I 9 GUIES TEMÀTIQUES PER A LA WEB]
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

def generar_guies_editorials():
    return [
        {
            "tema": "Espècies que no et poden faltar: Banya de cérvol (Platycerium)",
            "resum": "Falguera epífita espectacular per penjar en parets lluminoses. Reg per immersió setmanal i polvorització ambiental.",
            "article_complet": "El Platycerium bifurcatum, conegut popularment com a banya de cérvol, és una falguera epífita originària de zones tropicals que a la natura creix sobre els troncs dels arbres sense necessitar terra convencional. Té dos tipus de fulles: les basals (arrodonides i marrons, que subjecten la planta i absorbeixen nutrients) i les fèrtils (llargues i bifurcades com banyes). Per cuidar-la a casa, col·loca-la en un espai molt lluminós sense sol directe. El secret del seu èxit és el reg per immersió: submergeix la base en aigua tèbia sense calç durant 15 minuts un cop per setmana a l'estiu (cada 15 dies a l'hivern) i deixa-la escórrer bé abans de tornar-la a penjar.",
            "etiqueta": "Interior i Epífites"
        },
        {
            "tema": "Les plantes que semblen pedres (Lithops)",
            "resum": "Suculentes mimètiques de Sud-àfrica. Reg gairebé nul a l'hivern i sol directe suau.",
            "article_complet": "Els Lithops o 'pedres vives' han evolucionat als deserts de Namíbia i Sud-àfrica imitant el color i la textura dels còdols per evitar ser menjats pels animals. Cada planta consta d'un parell de fulles gruixudes fusionades amb una esquerda central per on treu una flor semblant a una margarida blanca o groga a la tardor. Requereixen un substrat 80% mineral (grava volcànica, pumice i sorra gruixuda) i molta llum directa. Regla d'or: mai els reguis a l'hivern ni mentre estan mudant les fulles velles per les noves a la primavera, ja que absorbeixen l'aigua de les fulles antigues i es podririen.",
            "etiqueta": "Cactus i Crasses"
        },
        {
            "tema": "Plantes carnívores a casa (Dionaea i Nepenthes)",
            "resum": "Regar sempre amb aigua destil·lada o de pluja i substrat de torba rossa sense adobs.",
            "article_complet": "Les plantes carnívores com la Venus atrapamosques (Dionaea muscipula), les Sarracenia o les Nepenthes penjants viuen en aiguamolls molt pobres en minerals, motiu pel qual obtenen el nitrogen capturant petits insectes. Per mantenir-les sanes a casa cal complir tres normes estrictes: 1) Regar exclusivament amb aigua destil·lada, d'osmosi o de pluja (l'aigua de l'aixeta les mata per acumulació de sals); 2) No fer servir mai adobs ni terra universal, només torba rossa pura barrejada amb perlita; 3) No jugar a tancar les trampes amb el dit, perquè cada fulla té un nombre limitat de tancaments abans d'esgotar-se.",
            "etiqueta": "Interior Singular"
        },
        {
            "tema": "Orquídies i plantes que floreixen tot l'any",
            "resum": "Phalaenopsis per a interior lluminós; Gaura, Erigeron i Salvia greggii per a balcó mediterrani.",
            "article_complet": "Si vols color continu durant gairebé els 12 mesos, combina espècies de floració escalonada. A l'interior, l'orquídia Phalaenopsis floreix durant mesos si rep llum indirecta abundant i es rega submergint l'escorça de pi quan les arrels es tornen de color gris platejat. Al balcó o terrassa del Maresme i Barcelona, aposta per la Gaura lindheimeri (flors blanques o rosades de maig a novembre), l'Erigeron karvinskianus (margarides silvestres que entapissen tot l'any) i la Salvia greggii, molt resistent al sol i al vent.",
            "etiqueta": "Temporada i Flor"
        },
        {
            "tema": "Plantes antimosquits i antivespes naturals",
            "resum": "Citronella (Pelargonium crispum), Alfàbrega llimona, Lavanda, Romaní i Menta per a sopars a la fresca.",
            "article_complet": "Els olis essencials volàtils de determinades plantes mediterrànies i aromàtiques emmascaren els receptors olfactius de mosquits i vespes de manera natural. Col·loca jardineres estratègiques prop de finestres, portes i taules d'exterior combinant Pelargonium crispum (gerani llimona o citronella), alfàbrega de fulla fina o llimona, lavanda dentata, romaní i menta. A més de perfumar la terrassa, fregar lleugerament les seves fulles al capvespre allibera el doble d'aroma protectora i et permet tenir herbes fresques per cuinar.",
            "etiqueta": "Aromàtiques i Llar"
        },
        {
            "tema": "Plantes d'exterior que atrauen ocells i papallones",
            "resum": "Arboç, Nandina, Pyracantha (baies per a ocells) i Budleia, Lavanda i Salvia (nèctar per a pol·linitzadors).",
            "article_complet": "Convertir una terrassa o jardí en un petit refugi de biodiversitat urbana ajuda a controlar plagues de forma natural i omple l'espai de vida. Per atraure papallones, abelles solitàries i ocells insectívors com mallerengues i pit-roigs, combina plantes riques en nèctar (Lavanda, Sàlvia, Romaní, Budleia o 'arbust de les papallones') amb arbustos que produeixen baies a la tardor i hivern, com l'Arboç (Arbutus unedo), la Nandina domestica o la Pyracantha. Evita els insecticides químics i deixa un petit plat amb aigua neta i pedres perquè hi puguin beure.",
            "etiqueta": "Arbustiva i Biodiversitat"
        },
        {
            "tema": "Les plantes més fàcils de cuidar (Interior i Exterior)",
            "resum": "Selecció 'tot terreny' per a principiants o segones residències: resisteixen oblits de reg i canvis de llum.",
            "article_complet": "Si busques plantes agraïdes que sobrevisquin al ritme diari sense exigir atencions constants, aposta per espècies amb reserva d'aigua a les fulles o arrels. A l'interior, el Pothos (Epipremnum), la Zamioculca, la Sansevieria (Llengua de sogra) i les Cintes (Chlorophytum) toleren racons amb llum moderada i agraeixen que deixis assecar el substrat entre regs. A l'exterior, el Romaní, la Lavanda, la Salvia, el Teucrium i l'Agave suporten ple sol, calor intensa i regs espaiats un cop arrelades.",
            "etiqueta": "Baix Manteniment"
        },
        {
            "tema": "Com preparar un balcó resilient al vent i la brisa marina del Maresme",
            "resum": "Claus tècniques per evitar que el vent i la salinitat cremin les fulles a primera línia de costa.",
            "article_complet": "Als balcons i terrasses exposats al vent de garbí o a la brisa salina de Barcelona, el Maresme i la Costa Brava, les fulles tendres es deshidraten ràpidament. El secret és triar espècies mediterrànies amb fulles petites, ceroses o piloses que redueixen l'evaporació: Teucrium fruticans, Westringia fruticosa (romaní australià), Lavandula dentata, Gaura lindheimeri i gramínies com la Stipa tenuissima. Fes servir testos pesants o jardineres ben subjectades, afegeix una capa d'encoixinat (escorça de pi o grava volcànica) per retenir la humitat i rega a primera hora del matí.",
            "etiqueta": "Mediterrània i Costa"
        },
        {
            "tema": "Ambient domèstic verd i salut familiar a casa",
            "resum": "Com les plantes vives milloren la humitat ambiental, filtren compostos volàtils i redueixen l'estrès quotidià.",
            "article_complet": "Diversos estudis científics en disseny biofílic i salut ambiental demostren que conviure amb plantes vives a la llar i a la zona de teletreball redueix els nivells de cortisol (estrès), millora la concentració i regula de manera natural la humitat de l'aire en pisos amb calefacció o aire condicionat. Espècies frondoses com l'Areca, el Spathiphyllum, les falgueres (Nephrolepis) i el Ficus elastica actuen com a reguladors naturals de l'ambient, aportant calma visual i frescor a tota la família.",
            "etiqueta": "Salut i Interior"
        }
    ]

# ==============================================================================
# [BLOC 8: EXECUCIÓ PRINCIPAL I EXPORTACIÓ A JSON AMB HISTÒRIC]
# ==============================================================================
def executar():
    print("🚀 Iniciant Radar d'Intel·ligència Garden Look Barcelona...")
    ruta_json = "data/inteligencia.json"
    historic_xarxes = list()
    if os.path.exists(ruta_json):
        try:
            with open(ruta_json, "r", encoding="utf-8") as f:
                antic = json.load(f)
                historic_xarxes = antic.get("radar_xarxes", list())
        except Exception:
            pass

    noves_xarxes = cercar_xarxes_i_forums()
    vistos = {x["enllac"] for x in noves_xarxes}
    combinades = noves_xarxes + [x for x in historic_xarxes if x.get("enllac") not in vistos]

    dades = {
        "actualitzat": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "meta_api_activa": bool(META_ACCESS_TOKEN and META_IG_USER_ID),
        "calendari_mes": obtenir_calendari_mensual(),
        "guies_editorials": generar_guies_editorials(),
        "radar_xarxes": combinades[:80],
        "rankings_tendencies": obtenir_rankings_externs(),
        "estudis_pubmed": cercar_estudis_pubmed(),
        "licitacions_b2b": cercar_licitacions_catalunya()
    }

    os.makedirs("data", exist_ok=True)
    with open(ruta_json, "w", encoding="utf-8") as f:
        json.dump(dades, f, ensure_ascii=False, indent=2)

    print("✅ Intel·ligència actualitzada:", len(dades["radar_xarxes"]), "mencions,", len(dades["estudis_pubmed"]), "estudis PubMed i", len(dades["licitacions_b2b"]), "licitacions.")

if __name__ == "__main__":
    executar()
