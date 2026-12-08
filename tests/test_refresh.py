import json
import sys
import unittest
from unittest.mock import patch
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from refresh import MANUAL_SOURCES, PROJECT_SECTOR, annex_url, apply_title_overrides, assign_sectors, category, discover, parse_annex, parse_rows, validate  # noqa: E402


PE_GU_TEXT = ''' Cofinanziamento Contributo MUR 
1
PI GIBIINO Gian Piero 
2026P5XAWZ_001
Alma Mater Studiorum - Università di 
BOLOGNA 80007010376 130.227,00 € 333.763,00 € 463.990,00 € 333.763,00 € 
2
RU PALAZZI Valentina 
2026P5XAWZ_005 Università degli Studi di PERUGIA 00448820548 74.907,00 € 257.204,00 € 332.111,00 € 257.204,00 € 
3
RU PIACIBELLO Anna 
2026P5XAWZ_006 Politecnico di TORINO 00518460019 109.347,00 € 238.344,00 € 347.691,00 € 238.344,00 € 
4
RU COLANTONIO Paolo 
2026P5XAWZ_007
Università degli Studi di ROMA "Tor 
Vergata" 80213750583 78.609,00 € 195.824,00 € 274.433,00 € 195.824,00 € 
 393.090,00 € 1.025.135,00 € 1.025.135,00 € 
1
PI ROMANO Silvia 
2026P4Z3FE_001 Consiglio Nazionale delle Ricerche 80054330586 192.600,00 € 333.176,00 € 525.776,00 € 333.176,00 € 
2
RU DELL'OLIO Francesco 
2026P4Z3FE_002 Politecnico di BARI 93051590722 97.156,00 € 230.308,00 € 327.464,00 € 230.308,00 € 
3
RU RUSCIANO Giulia 
2026P4Z3FE_003
Università degli Studi di Napoli Federico 
II 00876220633 68.052,00 € 230.681,00 € 298.733,00 € 230.681,00 € 
4
RU VERGARO Viviana 
2026P4Z3FE_004 Università del SALENTO 80008870752 102.078,00 € 230.970,00 € 333.048,00 € 230.970,00 € 
 459.886,00 € 1.025.135,00 € 1.025.135,00 € 
 TOTALE COMPLESSIVO 2.050.270,00 € 
1. 2026P5XAWZ - Sensing-enabled MMICs for Adaptive Reconfigurable Millimeter-wave Transmitters (SMART)
Totale
2. 2026P4Z3FE - Multiplexed nanophotonic sensing platform for real-time monitoring of 3D blood-brain barrier spheroids (BIC-MULTISENSE)
Totale
Tabella B – Progetti finanziati graduatoria unica Macrosettore PE
 Valutazione di Congruità 
N° Nome Responsabile dell'Unità Ateneo/Ente Costo totale congruo Contributo MUR assegnato Codice Fiscale 
Ateneo/Ente
'''


