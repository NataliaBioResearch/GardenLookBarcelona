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


if __name__ == "__main__":
    unittest.main()
