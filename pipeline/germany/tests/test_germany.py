#!/usr/bin/env python3
"""Offline tests: python pipeline/germany/tests/test_germany.py  (stdlib only)"""
from __future__ import annotations

import importlib.util
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from common.law_markdown import render_body  # noqa: E402
from germany import check  # noqa: E402
from germany.gii_parser import Parser, Unknown  # noqa: E402
from germany.kinds import kind_of  # noqa: E402
from germany.references import References, Target  # noqa: E402
from germany.validity import validity  # noqa: E402

HEAD = """<dokumente builddate="1"><norm><metadaten><jurabk>BspG</jurabk><ausfertigung-datum>2020-01-02</ausfertigung-datum>
<langue>Beispielgesetz</langue></metadaten><textdaten/></norm>"""


def provision(content: str, notes: str = "") -> bytes:
    return (HEAD + f"""<norm><metadaten><enbez>§ 1</enbez><titel>Zweck</titel></metadaten><textdaten><text><Content>{content}</Content>
    <Footnotes>{notes}</Footnotes></text></textdaten></norm></dokumente>""").encode()


def body(xml: bytes) -> str:
    return render_body(Parser("bspg", xml).parse().law, {"amended": ""}, lambda r: r.url or f"#{r.section}")


class Parsing(unittest.TestCase):
    def test_paragraphs_lists_and_the_end_of_the_sentence(self):
        xml = provision("<P>(1) Wenn<DL><DT>1.</DT><DD><LA>rot oder</LA></DD><DT>2.</DT><DD><LA>blau</LA></DD></DL>ist, gilt es.</P>")
        text = body(xml)
        self.assertIn("- **(1)** Wenn\n  - **1.** rot oder\n  - **2.** blau\n  - ist, gilt es.", text)
        self.assertEqual(check.compare(xml, text), [])

    def test_the_part_that_a_provision_belongs_to_is_not_a_heading(self):
        unit = lambda title: f"<gliederungseinheit><gliederungskennzahl>010</gliederungskennzahl><gliederungsbez>Art 1</gliederungsbez>{title}</gliederungseinheit>"  # noqa: E731
        part = f"<norm><metadaten>{unit('<gliederungstitel>Anfang</gliederungstitel>')}</metadaten><textdaten/></norm>"
        for empty in ("", "<gliederungstitel/>"):
            xml = provision("<P>Text</P>").replace(b"<norm><metadaten><enbez>", (part + "<norm><metadaten>" + unit(empty) + "<enbez>").encode())
            self.assertEqual(body(xml).count("Art 1"), 1)
            self.assertEqual(check.compare(xml, body(xml)), [])

    def test_unknown_markup_is_refused(self):
        with self.assertRaises(Unknown):
            body(provision("<P>Text <neu>mehr</neu></P>"))

    def test_merged_cells_and_places_without_a_cell(self):
        xml = provision("""<table><tgroup cols="3"><colspec colname="a"/><colspec colname="b"/><colspec colname="c"/><tbody>
            <row><entry colname="a" morerows="1">x</entry><entry namest="b" nameend="c">y</entry></row>
            <row><entry colname="c">z</entry></row></tbody></tgroup></table>""")
        self.assertIn('<tr><td rowSpan="2">x</td><td colSpan="2">y</td></tr><tr><td></td><td>z</td></tr>', body(xml))

    def test_empty_rows_only_make_room(self):
        rows = "<row><entry>a</entry></row><row><entry> </entry></row><row><entry>b</entry></row>"
        self.assertIn("<table><tbody><tr><td>a</td></tr><tr><td>b</td></tr></tbody></table>",
                      body(provision(f'<table><tgroup cols="1"><tbody>{rows}</tbody></tgroup></table>')))

    def test_a_picture_as_a_label_is_kept(self):
        self.assertIn("/img/germany/bspg/a.jpg", body(provision('<P><DL><DT><IMG SRC="a.jpg"/></DT><DD><LA>Kraft</LA></DD></DL></P>')))

    def test_footnotes_have_a_target(self):
        text = body(provision('<P>Wert<FnR ID="F1"/></P>', '<Footnote ID="F1" FnZ="1" Postfix=")">Nur netto.</Footnote>'))
        self.assertIn("<sup>[1)](#fn-f1)</sup>", text)
        self.assertEqual(check.broken_links(text), [])


