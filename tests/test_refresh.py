import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from refresh import MANUAL_SOURCES, annex_url, category, discover, parse_annex, parse_rows, validate  # noqa: E402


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
            matching = [u for u in units if (u['program'],u['sector']) == (source['program'],source['sector'])]
            self.assertEqual(len(matching),source['units'])
            self.assertEqual(sum(u['mur'] for u in matching),source['total'])
        for p in by_program:
            projects = {u['project'] for u in by_program[p]}
            for code in projects:
                self.assertEqual(sum(u['role'] == 'PI' for u in by_program[p] if u['project'] == code), 1, (p,code))


if __name__ == '__main__':
    unittest.main()
