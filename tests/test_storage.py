import json
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import storage


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)

    def test_perfil_padrao_usa_caminho_antigo(self):
        path = storage.profile_file(self.directory, storage.DEFAULT_PROFILE_ID, 'favorites.json')
        path.write_text('["favorito"]', encoding='utf-8')
        self.assertEqual(path, self.directory / 'favorites.json')
        self.assertEqual(storage.read_favorites(path), {'favorito'})
        self.assertEqual(storage.profile_file(self.directory, 'a' * 32, 'favorites.json'),
                         self.directory / 'profiles' / ('a' * 32) / 'favorites.json')

    def test_perfis_existentes_e_fallback_de_ativo(self):
        profiles = [{'id': 'a' * 32, 'name': 'Ana'}, {'id': '../inválido', 'name': 'Inválido'}]
        storage.atomic_private_json(self.directory / 'profiles.json', {'profiles': profiles, 'active': 'inexistente'})
        self.assertEqual(storage.read_profiles(self.directory), ([profiles[0]], 'a' * 32))

    def test_gravacao_privada_e_leitura(self):
        path = self.directory / 'perfil' / 'positions.json'
        data = {'filme': {'time': 123, 'title': 'Título'}}
        storage.atomic_private_json(path, data)
        self.assertEqual(storage.read_dict(path), data)
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)

    def test_falha_na_substituicao_preserva_arquivo_e_limpa_temporario(self):
        path = self.directory / 'preferences.json'
        storage.atomic_private_json(path, {'volume': 10})
        with patch('storage.os.replace', side_effect=OSError('falha simulada')):
            with self.assertRaises(OSError):
                storage.atomic_private_json(path, {'volume': 20})
        self.assertEqual(storage.read_dict(path), {'volume': 10})
        self.assertEqual(list(self.directory.iterdir()), [path])

    def test_dados_ausentes_ou_invalidos(self):
        self.assertEqual(storage.read_profiles(self.directory)[1], storage.DEFAULT_PROFILE_ID)
        path = self.directory / 'bad.json'
        path.write_text('{inválido', encoding='utf-8')
        self.assertEqual(storage.read_dict(path), {})
        self.assertEqual(storage.read_history(path), [])
        self.assertEqual(storage.read_favorites(path), set())
        self.assertEqual(storage.read_sources(path), ([], None))

    def test_historico_e_contas_existentes(self):
        history = self.directory / 'history.json'
        history.write_text(json.dumps(list(range(105))), encoding='utf-8')
        self.assertEqual(storage.read_history(history), [str(x) for x in range(100)])
        accounts = self.directory / 'accounts.json'
        source = {'id': '123', 'kind': 'xtream', 'name': 'Lista'}
        accounts.write_text(json.dumps({'sources': [source, {'kind': 'desconhecido'}], 'active': '123'}), encoding='utf-8')
        self.assertEqual(storage.read_sources(accounts), ([source], '123'))


if __name__ == '__main__':
    unittest.main()