class Checking(unittest.TestCase):
    def test_a_lost_or_changed_word_is_found(self):
        xml = provision("<P>Der Käufer zahlt den Preis.</P>")
        text = body(xml)
        self.assertEqual(check.compare(xml, text), [])
        self.assertTrue(check.compare(xml, text.replace("den ", "")))
        self.assertTrue(check.compare(xml, text.replace("zahlt", "schuldet")))

    def test_jumps(self):
        self.assertEqual(len(check.gaps("## § 1\n- **(1)** a\n- **(2)** b\n- **(4)** d")), 1)


class Links(unittest.TestCase):
    refs = References({"Bürgerlichen Gesetzbuchs": "bgb"}, {"bgb": Target("laws", "1896-08-18", {"paragraf-433"})}, {"laws"})
    own = Target("laws", None, {"paragraf-2", "paragraf-433"})

    def linked(self, text):
        return [(r.law, r.text) for r in self.refs.split(text, self.own) if r.kind == "link"]

    def test_certain(self):
        self.assertEqual(self.linked("nach § 433 Absatz 1 des Bürgerlichen Gesetzbuchs gilt"), [("bgb", "§ 433 Absatz 1")])
        self.assertEqual(self.linked("§ 2 Abs. 3 gilt entsprechend."), [(None, "§ 2 Abs. 3")])

    def test_a_reference_that_goes_on(self):
        for text, whole in {"§ 2 Absatz 1 Satz 3 oder Satz 4 gilt.": "§ 2 Absatz 1 Satz 3 oder Satz 4",
                            "§ 2 Absatz 1 Satz 2 und Absatz 3 Satz 1 und 4 gilt.": "§ 2 Absatz 1 Satz 2 und Absatz 3 Satz 1 und 4",
                            "§ 2 Abs. 1 bis 3. Die": "§ 2 Abs. 1 bis 3", "§ 2 Absatz 7 oder Nummer 3 gilt.": "§ 2 Absatz 7",
                            "nach § 2 Absatz 1 bis 31. Dezember 2025 und": "§ 2 Absatz 1", "§ 2 Absatz 1, 3 Monate nach": "§ 2 Absatz 1",
                            "§ 2 Nummer 1 Buchstabe a und b gilt.": "§ 2 Nummer 1 Buchstabe a und b", "§ 2 und Satz 2 gilt.": "§ 2"}.items():
            self.assertEqual(self.linked(text), [(None, whole)], text)
        self.assertEqual(self.linked("§ 433 Absatz 1 und 2 des Bürgerlichen Gesetzbuchs"), [("bgb", "§ 433 Absatz 1 und 2")])

    def test_not_certain(self):
        for text in ("nach § 999 des Bürgerlichen Gesetzbuchs", "§ 2 des Handelsgesetzbuchs gilt.", "die §§ 2, 433 gelten.",
                     "§ 2 in der am 1. Januar 2016 geltenden Fassung gilt.", "§ 433 des Bürgerlichen Gesetzbuchs in der Fassung von 1990",
                     "§ 2 und § 433 des Zehnten Buches gelten."):
            self.assertEqual(self.linked(text), [], text)


class Statements(unittest.TestCase):
    def test_last_day(self):
        self.assertEqual(validity(["G aufgeh. durch Art. 11 G v. 21.12.2026 I Nr. 412 mWv 1.1.2027"])["last_day"], "2026-12-31")
        self.assertEqual(validity(["Die V tritt gem. § 3 mit Ablauf des 31.12.2026 außer Kraft"])["last_day"], "2026-12-31")

    def test_no_day_when_only_a_part_ends(self):
        for text in ("Die V tritt mit Ausnahme von § 3 Abs. 2 am 31.7.2007 außer Kraft",
                     "§§ 1 bis 47 aufgeh. durch Art. 3 G v. 19.10.1994 I 2978 mWv 1.11.1994"):
            self.assertNotIn("last_day", validity([text]))

    def test_kinds(self):
        self.assertEqual(kind_of("x", "Bekanntmachung zu § 8 des Markengesetzes"), ("notices", "Bekanntmachung"))
        self.assertEqual(kind_of("x", "Verordnung zur Durchführung des Gesetzes über Zölle"), ("regulations", "Verordnung"))
        self.assertEqual(kind_of("zpo", "Zivilprozessordnung"), ("laws", "Gesetz"))


