import io
import unittest
import urllib.error
import urllib.request
from contextlib import redirect_stdout
from unittest.mock import patch

import provider


class ProviderTests(unittest.TestCase):
    def setUp(self):
        provider._XTREAM_POST_SERVERS.clear()
        self.addCleanup(provider._XTREAM_POST_SERVERS.clear)

    def test_valida_url_e_credenciais(self):
        provider.validate_server('https://example.com:8080', 'usuario', 'senha')
        for server in ('file:///tmp/lista', 'https://example.com/caminho', 'https://u:p@example.com'):
            with self.subTest(server=server), self.assertRaises(ValueError):
                provider.validate_server(server, 'usuario', 'senha')
        with self.assertRaises(ValueError):
            provider.validate_server('https://example.com', '', 'senha')

    def test_extrai_dados_xtream_de_lista(self):
        url = 'https://example.com:8080/get.php?username=ana%40exemplo&password=a%2Fb'
        self.assertEqual(provider.xtream_from_m3u_url(url), ('https://example.com:8080', 'ana@exemplo', 'a/b'))
        self.assertIsNone(provider.xtream_from_m3u_url('https://example.com/lista.m3u'))

    def test_url_de_reproducao_codifica_credenciais(self):
        self.assertEqual(provider.stream_url('https://example.com', 'a/b', 'x y', 'TV', 123, '../../bad'),
                         'https://example.com/live/a%2Fb/x%20y/123.ts')

    def test_cancelamento_interrompe_antes_da_proxima_consulta(self):
        cancelled = False

        def response(*args):
            nonlocal cancelled
            cancelled = True
            return {'user_info': {'auth': 1}}

        with patch('provider.xtream_json', side_effect=response) as request:
            with self.assertRaises(InterruptedError):
                provider.catalog('https://example.com', 'u', 'p', cancelled=lambda: cancelled)
        self.assertEqual(request.call_count, 1)

    def test_autenticacao_recusada(self):
        with patch('provider.xtream_json', return_value={'user_info': {'auth': 0}}):
            with self.assertRaisesRegex(ValueError, 'autenticação'):
                provider.catalog('https://example.com', 'u', 'p')

    def test_catalogo_mapeia_tipos_e_ignora_ids_invalidos(self):
        responses = [
            {'user_info': {'auth': 1}},
            [{'category_id': '1', 'category_name': 'Canais'}],
            [{'stream_id': 2, 'name': 'Canal', 'category_id': '1'}, {'stream_id': '../3'}],
            [], [{'stream_id': 3, 'name': 'Filme', 'container_extension': 'mkv'}],
            [], [{'series_id': 4, 'name': 'Série'}],
        ]
        with patch('provider.xtream_json', side_effect=responses):
            entries = provider.catalog('https://example.com', 'u', 'p')
        self.assertEqual([(e.name, e.kind, e.group) for e in entries],
                         [('Canal', 'TV', 'Canais'), ('Filme', 'Filmes', 'Sem categoria'), ('Série', 'Séries', 'Sem categoria')])
        self.assertTrue(entries[0].url.endswith('/live/u/p/2.ts'))
        self.assertTrue(entries[1].url.endswith('/movie/u/p/3.mkv'))
        self.assertEqual(entries[2].url, '')

    def test_404_tenta_post_e_reutiliza_metodo(self):
        with patch('provider.fetch', side_effect=[ValueError('HTTP 404: servidor recusou a requisição.'), b'{}', b'{}']) as fetch:
            with redirect_stdout(io.StringIO()):
                provider.xtream_json('https://example.com', 'u', 'p')
                provider.xtream_json('https://example.com', 'u', 'p')
        self.assertIn('username=u', fetch.call_args_list[0].args[0])
        self.assertIn(b'password=p', fetch.call_args_list[1].kwargs['post_data'])
        self.assertIn(b'password=p', fetch.call_args_list[2].kwargs['post_data'])

    def test_respostas_invalidas_e_grandes(self):
        with patch('provider.fetch', return_value=b'nao e json'):
            with redirect_stdout(io.StringIO()), self.assertRaisesRegex(ValueError, 'JSON válido'):
                provider.xtream_json('https://example.com', 'u', 'p')
        response = io.BytesIO(b'12345')
        with patch.object(provider._FETCH_OPENER, 'open', return_value=response):
            with self.assertRaisesRegex(ValueError, 'limite permitido'):
                provider.fetch('https://example.com', max_bytes=4)

    def test_redirecionamento_nao_envia_credenciais_a_outro_servidor(self):
        handler = provider._SafeRedirectHandler()
        request = urllib.request.Request('https://example.com/api?password=segredo')
        for target in ('https://outro.com/api', 'http://example.com/api', 'file:///tmp/a'):
            with self.subTest(target=target), self.assertRaises(ValueError):
                handler.redirect_request(request, None, 302, '', {}, target)
        self.assertIsNotNone(handler.redirect_request(request, None, 302, '', {}, 'https://example.com/outra'))

    def test_erros_e_urls_de_capa(self):
        self.assertNotIn('segredo', provider.safe_public_error(ValueError('falhou senha=segredo')))
        for url in ('http://127.0.0.1/a', 'http://localhost/a', 'file:///tmp/a', 'https://u:p@example.com/a'):
            with self.subTest(url=url):
                self.assertFalse(provider._safe_cover_url(url))
        self.assertTrue(provider._safe_cover_url('https://example.com/capa.png'))


if __name__ == '__main__':
    unittest.main()
