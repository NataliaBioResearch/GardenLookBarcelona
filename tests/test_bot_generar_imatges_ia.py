import base64
import json
import os
import shutil
import tempfile
import unittest
from io import BytesIO
from unittest.mock import MagicMock, patch

from PIL import Image

import bot_generar_imatges_ia


class PromptTests(unittest.TestCase):
    def test_prompt_uses_the_full_catalog_description_as_reference(self):
        prompt = bot_generar_imatges_ia.construir_prompt({
            "nom_botanic": "Citrus limon",
            "nom_comu": "Llimoner",
            "categoria": "FRUITERS",
            "descripcio": "Fulles perennes i fruit groc.",
            "detall": "Llimoner Eureka en test.",
        })
        self.assertIn("Citrus limon", prompt)
        self.assertIn("Fulles perennes i fruit groc.", prompt)
        self.assertIn("Llimoner Eureka en test.", prompt)
        self.assertIn("not a photograph of the exact nursery specimen", prompt)

    def test_prompt_does_not_truncate_long_catalog_descriptions(self):
        description = "a" * 1300
        prompt = bot_generar_imatges_ia.construir_prompt({"descripcio": description})
        self.assertIn(description, prompt)


class ParseGeneratedImageTests(unittest.TestCase):
    def test_decodes_a_png_image_from_the_gemini_response(self):
        image_bytes = b"\x89PNG\r\n\x1a\n" + b"test"
        image_data = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "inlineData": {
                            "mimeType": "image/png",
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        },
                    }],
                },
            }],
        }
        self.assertEqual(
            bot_generar_imatges_ia.descodificar_imatge_generada(image_data),
            (image_bytes, ".png"),
        )

    def test_adds_the_brand_watermark_to_generated_image_pixels(self):
        original = BytesIO()
        Image.new("RGB", (320, 240), "white").save(original, format="PNG")

        watermarked = bot_generar_imatges_ia.afegir_marca_aigua(
            original.getvalue(), ".png"
        )

        with Image.open(BytesIO(watermarked)) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.size, (320, 240))
            self.assertNotEqual(
                image.getpixel((image.width - 15, image.height - 15)),
                (255, 255, 255, 255),
            )

    def test_preserves_jpeg_format_when_adding_the_brand_watermark(self):
        original = BytesIO()
        Image.new("RGB", (320, 240), "white").save(original, format="JPEG")

        watermarked = bot_generar_imatges_ia.afegir_marca_aigua(
            original.getvalue(), ".jpg"
        )

        with Image.open(BytesIO(watermarked)) as image:
            self.assertEqual(image.format, "JPEG")
            self.assertEqual(image.size, (320, 240))
            self.assertNotEqual(
                image.getpixel((image.width - 15, image.height - 15)),
                (255, 255, 255),
            )

    @patch("bot_generar_imatges_ia.requests.post")
    def test_sends_the_key_in_a_header_and_uses_the_catalog_prompt(self, post):
        image_bytes = b"\x89PNG\r\n\x1a\n" + b"test"
        response = MagicMock()
        response.json.return_value = {
            "candidates": [{
                "content": {
                    "parts": [{
                        "inline_data": {
                            "mime_type": "image/png",
                            "data": base64.b64encode(image_bytes).decode("ascii"),
                        },
                    }],
                },
            }],
        }
        post.return_value = response

        result = bot_generar_imatges_ia.generar_imatge(
            {"nom_botanic": "Citrus limon", "descripcio": "Fulles perennes."},
            "test-api-key",
            "test-image-model",
        )

        self.assertEqual(result, (image_bytes, ".png"))
        args, kwargs = post.call_args
        self.assertNotIn("test-api-key", args[0])
        self.assertEqual(kwargs["headers"]["x-goog-api-key"], "test-api-key")
        self.assertIn("Citrus limon", kwargs["json"]["contents"][0]["parts"][0]["text"])


class ReconcileReviewsTests(unittest.TestCase):
    def test_moving_a_file_out_of_pending_updates_its_internal_review_status(self):
        with tempfile.TemporaryDirectory() as tmp:
            pending = os.path.join(tmp, "pending")
            validated = os.path.join(tmp, "validated")
            rejected = os.path.join(tmp, "rejected")
            os.makedirs(pending)
            os.makedirs(validated)
            os.makedirs(rejected)
            pending_path = os.path.join(pending, "123.png")
            with open(pending_path, "wb") as f:
                f.write(b"generated reference")
            plant = {"ean": "123", "nom_botanic": "Citrus limon", "imatge": ""}
            with patch.object(bot_generar_imatges_ia, "DIR_PENDENTS", pending), patch.object(
                bot_generar_imatges_ia, "DIR_VALIDES", validated
            ), patch.object(bot_generar_imatges_ia, "DIR_DESCARTADES", rejected):
                states = bot_generar_imatges_ia.reconciliar_estats({}, [plant])
                self.assertEqual(states["123"]["estat"], "pendent")

                os.makedirs(validated, exist_ok=True)
                shutil.move(pending_path, os.path.join(validated, "123.png"))
                states = bot_generar_imatges_ia.reconciliar_estats(states, [plant])

            self.assertEqual(states["123"]["estat"], "validada")
            self.assertTrue(states["123"]["fitxer"].endswith("validated/123.png"))
            self.assertEqual(plant["imatge"], "")

    @patch.dict(os.environ, {"GOOGLE_API_KEY": "test-api-key"})
    @patch("bot_generar_imatges_ia.generar_imatge")
    def test_does_not_generate_images_for_archived_products(self, generate):
        with tempfile.TemporaryDirectory() as tmp:
            catalog_path = os.path.join(tmp, "catalog.json")
            state_path = os.path.join(tmp, "states.json")
            pending_path = os.path.join(tmp, "pending")
            with open(catalog_path, "w", encoding="utf-8") as catalog_file:
                json.dump([{
                    "ean": "123",
                    "nom_botanic": "Citrus limon",
                    "disponible": False,
                    "imatge": "",
                }], catalog_file)

            with patch.object(bot_generar_imatges_ia, "RUTES_CATALEG", (catalog_path,)), patch.object(
                bot_generar_imatges_ia, "RUTA_ESTATS", state_path
            ), patch.object(bot_generar_imatges_ia, "DIR_PENDENTS", pending_path):
                bot_generar_imatges_ia.executar()

            generate.assert_not_called()
            self.assertEqual(os.listdir(pending_path), [])
            with open(state_path, encoding="utf-8") as state_file:
                self.assertEqual(json.load(state_file), {})


if __name__ == "__main__":
    unittest.main()