HYBRID_GU_TEXT = ''' Cofinanziamento Contributo MUR 
1 PI BIANCOLILLO Alessandra 2026HTZ983_001 Università degli Studi dell'AQUILA 01021630668 61.046,00 372.472,00 433.518,00 372.472,00
2 RU MARTINES Enrico 2026HTZ983_002 Università degli Studi di PARMA 00308780345 21.992,00 379.685,00 401.677,00 379.685,00
3 RU CICIRELLI Franco Domenico 2026HTZ983_003 Consiglio Nazionale delle Ricerche 80054330586 91.234,00 333.102,00 424.336,00 333.102,00
4 RU GATTIGLIA Gabriele 2026HTZ983_004 Università di PISA 80003670504 22.031,00 386.771,00 408.802,00 386.771,00
196.303,00 1.472.030,00 1.472.030,00
1 PI VALENTINI Lorenzo 2026HN4FB7_001 Alma Mater Studiorum - Università di 
BOLOGNA 80007010376 121.800,00 274.076,00 395.876,00 274.076,00
2 RU CONTI Andrea 2026HN4FB7_002 Università degli Studi di FERRARA 80007370382 121.125,00 231.228,00 352.353,00 231.228,00
3 RU AMORETTI Michele 2026HN4FB7_003 Università degli Studi di PARMA 00308780345 59.625,00 234.364,00 293.989,00 234.364,00
4 RU MARZI Giacomo 2026HN4FB7_004 Scuola IMT Alti Studi - LUCCA 92037570469 148.625,00 221.797,00 370.422,00 221.797,00
5 RU CICCONETTI Claudio 2026HN4FB7_005 Consiglio Nazionale delle Ricerche 80054330586 78.690,00 199.111,00 277.801,00 199.111,00
6 RU MARANO Stefano 2026HN4FB7_006 Università degli Studi di SALERNO 80018670655 70.875,00 39.424,00 110.299,00 39.424,00
600.740,00 1.200.000,00 1.200.000,00
2.672.030,00
 Valutazione di Congruità Costo 
totale 
congruo 
 Contributo 
MUR 
assegnato 
 TOTALE COMPLESSIVO 
Totale
N° Nome Responsabile dell'Unità Ateneo/Ente Codice Fiscale 
Ateneo/Ente
1. 2026HTZ983 - SCRIBA - Scalable sCientific integRation of visible and InvisiBle dimensions in Archival ecosystems
Totale
2. 2026HN4FB7 - Reliability and Optimization for Quantum Internet (ROQI)
'''


