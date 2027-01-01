import time
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

import bot_inteligencia as bi


def item_licitacio(id_intern, organism, titol, anunci=None, contracte=None, adjudicacio=None, enllac=None):
    return {
        "id_intern": id_intern,
        "nom_organ": organism,
        "denominacio_expedient": titol,
        "objecte_contracte": titol,
        "data_publicacio_anunci": anunci,
        "data_publicacio_contracte": contracte,
        "data_adjudicacio_contracte": adjudicacio,
        "enllac_publicacio": {"url": enllac or f"https://example.cat/{id_intern}"},
    }


class TestsDadesLicitacions(unittest.TestCase):
    def test_data_licitacio_prefereix_l_anunci(self):
        item = item_licitacio("1", "A", "T", anunci="2026-01-02T00:00:00.000", contracte="2026-03-04T00:00:00.000")
        self.assertEqual(bi.data_licitacio(item), "2026-01-02")

    def test_data_licitacio_caigua_a_la_publicacio_del_contracte(self):
        item = item_licitacio("2", "B", "T", contracte="2026-11-09T14:32:00.000")
        self.assertEqual(bi.data_licitacio(item), "2026-11-09")

    def test_data_licitacio_returna_none_si_no_hi_ha_cap_data(self):
        item = item_licitacio("3", "C", "T")
        self.assertIsNone(bi.data_licitacio(item))

    def test_titol_generic_quan_la_font_di_no(self):
        item = item_licitacio("4", "D", "No")
        self.assertEqual(bi.titol_licitacio(item), "Contracte de jardineria i zones verdes")

    @patch("bot_inteligencia.requests.get")
    def test_conserva_licitacions_d_anteriors_i_amb_data_de_contracte(self, get):
        get.return_value.status_code = 200
        get.return_value.json.return_value = [
            item_licitacio("10", "Ajuntament A", "Contracte 2025", anunci="2025-03-01T00:00:00.000"),
            item_licitacio("11", "Ajuntament B", "Contracte 2026", anunci="2026-08-04T00:00:00.000"),
            item_licitacio("12", "Ajuntament C", "Sense anunci", contracte="2026-11-09T14:32:00.000"),
            item_licitacio("13", "Ajuntament D", "Sense data", enllac="https://example.cat/13"),
        ]

        resultat = bi.cercar_licitacions_catalunya()

        self.assertEqual(len(resultat), 4)
        self.assertEqual(
            [op["expedient"] for op in resultat],
            ["Sense anunci", "Contracte 2026", "Contracte 2025", "Sense data"],
        )
        self.assertEqual(resultat[2]["data"], "2025-03-01")
        self.assertIsNone(resultat[3]["data"])

    @patch("bot_inteligencia.requests.get")
    def test_deduplica_per_id_intern(self, get):
        get.return_value.status_code = 200
        get.return_value.json.return_value = [
            item_licitacio("20", "A", "Títol"),
            item_licitacio("20", "A", "Títol duplicat"),
        ]

        resultat = bi.cercar_licitacions_catalunya()

        self.assertEqual(len(resultat), 1)


class TestsRadar(unittest.TestCase):
    def test_data_feed_amb_struct_time(self):
        parsed = time.strptime("2026-11-22 08:00:00", "%Y-%m-%d %H:%M:%S")
        self.assertEqual(bi.data_feed({"published_parsed": parsed}), "2026-11-22")

    def test_data_feed_amb_data_rss(self):
        self.assertEqual(bi.data_feed({"published": "Sun, 22 Nov 2026 08:00:00 GMT"}), "2026-11-22")

    def test_data_feed_returna_none_si_no_hi_ha_data(self):
        self.assertIsNone(bi.data_feed({}))

    def test_entrees_recentes_filtra_velles_i_sense_data(self):
        avui = datetime.now(timezone.utc)
        parsed = time.strptime(avui.strftime("%Y-%m-%d %H:%M:%S"), "%Y-%m-%d %H:%M:%S")
        feed = {"entries": [
            {"title": "Recenta", "published_parsed": parsed},
            {"title": "Vella", "published": "Sun, 01 Jan 2020 08:00:00 GMT"},
            {"title": "Sense data"},
        ]}

        recent = bi.entrees_recentes(feed)

        self.assertEqual([entry["title"] for entry in recent], ["Recenta"])


if __name__ == "__main__":
    unittest.main()