import unittest
from unittest.mock import patch

import playlist


class PlaylistTests(unittest.TestCase):
    def test_ler_canal_com_metadados(self):
        entries = playlist.parse_m3u('\ufeff#EXTM3U\n#EXTINF:-1 tvg-id="canal" tvg-logo="https://exemplo.com/logo.png" group-title="Notícias",Canal\nhttps://exemplo.com/live/canal\n')
        self.assertEqual(len(entries), 1)
        self.assertEqual((entries[0].name, entries[0].group, entries[0].kind), ('Canal', 'Notícias', 'TV'))
        self.assertEqual(entries[0].logo, 'https://exemplo.com/logo.png')

    def test_categoria_nao_transformar_canal_em_filme(self):
        self.assertEqual(playlist.classify_m3u('Canal', 'Filmes e Séries', 'https://exemplo.com/canal.mp4'), 'TV')
        self.assertEqual(playlist.classify_m3u('Filme', '', 'https://exemplo.com/movie/1'), 'Filmes')

    def test_agrupa_e_ordena_episodios(self):
        entries = playlist.parse_m3u('#EXTM3U\n#EXTINF:-1 group-title="Drama",Minha Série S01E02\nhttps://exemplo.com/series/2\n#EXTINF:-1 group-title="Drama",Minha Série S01E01\nhttps://exemplo.com/series/1\n')
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].name, 'Minha Série')
        self.assertEqual([episode[1] for episode in entries[0].episodes], [1, 2])

    def test_rejeita_arquivos_locais_e_descarta_metadados(self):
        entries = playlist.parse_m3u('#EXTM3U\n#EXTINF:-1,Privado\nfile:///etc/passwd\nhttps://exemplo.com/canal\n')
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].name, 'https://exemplo.com/canal')

    def test_limite_de_linha(self):
        with patch.object(playlist, 'MAX_M3U_LINE', 8):
            with self.assertRaisesRegex(ValueError, 'limites de segurança'):
                playlist.parse_m3u('123456789')

    def test_limite_de_entradas(self):
        with patch.object(playlist, 'MAX_M3U_ENTRIES', 1):
            with self.assertRaisesRegex(ValueError, 'limites de segurança'):
                playlist.parse_m3u('https://exemplo.com/1\nhttps://exemplo.com/2')


if __name__ == '__main__':
    unittest.main()
