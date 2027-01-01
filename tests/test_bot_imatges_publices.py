import csv
import json
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import bot_imatges_publices


class BuscarImatgeGbifTests(unittest.TestCase):
    @patch("bot_imatges_publices.requests.get")
    def test_uses_only_permissively_licensed_matching_species_images(self, get):
        occurrence_response = MagicMock()
        occurrence_response.json.return_value = {
            "results": [
                {
                    "key": "wrong-species",
                    "scientificName": "Mentha aquatica",
                    "license": "http://creativecommons.org/licenses/by/4.0/",
                    "media": [
                        {
                            "type": "StillImage",
                            "identifier": "https://example.org/wrong.jpg",
                        }
                    ],
                },
                {
                    "key": "noncommercial",
                    "scientificName": "Mentha spicata",
                    "license": "http://creativecommons.org/licenses/by-nc/4.0/",
                    "media": [
                        {
                            "type": "StillImage",
                            "identifier": "https://example.org/noncommercial.jpg",
                        }
                    ],
                },
                {
                    "key": "licensed",
                    "scientificName": "Mentha spicata L.",
                    "license": "http://creativecommons.org/licenses/by/4.0/",
                    "rightsHolder": "Garden photographer",
                    "media": [
                        {
                            "type": "StillImage",
                            "identifier": "https://example.org/licensed.jpg",
                            "title": "Spearmint",
                        }
                    ],
                },
            ]
        }
        image_response = MagicMock()
        image_response.content = b"\xff\xd8\xff" + b"x" * 4500
        get.side_effect = [occurrence_response, image_response]

        image = bot_imatges_publices.buscar_imatge_gbif("Mentha spicata")

        self.assertEqual(image["extension"], ".jpg")
        self.assertEqual(image["attribution"]["title"], "Spearmint")
        self.assertEqual(image["attribution"]["source"], "https://www.gbif.org/occurrence/licensed")
        self.assertEqual(image["attribution"]["license"], "CC BY 4.0")
        self.assertEqual(image["attribution"]["creator"], "Garden photographer")
        self.assertEqual(get.call_count, 2)

    @patch("bot_imatges_publices.buscar_imatge_gbif", return_value={"content": b"gbif"})
    @patch("bot_imatges_publices.buscar_imatge_inaturalist", return_value=None)
    @patch("bot_imatges_publices.requests.get")
    def test_falls_back_to_gbif_after_commons_and_inaturalist(self, get, _inat, gbif):
        commons_response = MagicMock()
        commons_response.json.return_value = {"query": {"pages": {}}}
        get.return_value = commons_response

        image = bot_imatges_publices.buscar_imatge_publica("Mentha spicata")

        self.assertEqual(image, {"content": b"gbif"})
        gbif.assert_called_once_with("Mentha spicata")


class BuscarImatgeRepresentativaTests(unittest.TestCase):
    @patch("bot_imatges_publices.buscar_imatge_gbif", return_value=None)
    @patch("bot_imatges_publices.buscar_imatge_inaturalist", return_value=None)
    @patch(
        "bot_imatges_publices.buscar_imatge_commons",
        side_effect=[
            None,
            {
                "content": b"representative",
                "attribution": {"title": "Achyranthes species"},
            },
        ],
    )
    def test_falls_back_to_a_labeled_genus_image(self, commons, _inat, _gbif):
        image = bot_imatges_publices.buscar_imatge_publica("Achyranthes 'Panache de bailly'")

        self.assertEqual(image["content"], b"representative")
        self.assertTrue(image["attribution"]["representative"])
        self.assertEqual(
            [call.args[0] for call in commons.call_args_list],
            ["Achyranthes Panache", "Achyranthes"],
        )

    @patch("bot_imatges_publices.buscar_imatge_gbif", return_value=None)
    @patch("bot_imatges_publices.buscar_imatge_inaturalist", return_value=None)
    @patch("bot_imatges_publices.buscar_imatge_commons", return_value=None)
    def test_does_not_search_generic_mix_names(self, commons, _inat, _gbif):
        image = bot_imatges_publices.buscar_imatge_publica("CRASAS MIX")

        self.assertIsNone(image)
        commons.assert_not_called()

    @patch("bot_imatges_publices.requests.get")
    def test_rejects_animal_photo_matching_a_plant_genus_name(self, get):
        response = MagicMock()
        response.json.return_value = {
            "query": {
                "pages": {
                    "1": {
                        "title": "File:Citrus fiddler crab (Austruca citrus).jpg",
                        "imageinfo": [{
                            "url": "https://example.org/crab.jpg",
                            "thumburl": "https://example.org/crab-thumb.jpg",
                            "extmetadata": {
                                "ImageDescription": {"value": "Austruca citrus, a fiddler crab"},
                                "LicenseShortName": {"value": "CC BY 4.0"},
                                "Artist": {"value": "Photographer"},
                            },
                        }],
                    },
                },
            },
        }
        get.return_value = response

        self.assertIsNone(bot_imatges_publices.buscar_imatge_commons("Citrus"))
        self.assertEqual(get.call_count, 2)

    def test_resolves_a_generic_citrus_name_from_its_viver_description(self):
        self.assertEqual(
            bot_imatges_publices.nom_per_cercar_imatge({
                "nom_botanic": "CITRUS",
                "detall": "LIMON LLIMO 25 Limonero Eureka E",
            }),
            "Citrus limon",
        )

    @patch("bot_imatges_publices.buscar_imatge_gbif", return_value=None)
    @patch("bot_imatges_publices.buscar_imatge_inaturalist", return_value=None)
    @patch(
        "bot_imatges_publices.buscar_imatge_commons",
        side_effect=[
            None,
            {"content": b"representative", "attribution": {"title": "Achyranthes species"}},
            None,
        ],
    )
    def test_reuses_a_genus_fallback_for_other_species(self, commons, _inat, _gbif):
        cached_images = {}

        first = bot_imatges_publices.buscar_imatge_publica("Achyranthes carminata", cached_images)
        second = bot_imatges_publices.buscar_imatge_publica("Achyranthes panache", cached_images)

        self.assertIs(first, second)
        self.assertEqual(
            [call.args[0] for call in commons.call_args_list],
            ["Achyranthes carminata", "Achyranthes", "Achyranthes panache"],
        )