@unittest.skipUnless(importlib.util.find_spec("pdfplumber"), "needs pdfplumber")
class Gazette(unittest.TestCase):
    def test_which_entries_hold_a_treaty(self):
        from germany.treaties import kind_of as holds
        self.assertEqual(holds("Gesetz zu dem Abkommen vom 3. Mai 1999 mit Benin"), "Vertragsgesetz")
        self.assertEqual(holds("Bekanntmachung des deutsch-beninischen Abkommens über Finanzielle Zusammenarbeit"), "Bekanntmachung eines Vertrags")
        self.assertIsNone(holds("Bekanntmachung über den Geltungsbereich des Übereinkommens über das Recht der Verträge"))
        self.assertIsNone(holds("Bekanntmachung über das Inkrafttreten des deutsch-laotischen Abkommens"))

    def test_language_of_a_column(self):
        from germany.gazette_pdf import language
        self.assertEqual(language("Die Regierung der Bundesrepublik Deutschland und die Regierung der Republik Benin sind wie folgt übereingekommen")[0], "Deutsch")
        self.assertEqual(language("The Government of the Republic and the Government of Benin have agreed that this Agreement shall enter into force")[0], "Englisch")
        self.assertIsNone(language("Artikel 1")[0])  # too short to say

    def test_a_german_line_with_words_in_another_script_is_not_foreign(self):
        from germany.gazette_pdf import language
        self.assertNotEqual(language("STRENG GEHEIM TOP SECRET / अत्यिधक गुप्त")[0], "andere Schrift")
        self.assertEqual(language("Правительство Российской Федерации и")[0], "andere Schrift")

    def test_a_stretched_space_does_not_join_two_columns(self):
        from germany.gazette_pdf import _columns, _lines
        def line(words, top):
            return [{"text": t, "x0": x, "x1": x1, "top": top, "bottom": top + 8, "size": 8, "fontname": "Arial"} for t, x, x1 in words]
        chars = line([("A", 60, 66), (" ", 66, 290), ("B", 290, 296)], 100) + line([("C", 60, 66), (" ", 66, 290), ("D", 290, 296)], 114)
        table = _columns(_lines(chars, 1))
        self.assertEqual([["".join(r.text for r in c).strip() for c in row] for row in table.rows], [["A", "B"], ["C", "D"]])

    def test_a_double_line_is_one_cell(self):
        from types import SimpleNamespace
        from germany.gazette_pdf import _cells
        self.assertEqual(_cells(SimpleNamespace(cells=[(0, 0, 50, 20), (0, 5, 45, 20), (50, 0, 90, 20)])), [(0, 0, 50, 20), (50, 0, 90, 20)])

    def test_paragraphs_stay_in_the_order_of_the_page(self):
        """"(3)" after "b)" belongs there, although "(1)" and "(2)" stand under "a)"."""
        from germany.gazette_pdf import Line, Reader
        from common.law_model import Run, flatten
        reader = Reader.__new__(Reader)
        reader.columns, reader.items = True, []
        for k, (x, text) in enumerate([(50, "a) Folgende Fassung:"), (70, "(1) Eins."), (70, "(2) Zwei."), (50, "b) Folgender Absatz 3 wird eingefügt:"), (70, "(3) Drei.")]):
            chars = [{"text": c, "x0": x + 4 * i, "x1": x + 4 * i + 4, "size": 9} for i, c in enumerate(text)]
            reader.items.append(Line(chars, x, x + 4 * len(text), 100 + 20 * k, 9, False, 1, runs=[Run(text)]))
        seen = []
        def walk(node):
            for c in node.children:
                seen.append(c.number)
                walk(c)
        for node in reader.nodes():
            walk(node)
        self.assertEqual(seen, ["a)", "(1)", "(2)", "b)", "(3)"])

    @unittest.skipUnless(importlib.util.find_spec("numpy") and importlib.util.find_spec("PIL"), "needs numpy and Pillow")
    def test_signs_of_a_scan(self):
        from germany.scan_pdf import clean
        self.assertEqual([clean(x) for x in ("$", "groẞe", "Il", "11", "BGBI", ",,", "Straße", "ll")], ["§", "große", "II", "11", "BGBl", "„", "Straße", "ll"])

    @unittest.skipUnless(importlib.util.find_spec("numpy") and importlib.util.find_spec("PIL"), "needs numpy and Pillow")
    def test_numbers_decide_where_an_item_of_a_scan_stands(self):
        from common.law_model import Node
        from germany.scan_pdf import in_series
        N = lambda number, *children: Node("paragraph", number=number, children=list(children))
        show = lambda node: [(c.number, show(c)) if c.children else c.number for c in node.children]
        read = lambda *children: show(in_series([Node("heading", children=list(children))])[0])
        self.assertEqual(read(N("a)"), N("b)", N("c)"), N("d)")), N("e)")), ["a)", "b)", "c)", "d)", "e)"])
        self.assertEqual(read(N("(1)", N("a)"), N("b)", N("(2)")))), [("(1)", ["a)", "b)"]), "(2)"])
        self.assertEqual(read(N("1.", N("1."), N("2.")), N("2.")), [("1.", ["1.", "2."]), "2."])
        self.assertEqual(read(N("h)"), N("i)", N("i)"), N("ii)"))), ["h)", ("i)", ["i)", "ii)"])])

    @unittest.skipUnless(importlib.util.find_spec("numpy") and importlib.util.find_spec("PIL"), "needs numpy and Pillow")
    def test_a_missing_number_is_found(self):
        from common.law_model import Node
        from germany.scan_texts import gaps
        node = Node("heading", children=[Node("paragraph", number=n) for n in ("a)", "b)", "d)", None, "1.", "2.")])
        self.assertEqual(gaps([node]), [("b)", "d)")])

    def test_gutter_beside_a_heading(self):
        """One heading across the page does not hide the white strip between two columns that lie off the middle."""
        from types import SimpleNamespace
        from germany.scan_pdf import ScanReader
        row = lambda *spans: SimpleNamespace(chars=[{"text": "x", "x0": a, "x1": b} for a, b in spans])
        body = [row((288, 293), (293, 297), (300, 305))] + [row((280, 285), (285, 290), (301, 306), (306, 311))] * 60
        gutter = ScanReader._gutter(None, body, 303.6)
        self.assertTrue(290 < gutter < 301, gutter)
        body = [row((280, 290), (301, 305))] + [row((280, 290), (312, 320))] * 60  # one number stands out
        self.assertTrue(290 < ScanReader._gutter(None, body, 303.6) < 301)

    def test_words_one_above_the_other(self):
        """The head of a narrow table: words at half a line's distance do not mix their letters."""
        from germany.gazette_pdf import _lines
        chars = []
        for n, (text, x, y) in enumerate([("Bauherrn", 100, 100), ("mit", 108, 105), ("Seite", 160, 102)], 1):
            chars += [{"text": c, "x0": x + 5 * k, "x1": x + 5 * k + 5, "top": y - 10, "bottom": y, "size": 10, "fontname": "Scan", "matrix": (1, 0, 0, 1, 0, 0), "word": n, "reach": 5 * len(text)} for k, c in enumerate(text)]
        texts = [x.text for x in _lines(chars, 1)]
        self.assertIn("mit", texts)
        self.assertTrue(any("Bauherrn" in t for t in texts), texts)


