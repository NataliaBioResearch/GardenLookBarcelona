import unittest

import bot_corma


class ClassificarCategoriaTests(unittest.TestCase):
    def test_uses_viver_details_to_name_generic_citrus(self):
        self.assertEqual(
            bot_corma.obtenir_nom_catala("CITRUS", "LIMON LLIMO 25 Limonero Eureka E"),
            "Llimoner",
        )
        self.assertEqual(bot_corma.obtenir_nom_catala("CITRUS"), "Cítric")

    def test_reclassifies_legacy_categories_and_mix(self):
        self.assertEqual(
            bot_corma.classificar_categoria_reial("VIOLA CORNUTA", "PLANTAS MOTORAS"),
            "PLANTA TEMPORADA",
        )
        self.assertEqual(
            bot_corma.classificar_categoria_reial("COMPOSICIÓN MIX NAVIDAD", "SUGGERIMENTS"),
            "MIX",
        )
        self.assertEqual(
            bot_corma.classificar_categoria_reial("CITRUS", "SUGGERIMENTS"),
            "FRUITERS",
        )
        self.assertEqual(
            bot_corma.classificar_categoria_reial("ACALYPHA REPTANS", "SUGGERIMENTS"),
            "ALTRES PLANTES",
        )

    def test_corrects_clear_botanical_name_typos(self):
        self.assertEqual(
            bot_corma.corregir_nom_botanic("Athyriium niponicum 'Crested Surf'"),
            "Athyrium niponicum 'Crested Surf'",
        )
        self.assertEqual(bot_corma.corregir_nom_botanic("DIGITALIS PUPUREA"), "DIGITALIS purpurea")
        self.assertEqual(bot_corma.corregir_nom_botanic("HELYCHRISUM PETIOLARE"), "Helichrysum PETIOLARE")


class PreservarDadesRevisadesTests(unittest.TestCase):
    def test_preserves_reviewed_names_and_descriptions_but_keeps_fresh_details(self):
        new_products = [{
            "ean": "123",
            "nom_botanic": "NAME FROM PDF",
            "nom_comu": "New name",
            "categoria": "SUGGERIMENTS",
            "detall": "Fresh pot size",
        }]
        old_catalogs = [[{
            "ean": "123",
            "nom_botanic": "Reviewed botanical name",
            "nom_comu": "Reviewed common name",
            "categoria": "MIX",
            "descripcio": "Full reviewed plant description",
            "detall": "Old pot size",
            "revisada": True,
        }]]

        bot_corma.preservar_dades_revisades(new_products, old_catalogs)

        self.assertEqual(new_products[0]["nom_botanic"], "Reviewed botanical name")
        self.assertEqual(new_products[0]["nom_comu"], "Reviewed common name")
        self.assertEqual(new_products[0]["categoria"], "MIX")
        self.assertEqual(new_products[0]["descripcio"], "Full reviewed plant description")
        self.assertEqual(new_products[0]["detall"], "Fresh pot size")
        self.assertTrue(new_products[0]["revisada"])

    def test_does_not_preserve_unreviewed_values(self):
        product = {"ean": "123", "nom_botanic": "New PDF name"}
        bot_corma.preservar_dades_revisades(
            [product],
            [[{"ean": "123", "nom_botanic": "Old name", "revisada": False}]],
        )
        self.assertEqual(product["nom_botanic"], "New PDF name")


if __name__ == "__main__":
    unittest.main()