class LlistatImatgesPendentsTests(unittest.TestCase):
    def test_writes_catalog_entries_without_existing_images(self):
        with tempfile.TemporaryDirectory() as tmp:
            report_path = os.path.join(tmp, "llistat.csv")
            with patch.object(bot_imatges_publices, "DIR_PENDENTS", tmp), patch.object(
                bot_imatges_publices, "RUTA_IMATGES_PENDENTS", report_path
            ):
                bot_imatges_publices.generar_llistat_imatges_pendents([
                    {"ean": "123", "nom_botanic": "Citrus limon", "imatge": ""},
                    {"ean": "456", "nom_botanic": "Mentha spicata", "imatge": "missing.jpg"},
                    {"ean": "789", "nom_botanic": "Rosa canina", "imatge": ""},
                ])

            with open(report_path, encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([row["ean"] for row in rows], ["123", "456", "789"])

    def test_excludes_archived_products_from_the_pending_image_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            report_path = os.path.join(tmp, "llistat.csv")
            with patch.object(bot_imatges_publices, "DIR_PENDENTS", tmp), patch.object(
                bot_imatges_publices, "RUTA_IMATGES_PENDENTS", report_path
            ):
                bot_imatges_publices.generar_llistat_imatges_pendents([
                    {"ean": "123", "nom_botanic": "Citrus limon", "imatge": ""},
                    {
                        "ean": "456",
                        "nom_botanic": "Mentha spicata",
                        "imatge": "",
                        "disponible": False,
                    },
                ])

            with open(report_path, encoding="utf-8", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual([row["ean"] for row in rows], ["123"])

    def test_does_not_search_for_images_for_archived_products(self):
        with tempfile.TemporaryDirectory() as tmp:
            catalog_path = os.path.join(tmp, "catalog.json")
            with open(catalog_path, "w", encoding="utf-8") as catalog_file:
                json.dump([{
                    "ean": "123",
                    "nom_botanic": "Citrus limon",
                    "disponible": False,
                    "imatge": "",
                }], catalog_file)

            with patch.object(bot_imatges_publices, "RUTES_CATALEG", (catalog_path,)), patch.object(
                bot_imatges_publices, "RUTA_CREDITS", os.path.join(tmp, "credits.json")
            ), patch.object(
                bot_imatges_publices, "RUTA_IMATGES_REBUTJADES", os.path.join(tmp, "rejected.json")
            ), patch.object(
                bot_imatges_publices, "DIR_PENDENTS", os.path.join(tmp, "pending")
            ), patch.object(
                bot_imatges_publices,
                "RUTA_IMATGES_PENDENTS",
                os.path.join(tmp, "pending", "llistat.csv"),
            ), patch(
                "bot_imatges_publices.buscar_imatge_publica",
                side_effect=AssertionError("archived products must not trigger image searches"),
            ) as search:
                bot_imatges_publices.executar()

            search.assert_not_called()

    def test_moves_rejected_files_to_the_review_folder_and_records_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            photos = os.path.join(tmp, "photos")
            rejected = os.path.join(tmp, "rejected")
            os.makedirs(photos)
            source = os.path.join(photos, "123.jpg")
            with open(source, "wb") as f:
                f.write(b"discarded")
            with patch.object(bot_imatges_publices, "DIR_FOTOS", photos), patch.object(
                bot_imatges_publices, "DIR_DESCARTADES", rejected
            ):
                bot_imatges_publices.enviar_a_descartades("123", "Not the same species")

            self.assertFalse(os.path.exists(source))
            with open(os.path.join(rejected, "123.jpg"), "rb") as f:
                self.assertEqual(f.read(), b"discarded")
            with open(os.path.join(rejected, "123.txt"), encoding="utf-8") as f:
                self.assertEqual(f.read().strip(), "Not the same species")


if __name__ == "__main__":
    unittest.main()