class Missing(unittest.TestCase):
    def test_what_a_reader_can_do(self):
        from germany.missing import body, notes_of
        page = "# T\n\n## Hinweise der Quelle <span id=\"hinweise-der-quelle\" />\n\n- <small>Nur mit Überschrift aufgenommen<br/>IdF d. Art. 1</small>\n"
        self.assertEqual(notes_of(page), ["Nur mit Überschrift aufgenommen", "IdF d. Art. 1"])
        text = body("luftvodv_1", {"published_in": ["BAnz 1994, 1"], "source_url": "https://example.org/"}, notes_of(page))
        self.assertIn("Sie schreibt dazu: „Nur mit Überschrift aufgenommen“", text)
        for who in ("service@bundesanzeiger.de", "poststelle@baf.bund.de", "poststelle@bfj.bund.de", "contact@justsocial.io"):
            self.assertIn(who, text)
        self.assertIn("Einen Grund nennt sie nicht", body("x", {"published_in": ["GVBl HE 1946, 1"], "source_url": "https://example.org/"}, []))

    def test_every_missing_text_is_explained(self):
        root = Path(__file__).resolve().parents[3]
        pages = [p.read_text(encoding="utf-8") for c in ("laws", "regulations", "notices") for p in (root / c / "germany").glob("*.md")]
        missing = [t for t in pages if "\nmissing_text: true" in t.split("\n---\n")[0]]
        self.assertTrue(missing)
        for text in missing:
            for heading in ("Was fehlt", "Warum er fehlt", "Was Sie tun können", "Amtliche Quellen"):
                self.assertEqual(text.count(f"\n## {heading} <"), 1)

    def test_a_treaty_without_a_text_links_to_the_gazette(self):
        folder = Path(__file__).resolve().parents[3] / "treaties/germany"
        pages = [t for p in folder.glob("bgbl2-*.md") if "\nmissing_text: true" in (t := p.read_text(encoding="utf-8")).split("\n---\n")[0]]
        for text in pages:
            self.assertRegex(text, r"\*\*Das Original lesen\.\*\* \[BGBl\. \d{4} II Nr\. \d+[^]]*\]\(https://(media\.offenegesetze\.de|www\.bgbl\.de|www\.recht\.bund\.de)/")
            self.assertIn("+49 30 1817-2179", text)


