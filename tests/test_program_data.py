import unittest

from program_data import decode_epg_text, epg_equivalence_key, epg_programs, metadata_summary


class ProgramDataTests(unittest.TestCase):
    def test_titulo_e_descricao_codificados(self):
        self.assertEqual(decode_epg_text('Sm9ybmFs'), 'Jornal')
        self.assertEqual(decode_epg_text('Texto comum'), 'Texto comum')
        self.assertEqual(decode_epg_text(None), '')

    def test_programas_validos_ordenados_e_invalidos_ignorados(self):
        payload = {'epg_listings': [
            {'title': 'Sm9ybmFs', 'start_timestamp': '300', 'stop_timestamp': '400'},
            {'title': '', 'start_timestamp': 100, 'stop_timestamp': 200},
            {'title': 'Inválido', 'start_timestamp': 250, 'stop_timestamp': 200},
            {'start_timestamp': 'erro', 'stop_timestamp': 300},
            None,
        ]}
        programs = epg_programs(payload)
        self.assertEqual([item['title'] for item in programs], ['Programa sem título', 'Jornal'])
        self.assertEqual([item['start'] for item in programs], [100, 300])
        self.assertEqual(epg_programs({'epg_listings': 'incorreto'}), [])

    def test_equivalencia_remove_apenas_sufixos_tecnicos(self):
        self.assertEqual(epg_equivalence_key('Canal HD'), epg_equivalence_key('Canal FHD'))
        self.assertNotEqual(epg_equivalence_key('Canal 1 HD'), epg_equivalence_key('Canal 2 HD'))

    def test_metadados_incompletos_e_alternativos(self):
        fields, synopsis = metadata_summary({'info': {'original_name': 'Original', 'plot': 'Sinopse'}, 'movie_data': {'year': 2023}})
        self.assertIn(('Título original', 'Original'), fields)
        self.assertIn(('Lançamento', '2023'), fields)
        self.assertEqual(synopsis, 'Sinopse')
        self.assertEqual(metadata_summary({'info': [], 'movie_data': None}), ([], ''))


if __name__ == '__main__':
    unittest.main()
