import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import staff  # noqa: E402

HEADER = "ANNO;COD_ATENEO;NOME_ATENEO;Reg_ATENEO;AREA_GEO;GENERE;COD_QUALIFICA;DESC_QUALIFICA;AREA_SD;N_PERS_DR"


def make_csv(rows):
    return ("\ufeff" + HEADER + "\n" + "\n".join(";".join(str(x) for x in r) for r in rows) + "\n").encode("utf-8")


def row(year, code, name, qual, n, gender="F", area="01"):
    return [year, code, name, "Sardegna", "Isole", gender, qual[0], qual[1], area, n]


PO = ("PO", "Professore Ordinario")
PA = ("PA", "Professore Associato")
RU = ("RU", "Ricercatore a tempo indeterminato")
RTD = ("RTD", "Ricercatore a tempo determinato lett. b)")
ASS = ("AR", "Assegnista di ricerca")
CON = ("DC", "Docente a contratto")


class StaffTest(unittest.TestCase):
    def test_classify(self):
        self.assertEqual(staff.classify("Professore Ordinario"), "ord")
        self.assertEqual(staff.classify("Professori di I fascia"), "ord")
        self.assertEqual(staff.classify("Professore Associato"), "assoc")
        self.assertEqual(staff.classify("Professori di II fascia"), "assoc")
        self.assertEqual(staff.classify("Ricercatore a tempo determinato lett. a)"), "ric")
        self.assertEqual(staff.classify("Ricercatore"), "ric")
        for label in ("Assegnista di ricerca", "Titolare di assegno di ricerca", "Docente a contratto",
                      "Personale tecnico-amministrativo", "Professore straordinario a tempo determinato"):
            self.assertIsNone(staff.classify(label), label)

    def test_parse_csv_counts_only_eligible_staff_in_latest_year(self):
        raw = make_csv([
            row(2024, 1, "Cagliari", PO, 100), row(2025, 1, "Cagliari", PO, 120),
            row(2025, 1, "Cagliari", PA, 200, "M"), row(2025, 1, "Cagliari", PA, 50, "F", "02"),
            row(2025, 1, "Cagliari", RU, 30), row(2025, 1, "Cagliari", RTD, 70),
            row(2025, 1, "Cagliari", ASS, 400), row(2025, 1, "Cagliari", CON, 90),
            row(2025, 2, "Sassari", PO, 40),
        ])
        result = staff.parse_csv(raw)
        self.assertEqual(result["year"], 2025)
        self.assertEqual(result["asOf"], "2025-12-31")
        cagliari = next(e for e in result["atenei"] if e["name"] == "Cagliari")
        self.assertEqual((cagliari["ord"], cagliari["assoc"], cagliari["ric"], cagliari["total"]), (120, 250, 100, 470))
        self.assertEqual(result["qualifiche"]["Assegnista di ricerca"]["classe"], None)

    def test_parse_csv_accepts_commas_escaped_names_and_latin1(self):
        text = 'ANNO,COD_ATENEO,NOME\\_ATENEO,DESC\\_QUALIFICA,N\\_PERS\\_DR\n2025,7,"Università di Pisa",Professore Ordinario,"1.234"\n'
        result = staff.parse_csv(text.encode("cp1252"))
        self.assertEqual(result["atenei"][0]["ord"], 1234)
        self.assertEqual(result["atenei"][0]["name"], "Università di Pisa")

    def test_parse_csv_rejects_unknown_format(self):
        with self.assertRaises(ValueError):
            staff.parse_csv(b"a;b;c\n1;2;3\n")

    def test_rank_resources_prefers_newest_dataset_and_discipline_area(self):
        packages = [
            {"title": "2020-2024 Personale universitario", "resources": [
                {"name": "Personale docente per area scientifico disciplinare", "format": "CSV", "url": "https://dati-ustat.mur.gov.it/old.csv"}]},
            {"title": "2020-2025 Personale universitario", "resources": [
                {"name": "Personale tecnico amministrativo", "format": "CSV", "url": "https://dati-ustat.mur.gov.it/tecnico.csv"},
                {"name": "Personale docente di ruolo e ricercatore per area scientifico disciplinare", "format": "CSV", "url": "https://dati-ustat.mur.gov.it/new.csv"},
                {"name": "Scheda", "format": "PDF", "url": "https://dati-ustat.mur.gov.it/x.pdf"}]},
            {"title": "Bilanci degli atenei", "resources": [{"name": "area scientifico", "format": "CSV", "url": "https://dati-ustat.mur.gov.it/altro.csv"}]},
        ]
        urls = [c["url"].rsplit("/", 1)[1] for c in staff.rank_resources(packages)]
        self.assertEqual(urls, ["new.csv", "tecnico.csv", "old.csv"])

    def test_match_exact_and_partial_names_without_double_use(self):
        atenei = [
            {"name": "Cagliari", "code": "1", "ord": 1, "assoc": 1, "ric": 1, "total": 3},
            {"name": "Roma La Sapienza", "code": "2", "ord": 1, "assoc": 1, "ric": 1, "total": 3},
            {"name": "Bologna", "code": "3", "ord": 1, "assoc": 1, "ric": 1, "total": 3},
            {"name": "Milano", "code": "4", "ord": 1, "assoc": 1, "ric": 1, "total": 3},
            {"name": "Milano Bicocca", "code": "5", "ord": 1, "assoc": 1, "ric": 1, "total": 3},
        ]
        seats = {
            "A": {"Università degli Studi di CAGLIARI"},
            "B": {'Università degli Studi di ROMA "La Sapienza"'},
            "C": {"Alma Mater Studiorum - Università di BOLOGNA"},
            "D": {"Università degli Studi di MILANO"},
            "E": {"Università degli Studi di MILANO-BICOCCA"},
            "F": {"Consiglio Nazionale delle Ricerche"},
            "G": {"Università degli Studi di ATLANTIDE"},
        }
        by_cf, unmatched = staff.match(atenei, seats)
        self.assertEqual({cf: v["name"] for cf, v in by_cf.items()},
                         {"A": "Cagliari", "B": "Roma La Sapienza", "C": "Bologna", "D": "Milano", "E": "Milano Bicocca"})
        self.assertEqual(unmatched, ["Università degli Studi di ATLANTIDE"])

    def test_update_handles_success_failure_and_reuse(self):
        units = [{"cf": "A", "ateneo": "Università degli Studi di CAGLIARI"}]
        good = {"year": 2025, "asOf": "2025-12-31", "source": {"title": "t", "url": "u"}, "qualifiche": {},
                "atenei": [{"name": "Cagliari", "code": "1", "ord": 10, "assoc": 20, "ric": 5, "total": 35}]}
        ok = staff.update(None, units, "2026-12-09T10:00:00Z", fetcher=lambda: dict(good))
        self.assertEqual((ok["status"], ok["fetchedAt"], ok["byCf"]["A"]["total"]), ("ok", "2026-12-09", 35))

        def boom():
            raise RuntimeError("portale non raggiungibile")
        self.assertEqual(staff.update(None, units, "2026-12-09T10:00:00Z", fetcher=boom)["status"], "error")
        stale = staff.update(ok, units, "2026-12-10T10:00:00Z", force=True, fetcher=boom)
        self.assertEqual((stale["status"], stale["byCf"]["A"]["total"]), ("stale", 35))
        calls = []
        fresh = staff.update(ok, units, "2026-12-20T10:00:00Z", fetcher=lambda: calls.append(1) or dict(good))
        self.assertEqual((calls, fresh["status"]), ([], "ok"))
        old = staff.update(ok, units, "2027-02-15T10:00:00Z", fetcher=lambda: calls.append(1) or dict(good))
        self.assertEqual(calls, [1])

    def test_fetch_latest_end_to_end_with_fake_portal(self):
        rows = []
        for i in range(60):
            rows += [row(2025, i, f"Ateneo {i}", PO, 150), row(2025, i, f"Ateneo {i}", PA, 250), row(2025, i, f"Ateneo {i}", RU, 400)]
        csv_bytes = make_csv(rows)
        package = {"success": True, "result": {"results": [{"title": "2020-2025 Personale universitario", "resources": [
            {"name": "Personale docente per area scientifico disciplinare", "format": "CSV", "url": "https://dati-ustat.mur.gov.it/a.csv"}]}]}}

        def get(url, accept="*/*"):
            return json.dumps(package).encode() if "package_search" in url else csv_bytes
        result = staff.fetch_latest(get)
        self.assertEqual(sum(e["total"] for e in result["atenei"]), 60 * 800)
        self.assertEqual(result["source"]["url"], "https://dati-ustat.mur.gov.it/a.csv")

        def tiny(url, accept="*/*"):
            return json.dumps(package).encode() if "package_search" in url else make_csv([row(2025, 1, "Solo", PO, 5)])
        with self.assertRaises(RuntimeError):
            staff.fetch_latest(tiny)

    def test_fetch_refuses_foreign_hosts(self):
        with self.assertRaises(ValueError):
            staff.fetch("https://example.com/personale.csv")


if __name__ == "__main__":
    unittest.main()
