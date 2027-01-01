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
            "PLANTA DE TEMPORADA",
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


class ActualitzarDisponibilitatTests(unittest.TestCase):
    def test_keeps_missing_products_as_unavailable_history_and_updates_returning_eans(self):
        current = [
            {"ean": "123", "nom_botanic": "New PDF name"},
            {"ean": "789", "nom_botanic": "New plant"},
        ]
        previous = [[
            {
                "ean": "123",
                "nom_botanic": "Old PDF name",
                "imatge": "img/plantes/123.jpg",
                "disponible": False,
                "darrera_disponibilitat": "2026-12-18",
            },
            {
                "ean": "456",
                "nom_botanic": "Archived plant",
                "descripcio": "Reviewed history",
                "disponible": True,
            },
        ]]

        merged = bot_corma.actualitzar_disponibilitat(
            current, previous, data_actual="2027-01-01"
        )
        by_ean = {plant["ean"]: plant for plant in merged}

        self.assertEqual(set(by_ean), {"123", "456", "789"})
        self.assertTrue(by_ean["123"]["disponible"])
        self.assertEqual(by_ean["123"]["darrera_disponibilitat"], "2027-01-01")
        self.assertEqual(by_ean["123"]["nom_botanic"], "New PDF name")
        self.assertFalse(by_ean["456"]["disponible"])
        self.assertEqual(by_ean["456"]["descripcio"], "Reviewed history")
        self.assertTrue(by_ean["789"]["disponible"])
        self.assertEqual(by_ean["789"]["darrera_disponibilitat"], "2027-01-01")

    def test_keeps_the_last_known_date_for_a_product_that_stays_archived(self):
        merged = bot_corma.actualitzar_disponibilitat(
            [],
            [[{
                "ean": "456",
                "disponible": False,
                "darrera_disponibilitat": "2026-12-18",
            }]],
            data_actual="2027-01-01",
        )

        self.assertEqual(merged[0]["disponible"], False)
        self.assertEqual(merged[0]["darrera_disponibilitat"], "2026-12-18")


if __name__ == "__main__":
    unittest.main()
