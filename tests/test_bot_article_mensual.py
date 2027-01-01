import json
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import MagicMock, patch

import bot_article_mensual


PUBMED_XML = b"""<?xml version="1.0"?>
<PubmedArticleSet>
  <PubmedArticle>
    <MedlineCitation>
      <PMID>12345</PMID>
      <Article>
        <Journal><Title>Journal of Botany</Title><JournalIssue><PubDate><Year>2026</Year><Month>Dec</Month><Day>12</Day></PubDate></JournalIssue></Journal>
        <ArticleTitle>Plant <i>growth</i> study</ArticleTitle>
        <Abstract><AbstractText Label="BACKGROUND">A study about plants.</AbstractText><AbstractText Label="RESULTS">The results are reported.</AbstractText></Abstract>
      </Article>
    </MedlineCitation>
  </PubmedArticle>
</PubmedArticleSet>"""


class MonthlyPeriodTests(unittest.TestCase):
    def test_defaults_to_the_previous_calendar_month_across_year_boundary(self):
        self.assertEqual(
            bot_article_mensual.mes_anterior(date(2027, 1, 1)),
            "2026-12",
        )

    def test_calculates_month_boundaries_and_rejects_invalid_months(self):
        self.assertEqual(
            bot_article_mensual.rang_mes("2024-02"),
            (date(2024, 2, 1), date(2024, 2, 29)),
        )
        with self.assertRaises(ValueError):
            bot_article_mensual.rang_mes("2027-13")


class PubMedParsingTests(unittest.TestCase):
    def test_parses_only_papers_with_an_abstract_in_the_requested_month(self):
        studies = bot_article_mensual.extreure_estudis(PUBMED_XML, {"12345"}, "2026-12")

        self.assertEqual(len(studies), 1)
        self.assertEqual(studies[0]["title"], "Plant growth study")
        self.assertEqual(studies[0]["published"], "2026-12-12")
        self.assertEqual(studies[0]["journal"], "Journal of Botany")
        self.assertIn("A study about plants.", studies[0]["abstract"])

    @patch("bot_article_mensual.requests.get")
    def test_queries_pubmed_for_the_exact_month_and_fetches_matching_studies(self, get):
        search_response = MagicMock()
        search_response.json.return_value = {"esearchresult": {"idlist": ["12345"]}}
        fetch_response = MagicMock()
        fetch_response.content = PUBMED_XML
        get.side_effect = [search_response, fetch_response]

        studies = bot_article_mensual.cercar_estudis_pubmed("2026-12")

        self.assertEqual(len(studies), 1)
        self.assertEqual(get.call_count, 2)
        self.assertEqual(get.call_args_list[0].kwargs["params"]["mindate"], "2026/12/01")
        self.assertEqual(get.call_args_list[0].kwargs["params"]["maxdate"], "2026/12/31")


class ArticleValidationTests(unittest.TestCase):
    def article_response(self):
        return {
            "candidates": [{
                "content": {
                    "parts": [{
                        "text": json.dumps({
                            "title": "Les plantes i el seu entorn",
                            "intro": "Un resum breu basat en l'estudi [1].",
                            "sections": [
                                {"heading": "Què s'ha observat", "body": "L'estudi descriu resultats [1]."},
                                {"heading": "Com interpretar-ho", "body": "La conclusió és limitada [1]."},
                            ],
                            "key_points": [
                                "Primer resultat observat [1].",
                                "Segon resultat observat [1].",
                                "Cal interpretar amb prudència [1].",
                            ],
                        }, ensure_ascii=False),
                    }],
                },
            }],
        }

    def test_requires_valid_citations_in_every_paragraph_and_key_point(self):
        studies = [{"pmid": "12345"}]
        article = bot_article_mensual.normalitzar_article(self.article_response(), studies)
        self.assertEqual(len(article["sections"]), 2)
        self.assertEqual(len(article["key_points"]), 3)

        response = self.article_response()
        content = response["candidates"][0]["content"]["parts"][0]["text"]
        article_data = json.loads(content)
        article_data["sections"][0]["body"] = "A claim without a source."
        response["candidates"][0]["content"]["parts"][0]["text"] = json.dumps(article_data)
        with self.assertRaisesRegex(ValueError, "citar una font existent"):
            bot_article_mensual.normalitzar_article(response, studies)

    @patch("bot_article_mensual.requests.post")
    def test_sends_sources_to_gemini_using_a_header_key(self, post):
        response = MagicMock()
        response.json.return_value = self.article_response()
        post.return_value = response

        article = bot_article_mensual.generar_article(
            "2026-12",
            [{"pmid": "12345", "title": "Plant study", "journal": "Journal", "published": "2026-12-12", "abstract": "Plant results"}],
            "test-api-key",
            "gemini-test",
        )

        self.assertEqual(article["title"], "Les plantes i el seu entorn")
        args, kwargs = post.call_args
        self.assertNotIn("test-api-key", args[0])
        self.assertEqual(kwargs["headers"]["x-goog-api-key"], "test-api-key")
        self.assertIn("Plant study", kwargs["json"]["contents"][0]["parts"][0]["text"])

    def test_svg_graphic_escapes_model_text_and_includes_three_points(self):
        article = {
            "title": "Fulles <verdes>",
            "key_points": ["Idea 1 [1]", "Idea 2 [1]", "Idea 3 [1]"],
        }
        graphic = bot_article_mensual.generar_grafic_svg("2026-12", article)

        self.assertIn("Fulles &lt;verdes&gt;", graphic)
        self.assertEqual(graphic.count("<circle cx=\"100\""), 3)

    def test_saves_article_svg_and_index_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            article_dir = base / "data" / "articles"
            article_dir.mkdir(parents=True)
            index_path = article_dir / "index.json"
            index_path.write_text('{"articles": []}\n', encoding="utf-8")
            with patch.object(bot_article_mensual, "RUTA_INDEX", index_path), patch.object(
                bot_article_mensual, "DIR_ARTICLES", article_dir
            ), patch.object(bot_article_mensual, "DIR_GRAFICS", base / "img" / "articles"):
                bot_article_mensual.desar_article(
                    "2026-12",
                    {
                        "title": "Article de prova",
                        "intro": "Introducció [1].",
                        "sections": [{"heading": "Secció", "body": "Text [1]."}],
                        "key_points": ["A [1]", "B [1]", "C [1]"],
                    },
                    [{"pmid": "12345", "title": "Font", "journal": "Diari", "published": "2026-12-12"}],
                    avui=date(2027, 1, 1),
                )
                saved_article = json.loads((article_dir / "2026-12.json").read_text(encoding="utf-8"))
                saved_index = json.loads(index_path.read_text(encoding="utf-8"))
                graphic = (base / "img" / "articles" / "2026-12.svg").read_text(encoding="utf-8")

            self.assertEqual(saved_article["created_at"], "2027-01-01")
            self.assertEqual(saved_index["articles"][0]["month"], "2026-12")
            self.assertIn("12345", saved_article["sources"][0]["pmid"])
            self.assertIn("<svg", graphic)


if __name__ == "__main__":
    unittest.main()