class Index(unittest.TestCase):
    def test_an_issue_counted_from_its_second_entry_on(self):
        from unittest import mock
        from germany import treaties
        issue = lambda: [{"page": 2478, "pdf_page": -52}, {"page": 2532, "pdf_page": 2}, {"page": 0, "pdf_page": -2530}]
        with mock.patch.object(treaties, "pages", return_value=60):
            treaties.moved(found := issue(), Path(__file__))
            self.assertEqual([x["pdf_page"] for x in found], [2, 56, -2530])
        with mock.patch.object(treaties, "pages", return_value=30):  # the PDF lacks pages: nothing is certain
            treaties.moved(found := issue(), Path(__file__))
            self.assertEqual([x["pdf_page"] for x in found], [-52, 2, -2530])

    def test_the_imprint_ends_with_its_last_sentence(self):
        from germany.gazette_pdf import Line, Run
        from germany.scan_pdf import ScanReader

        def line(text):
            x = Line([], 0, 0, 100, 10, False, 1, runs=[Run(text)])
            x.leaf = 8
            return x
        reader = ScanReader.__new__(ScanReader)
        reader.notes, reader.dropped = [], []
        reader.items = [x for x in map(line, ["Postvertriebsstück Z 1998 A Gebühr bezahlt", "Schluß des Absatzes.", "Herausgeber: Der Bundesminister der Justiz", "b) Zolltarifvorschriften.",
                                              "Im Bezugspreis ist die Mehrwertsteuer enthalten; der angewandte Steuersatz", "Ministerrat", "Bundesanzeiger Verlagsges.m.b.H. Postfach 13 20 5300 Bonn 1", "Sehr geehrter Herr"])]
        reader._without_imprint()
        self.assertEqual([x.text for x in reader.items], ["Schluß des Absatzes.", "Ministerrat", "Sehr geehrter Herr"])
        self.assertEqual(reader.notes, [])
        reader.items = list(map(line, ["Herausgeber: Der Bundesminister der Justiz", "Die Verwendung des erwähnten Darlehens bestimmt", "der zwischen dem Darlehensnehmer geschlossene Vertrag"]))
        reader._without_imprint()
        self.assertEqual(len(reader.notes), 1)

    def test_the_head_of_a_page(self):
        from germany.scan_pdf import HEAD as head, RUNNING
        for text in ("698 Bundesgesetzblatt, Jahrgang 1952, Teil 11", "Bundesgesetzblatt Jahrgang 2017 Teil ii Nr. 9, ausgegeben zu Bonn am 19. april 2017",
                     "Nr. 72 1 Tag der Ausgabe: Bonn, den 10. Dezember 1975 2195", "1024 Bundesgesetzblatt, Jahrgang 1993, Teil!!"):
            self.assertTrue(head.match(text), text)
        for text in ("Bundesgesetzblatt, Jahrgang 1951, Teil II, Seite 12, veröffentlicht", "Bundesgesetzblatt Teil II S. 1106"):
            self.assertFalse(head.match(text) or RUNNING.match(text), text)

    def test_letters_that_both_readings_have_wrong(self):
        from germany.treaties import WRONG_LETTERS, scrambled
        for name in ("Hodo‰", "Sredi‰ãe", "âakovec", "dzia∏alnoÊci"):
            self.assertTrue(WRONG_LETTERS.search(name) or name == "âakovec", name)
        for name in ("0,5 ‰ Alkohol", "Guimarães", "São Tomé", "à l’âge", "îles"):
            self.assertIsNone(WRONG_LETTERS.search(name), name)
        self.assertTrue(scrambled("zwischeznwdisecrhReengdieerruBngunddeers"))
        self.assertTrue(scrambled("BBuunnddeessggeesseettzzbbllaatttt"))
        self.assertEqual(scrambled("Donaudampfschifffahrt LuftVGebV Schifffahrtsstraße Außenfinanzierungsschwierigkeiten"), [])

    def test_letters_printed_twice(self):
        from germany.gazette_pdf import printed_twice
        word = [{"text": t, "x0": 60 + 5 * i, "top": 50, "fontname": "A", "size": 9} for i, t in enumerate("Schlleen")]
        self.assertEqual(printed_twice(word), set())
        self.assertEqual(len(printed_twice(word + [{**c, "x0": c["x0"] + 0.9, "top": 51.6} for c in word])), 8)

    def test_a_text_that_is_here_already(self):
        from germany.missing import same
        issue = [{"id": "a", "page": 885, "title": "Gesetz A"}, {"id": "b", "page": 1246, "title": "Gesetz B"}, {"id": "c", "page": 1246, "title": "Gesetz C"}]
        texts = [(885, "A", "/a"), (889, "Vertrag A", "/v"), (1246, "?", "/x")]
        self.assertEqual(same(issue[0], issue, texts), [("A", "/a"), ("Vertrag A", "/v")])
        self.assertEqual(same(issue[1], issue, texts), [])  # two begin on that page