class RefreshTest(unittest.TestCase):
    def test_replacement_decree_wins(self):
        html = b'''<div>
          <p>BANDO PRIN 2026 <a href="https://www.mur.gov.it/it/atti-e-normativa/32">DDG n. 32 - MACROSETTORE PE - SETTORE PE7</a> - annullato</p>
          <p>BANDO PRIN 2026 <a href="https://www.mur.gov.it/it/atti-e-normativa/45">DDG n. 45 - MACROSETTORE PE - SETTORE PE7</a> - sostituisce 32</p>
          <p>BANDO PRIN 2026 <a href="https://www.mur.gov.it/it/atti-e-normativa/50">DDG n. 50 - MACROSETTORE LS - SETTORE LS6</a></p>
        </div>'''
        found = {item['sector']: item['decreto'] for item in discover(html, 'ordinary')}
        self.assertEqual(found, {'PE7': '45', 'LS6': '50'})
        self.assertEqual(category('LINEA TEMATICA INTELLIGENZA ARTIFICIALE (IA)', 'hybrid'), 'IA')

    def test_wrapped_units_and_local_funding(self):
        raw = '''PE1 - Tabella B - Progetti finanziati
        1 PI VERDI Ada 2026ABCDEF_001 Universita degli Studi di ESEMPIO
        12345678901 100.000,00 200.000,00 300.000,00 200.000,00
        2
        RU ROSSI Luca
        2026ABCDEF_002 Ateneo Secondo 12345678902 80.000,00 120.000,00 200.000,00 120.000,00
        1. 2026ABCDEF - Un progetto di prova
        TOTALE COMPLESSIVO 320.000,00
        '''
        item = {'program': 'ordinary', 'sector': 'PE1', 'decreto': '29'}
        rows = parse_rows(raw, item, 'https://www.mur.gov.it/example.pdf', {'units': []})
        validate(rows, item, None, raw)
        self.assertEqual([(u['unit'], u['role'], u['mur']) for u in rows],
                         [('2026ABCDEF_001', 'PI', 200000), ('2026ABCDEF_002', 'RU', 120000)])
        self.assertEqual(rows[0]['titolo'], 'Un progetto di prova')

    def test_graduatoria_unica_is_recognised(self):
        self.assertEqual(category("BANDO PRIN 2026 – Macrosettore LS – Graduatoria unica - Approvazione", "ordinary"), "LS-GU")
        self.assertEqual(category("Decreto n. 70 Macrosettore PE – scorrimento della graduatoria", "ordinary"), "PE-GU")
        self.assertEqual(category("BANDO PRIN 2026 – Macrosettore LS – Settore LS 5 - Approvazione", "ordinary"), "LS5")
        self.assertEqual(category("Scorrimento della graduatoria unica PRIN 2026 Hybrid", "hybrid"), "HYB-GU")
        self.assertEqual(category("PRIN Hybrid - Linea tematica Quantum technologies - Approvazione", "hybrid"), "QUANTUM-TECHNOLOGIES")

    def test_manual_sources_are_official_and_unique(self):
        sectors = [m["sector"] for m in MANUAL_SOURCES]
        self.assertEqual(len(sectors), len(set(sectors)))
        for m in MANUAL_SOURCES:
            self.assertTrue(m["sector"].endswith("-GU"))
            self.assertTrue(m["pdf"].startswith("https://www.mur.gov.it/") and m["pdf"].endswith(".pdf"))

    def test_rows_with_euro_symbol_and_wrapped_names(self):
        item = {"program": "ordinary", "sector": "PE-GU", "decreto": ""}
        rows = parse_rows(PE_GU_TEXT, item, "test", {"units": []})
        validate(rows, item, None, PE_GU_TEXT)
        self.assertEqual(len(rows), 8)
        self.assertEqual(sum(u["mur"] for u in rows), 2_050_270)
        self.assertEqual({u["group"] for u in rows}, {"PE"})
        self.assertIn("Alma Mater Studiorum - Università di BOLOGNA", {u["ateneo"] for u in rows})

    def test_hybrid_scorrimento_with_separate_total(self):
        item = {"program": "hybrid", "sector": "HYB-GU", "decreto": ""}
        rows = parse_rows(HYBRID_GU_TEXT, item, "test", {"units": []})
        validate(rows, item, None, HYBRID_GU_TEXT)
        self.assertEqual((len(rows), sum(u["mur"] for u in rows)), (10, 2_672_030))
        self.assertEqual({u["project"] for u in rows}, {"2026HTZ983", "2026HN4FB7"})

    def test_known_sectors_are_assigned_to_scorrimento_projects(self):
        item = {"program": "hybrid", "sector": "HYB-GU", "decreto": ""}
        rows = assign_sectors(parse_rows(HYBRID_GU_TEXT, item, "test", {"units": []}), item)
        by_project = {u["project"]: (u["sector"], u["group"]) for u in rows}
        self.assertEqual(by_project["2026HTZ983"], ("IA", "IA"))
        self.assertEqual(by_project["2026HN4FB7"], ("QUANTUM-TECHNOLOGIES", "QUANTUM-TECHNOLOGIES"))
        self.assertEqual({u["fonte"] for u in rows}, {"HYB-GU"})
        # Ripetere l'assegnazione non cambia nulla.
        self.assertEqual(rows, assign_sectors(rows, item))

    def test_ordinary_scorrimento_projects_get_their_sector(self):
        item = {"program": "ordinary", "sector": "PE-GU", "decreto": ""}
        rows = assign_sectors(parse_rows(PE_GU_TEXT, item, "test", {"units": []}), item)
        self.assertEqual({u["sector"] for u in rows}, {"PE7"})
        self.assertEqual({u["group"] for u in rows}, {"PE"})
        self.assertEqual({u["fonte"] for u in rows}, {"PE-GU"})

    def test_unknown_projects_keep_the_graduatoria_unica_entry(self):
        item = {"program": "ordinary", "sector": "PE-GU", "decreto": ""}
        with patch.dict(PROJECT_SECTOR, clear=True):
            rows = assign_sectors(parse_rows(PE_GU_TEXT, item, "test", {"units": []}), item)
        self.assertEqual({u["sector"] for u in rows}, {"PE-GU"})
        self.assertEqual({u["group"] for u in rows}, {"PE"})

    def test_mapped_sectors_look_like_real_sectors(self):
        import re
        for code, sector in PROJECT_SECTOR.items():
            self.assertRegex(code, r"^2026[A-Z0-9]{6}$")
            self.assertTrue(re.fullmatch(r"(LS|PE|SH)\d{1,2}|IA|CYB|[A-Z-]+", sector), sector)

    def test_title_override_only_touches_listed_projects(self):
        units = [
            {"project": "2026PFKX9H", "titolo": "ERror-aware Reasoning: Algebraic and proof Theoretic Approaches (ERRATA)"},
            {"project": "2026P5XAWZ", "titolo": "Sensing-enabled MMICs (SMART)"},
        ]
        out = apply_title_overrides(units)
        self.assertEqual(out[0]["titolo"], "ERror-aware Reasoning: Algebraic and proof Theoretic Approaches")
        self.assertEqual(out[1]["titolo"], "Sensing-enabled MMICs (SMART)")
        self.assertEqual(out, apply_title_overrides(out))

    def test_annex_with_graduatoria_name_is_found(self):
        page = "https://www.mur.gov.it/it/atti-e-normativa/x"
        base = "https://www.mur.gov.it/sites/default/files/2026-10/"
        markup = (
            f'<a href="{base}PE4_Tabella_A_Graduatoria%20finale.pdf">Tabella A</a>'
            f'<a href="{base}PE4_Tabella_B_Graduatoria%20finale.pdf">Tabella B</a>'
        ).encode()
        self.assertTrue(annex_url(markup, page).endswith("PE4_Tabella_B_Graduatoria%20finale.pdf"))
        both = markup + f'<a href="{base}PE4_Tabella_B_Progetti_finanziati.pdf">B</a>'.encode()
        self.assertTrue(annex_url(both, page).endswith("Progetti_finanziati.pdf"))
        with self.assertRaises(ValueError):
            annex_url(f'<a href="{base}PE4_Tabella_A_Graduatoria%20finale.pdf">A</a>'.encode(), page)

    def test_pdf_is_read_and_balanced(self):
        import fitz
        doc = fitz.open()
        page = doc.new_page()
        lines = [
            'PE1 - Tabella B - Progetti finanziati',
            '1 PI VERDI Ada 2026ABCDEF_001 Ateneo Demo 12345678901 100.000,00 200.000,00 300.000,00 200.000,00',
            '2 RU ROSSI Luca 2026ABCDEF_002 Ateneo Due 12345678902 80.000,00 120.000,00 200.000,00 120.000,00',
            'TOTALE COMPLESSIVO 320.000,00',
        ]
        for i, line in enumerate(lines):
            page.insert_text((25, 40 + i * 30), line, fontsize=7)
        rows = parse_annex(doc.tobytes(), {'program':'ordinary','sector':'PE1','decreto':'29'},
                           'https://www.mur.gov.it/example.pdf', None, {'units':[]})
        self.assertEqual([u['mur'] for u in rows], [200000,120000])

    def test_initial_snapshot_has_no_duplicate_or_missing_pi(self):
        data = json.loads((ROOT / 'data' / 'prin.json').read_text(encoding='utf-8'))
        units = data['units']
        identifiers = {(u['program'], u['unit']) for u in units}
        self.assertEqual(len(units), len(identifiers))
        by_program = {p: [u for u in units if u['program'] == p] for p in ('ordinary','hybrid')}
        if data['checkedAt'] is None:
            self.assertEqual((len(by_program['ordinary']),len(by_program['hybrid'])), (726,92))
            self.assertEqual((sum(u['mur'] for u in by_program['ordinary']),sum(u['mur'] for u in by_program['hybrid'])),
                             (155398008,23197367))
        for source in data['sources']:
            # Le unità delle graduatorie uniche hanno il settore reale, ma restano legate alla loro fonte.
            matching = [u for u in units if (u['program'],u.get('fonte', u['sector'])) == (source['program'],source['sector'])]
            self.assertEqual(len(matching),source['units'])
            self.assertEqual(sum(u['mur'] for u in matching),source['total'])
        for p in by_program:
            projects = {u['project'] for u in by_program[p]}
            for code in projects:
                self.assertEqual(sum(u['role'] == 'PI' for u in by_program[p] if u['project'] == code), 1, (p,code))


if __name__ == '__main__':
    unittest.main()