class Names(unittest.TestCase):
    def reader(self, *parts, leaves=()):
        from types import SimpleNamespace
        from germany.gazette_pdf import Line, Reader
        from common.law_model import Run
        reader = Reader.__new__(Reader)
        reader.items, reader.zones, reader.dropped, reader.lists, reader.alone = [], {}, [], [], 0
        reader.foreign = __import__("collections").Counter()
        for n, (lang, text) in enumerate(parts, 1):
            line = Line([SimpleNamespace()], 0, 0, 0, 9, False, n, runs=[Run(text)])
            line.leaf = leaves[n - 1] if leaves else n
            reader.items.append(line)
            reader.zones[n] = (lang, len(text.split()))
        reader.only_german()
        return reader

    def test_a_list_of_names_belongs_to_the_wording_before_it(self):
        names = "Acebutolol Bisoprolol Carvedilol Metoprolol " * 20
        words = "word " * 80
        found = self.reader(("Englisch", words), ("andere Sprache", names), ("Deutsch", words), ("andere Sprache", names))
        self.assertEqual([x.leaf for x in found.items], [3, 4])
        self.assertEqual(found.lists, [])
        found = self.reader(("Englisch", words), ("Deutsch", words), ("andere Sprache", names), ("Englisch", "for the of"), ("andere Sprache", names), leaves=(1, 2, 3, 3, 3))
        self.assertEqual([x.page for x in found.items], [2, 3, 4, 5])
        lost = self.reader(("Deutsch", words), ("Englisch", words), ("andere Sprache", names))
        self.assertEqual(lost.lists, [3])


class States(unittest.TestCase):
    def test_every_state_has_a_portal_a_contact_and_a_reason(self):
        from germany import states
        self.assertEqual(len(states.STATES), 16)
        for ident, (name, portal, gazette, office, _, phone, mail, contact_page, note) in states.STATES.items():
            self.assertTrue(phone or mail, ident)
            self.assertTrue(all(x.startswith("https://") for x in (portal[1], contact_page, *(gazette[1:2] if gazette else ()))), ident)
            self.assertIn(note, states.page(ident))
            self.assertEqual((states.OUT / f"{ident}.md").read_text(encoding="utf-8"), states.page(ident))


class StateLaw(unittest.TestCase):
    def saxon(self, article: str) -> str:
        import tempfile
        from germany import saxony
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "1.html"
            path.write_text(f'<html><body><h1 id="page-title">Probe</h1><article id="lesetext">{article}</article></body></html>', encoding="utf-8")
            _, _, body, errors, _ = saxony.convert(path)
        self.assertEqual(errors, [])
        return body

    def test_columns_of_a_list_are_levels(self):
        body = self.saxon('<section><dl><dt class="td_1">1.</dt><dd class="last">eins</dd><dt class="td_1"> </dt><dd class="td_2">a)</dd>'
                          '<dd class="td_last_2">klein</dd></dl><dl><dt class="td_1">2.</dt><dd class="last">zwei</dd></dl></section>')
        self.assertIn("- **1.** eins\n  - **a)** klein\n", body)
        self.assertIn("\n- **2.** zwei", body)

    def test_spaces_beside_a_link_and_words_that_look_like_tags(self):
        body = self.saxon('<p><span>nach dem </span><a href="/vorschrift/5">Gesetz</a> an <abgebendes Land></p>')
        self.assertIn("nach dem [Gesetz](https://www.revosax.sachsen.de/vorschrift/5) an \\<abgebendes Land\\>", body)

    def test_words_that_run_together_are_found(self):
        from germany import check
        self.assertTrue(check.joined("dem Gesetz", "dem[Gesetz](x)"[:3] + "Gesetz"))
        self.assertFalse(check.joined("dem Gesetz", "dem Gesetz"))

    def test_an_annex_after_the_body_is_kept(self):
        import tempfile
        from germany import bavaria
        xml = ("<byrecht-norm><kopf><angaben.versunabh><dokumentation dokid='X'/></angaben.versunabh><angaben.versabh><inkraft>2020-01-01</inkraft>"
               "<titelangaben>Probe<br/>Vom 1. Januar 2020</titelangaben></angaben.versabh></kopf><rumpf><einzelnorm einzelnormid='P_1'><para.nr>Art. 1</para.nr>"
               "<jurAbsatz><absatz.nr>(1)</absatz.nr><absatz.text><p>Text</p></absatz.text></jurAbsatz></einzelnorm></rumpf>"
               "<annex><annex.koerper><annex.nummer>Anlage</annex.nummer><annex.text><p>Tabelle</p></annex.text></annex.koerper></annex></byrecht-norm>")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "X.xml"
            path.write_text(xml, encoding="utf-8")
            _, _, body, errors, _ = bavaria.convert(path)
        self.assertEqual(errors, [])
        self.assertIn("## Anlage", body)
        self.assertIn("Tabelle", body)

    def test_saxon_acts_that_only_change_others(self):
        from germany.states_convert import only_changes
        area = "### § 1 Festsetzung als Schutzgebiet\n\n- Die in § 2 näher bezeichneten Flächen im Landkreis werden als Naturschutzgebiet festgesetzt.\n"
        change = "### Artikel 1\n\n- § 3 wird wie folgt gefasst: „§ 3 Neues Wort“\n\n### Artikel 2\n\n- Dieses Gesetz tritt am Tage nach der Verkündung in Kraft.\n"
        self.assertFalse(only_changes("Verordnung zur Festsetzung des Naturschutzgebiets", area + "\n### § 9 Schluss\n\n- Die alte Verordnung wird aufgehoben.\n"))
        self.assertFalse(only_changes("Verordnung zur Änderung der Abgrenzung des Landschaftsschutzgebietes", area))
        self.assertTrue(only_changes("Wiederaufbaubegleitgesetz", change))
        self.assertTrue(only_changes("Gesetz zur Änderung des Schulgesetzes", change))
        self.assertFalse(only_changes("Bekanntmachung über das Inkrafttreten von Staatsverträgen", "- Der Vertrag ist am 1. Mai in Kraft getreten.\n"))

    def test_a_picture_alone_does_not_swallow_the_list_after_it(self):
        from germany.states_convert import pictures_apart
        picture = '- <img src="/a.jpg" alt="x" />'
        self.assertEqual(pictures_apart(f"{picture}\n  - **3.** y\n"), f"{picture}\n\n  - **3.** y\n")
        self.assertEqual(pictures_apart(f"{picture} z\n- y\n"), f"{picture} z\n- y\n")

    def test_a_quoted_provision_is_no_target(self):
        import tempfile
        from germany import bavaria
        xml = ("<byrecht-norm><kopf><angaben.versunabh><dokumentation dokid='X'/></angaben.versunabh><angaben.versabh><inkraft>2020-01-01</inkraft><titelangaben>Probe</titelangaben></angaben.versabh></kopf><rumpf>"
               "<einzelnorm einzelnormid='P_1'><para.nr>§ 1</para.nr></einzelnorm><einzelnorm einzelnormid='P_2'><para.nr>§ 2</para.nr>"
               "<Aenderungsinhalt><einzelnorm einzelnormid='P_3'><para.nr>§ 1</para.nr></einzelnorm></Aenderungsinhalt></einzelnorm>"
               "<einzelnorm einzelnormid='P_4'><para.nr>§ 5</para.nr></einzelnorm><einzelnorm einzelnormid='P_5'><para.nr>§ 5</para.nr></einzelnorm></rumpf></byrecht-norm>")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "X.xml"
            path.write_text(xml, encoding="utf-8")
            self.assertEqual(bavaria.Page(path).anchors, {"§ 1": "P_1", "§ 2": "P_2"})

    def test_both_layouts_of_brandenburg(self):
        import tempfile
        from germany import brandenburg
        text = "<p>Dieser Erlass gilt.</p><ul><li>a</li><ul><li>b</li></ul></ul><p>bis 50 m<sup>2<br></sup>bis 200 m</p>"
        old = f'<div class="beitrag"><p><h1 class="center">Erlass X</h1><div class="center"><br>vom 3. Mai 2014<br>(ABl./14)</div></p><p>{text}</p></div>'
        new = f'<h2 id="norm_title">Erlass X</h2><div class="reiterbox_innen_kopf">vom 3. Mai 2014 (ABl./14)</div><div class="reiterbox_innen_text">{text}</div>'
        out = []
        for page in (old, new):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "verwaltungsvorschriften__x.html"
                path.write_text(f"<html><body>{page}</body></html>", encoding="utf-8")
                out.append(brandenburg.convert(path))
        self.assertEqual(out[0][1:4], out[1][1:4])
        self.assertEqual((out[0][1]["title"], out[0][1]["publication_date"], out[0][3]), ("Erlass X", "2014-05-03", []))
        self.assertIn("<sup>2</sup><br/>bis 200", out[0][2])

    def test_signs_of_a_list_as_a_browser_prints_them(self):
        from lxml import html
        from germany import brandenburg
        lists = html.fromstring('<div><ol type="a" start="26"><li>x</li><li>y</li></ol><ol style="list-style-type: upper-roman"><li>x</li><li value="4">y</li></ol></div>')
        self.assertEqual([list(brandenburg.numbered(x).values()) for x in lists], [["z.", "aa."], ["I.", "IV."]])
        odd = html.fromstring('<ol type="aa" start="2"><li>x</li></ol>')  # no such type: a browser shows a number
        self.assertEqual(list(brandenburg.numbered(odd).values()), ["2."])

    def test_brandenburg_says_what_has_ended(self):
        from germany import states_convert
        page = {"state": "bb", "kind": "guideline", "errors": [], "body": "# X\n\n- Wortlaut\n"}
        ended = {"title": "X", "status": "vom 4. Juli 2025 (ABl./25) Außer Kraft getreten am 31. Dezember 2026 (ABl./25)"}
        self.assertEqual(states_convert.reason(page | {"fields": ended}), "außer Kraft seit: 31. Dezember 2026")
        self.assertIsNone(states_convert.reason(page | {"fields": {"title": "X", "status": "vom 4. Juli 2025"}}))

    def test_the_menu_puts_the_states_first_whose_law_is_here(self):
        import json
        regions = json.loads((Path(__file__).resolve().parents[3] / "site/src/countries/germany.json").read_text(encoding="utf-8"))["regions"]
        here = set()
        for part in regions["parts"]:
            for path in (Path(__file__).resolve().parents[3] / part / "germany").glob("*-*.md"):
                with path.open(encoding="utf-8") as file:
                    here.add(next(line for line in file if line.startswith("state:"))[8:-2])
        self.assertEqual(sorted(regions["full"]), sorted(here))

    def test_a_municipality_gets_only_links_that_are_certain(self):
        from germany import municipalities as m
        row = ("09", "Bayern", 60, "64", "Kreisangehörige Gemeinde", "091755137137", "09175137", "Egmating", "Gemeinde Egmating", "Schloßstraße 22",
               "85658", "Egmating", "gemeinde@egmating.de", 1, 2)
        def site(text, *links):
            return m.reduce({"error": None, "read": "2027-01-01", "pages": [
                {"asked": "https://www.egmating.de/", "url": "https://www.egmating.de/", "status": 200, "title": "Start", "text": text, "links": [list(x) for x in links]}]})
        found = site("Schloßstraße 22\n85658 Egmating\nTel. 08095 355-0\nFax 08095 2045", ("Satzungen", "https://www.egmating.de/#"),
                     ("Satzungen", "https://www.egmating.de/"), ("Friedhofssatzung 2024", "https://www.egmating.de/friedhof.pdf"), ("Ortsrecht", "https://www.egmating.de/ortsrecht?utm_source=x"),
                     ("Amtsblatt", "https://www.egmating.de/amtsblatt_17.pdf"))
        self.assertEqual(found["law"], ("Ortsrecht", "https://www.egmating.de/ortsrecht"))
        self.assertNotIn("gazette", found)
        self.assertEqual(m.site_of(row, {"egmating.de": found})["phone"], "08095 355-0")
        self.assertIsNone(m.site_of(row, {"egmating.de": site("12345 Anderswo")}))  # another place's postcode
        notice = {"asked": "https://a.de/", "url": "https://a.de/", "status": 200, "links": []}, {
            "asked": "https://a.de/impressum", "url": "https://a.de/impressum", "status": 200, "links": [["Satzungen", "https://a.de/impressum#menu"]]}
        self.assertIsNone(m.pick(notice, m.LAW, True))  # opens a menu, no page of its own
        self.assertEqual(m.link("a", "https://a.de/@@x"), "[a](https://a.de/%40%40x)")
        self.assertIsNone(m.number("0171 1234567"))


if __name__ == "__main__":
    unittest.main()
