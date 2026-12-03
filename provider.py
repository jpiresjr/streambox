"""Comunicação HTTP e integração com provedores IPTV."""
import ipaddress
import json
import re
import urllib.error
import urllib.request
from urllib.parse import quote, urlencode, urlparse, parse_qs, urljoin

from playlist import Entry

MAX_BYTES = 80 * 1024 * 1024


def safe_public_error(exc):
    """Do not surface remote error strings that may contain IPTV credentials."""
    message = str(exc)
    if message.startswith('HTTP 429:'):
        return 'HTTP 429: limite de requisições do servidor. Aguarde antes de tentar novamente.'
    if re.fullmatch(r'HTTP [0-9]{3}: servidor recusou a requisição\.', message):
        return message
    if message in ('Não foi possível conectar ao servidor.',
                   'Resposta excedeu o limite permitido.',
                   'O servidor não retornou uma lista M3U válida.',
                   'A API não retornou JSON válido.',
                   'Use um endereço HTTP ou HTTPS.',
                   'Redirecionamento para protocolo não permitido.',
                   'Redirecionamento HTTPS para HTTP bloqueado.',
                   'Redirecionamento para outro servidor bloqueado por segurança.',
                   'Lista M3U excedeu os limites de segurança.'):
        return message
    return 'Não foi possível concluir a operação. Confira a fonte IPTV e tente novamente.'


def _origin(url):
    parsed = urlparse(url)
    return (parsed.scheme.lower(), (parsed.hostname or '').lower(), parsed.port or (443 if parsed.scheme == 'https' else 80))


class _SafeRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Never forward IPTV credentials to a different host or downgrade TLS."""
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urljoin(req.full_url, newurl)
        old = urlparse(req.full_url)
        new = urlparse(target)
        if new.scheme not in ('http', 'https') or not new.hostname:
            raise ValueError('Redirecionamento para protocolo não permitido.')
        if old.scheme == 'https' and new.scheme != 'https':
            raise ValueError('Redirecionamento HTTPS para HTTP bloqueado.')
        # A URL Xtream pode incluir usuario/senha na query ou no corpo POST.
        # Rejeita troca de origem para não enviar segredos a terceiros.
        if _origin(req.full_url) != _origin(target):
            raise ValueError('Redirecionamento para outro servidor bloqueado por segurança.')
        return super().redirect_request(req, fp, code, msg, headers, target)


_FETCH_OPENER = urllib.request.build_opener(_SafeRedirectHandler())


def _safe_cover_url(url):
    """Reject loopback, link-local and private IP literals in untrusted cover URLs."""
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ('http', 'https') or not parsed.hostname or parsed.username or parsed.password:
            return False
        host = parsed.hostname.strip('[]').lower().rstrip('.')
        if host in ('localhost', 'localhost.localdomain') or host.endswith(('.localhost', '.local')):
            return False
        try:
            ip = ipaddress.ip_address(host)
        except ValueError:
            return True  # Public hostnames; DNS rebinding remains outside this check.
        return ip.is_global
    except ValueError:
        return False


def fetch(url, accept='application/json', max_bytes=MAX_BYTES, post_data=None):
    if urlparse(url).scheme not in ('http', 'https'):
        raise ValueError('Use um endereço HTTP ou HTTPS.')
    request = urllib.request.Request(url, data=post_data, headers={'User-Agent': 'curl/8.5.0', 'Accept': accept})
    try:
        with _FETCH_OPENER.open(request, timeout=35) as response:
            data = response.read(max_bytes + 1)
    except urllib.error.HTTPError as exc:
        if exc.code == 429:
            raise ValueError('HTTP 429: limite de requisições do servidor. Aguarde antes de tentar novamente.') from None
        raise ValueError(f'HTTP {exc.code}: servidor recusou a requisição.') from None
    except urllib.error.URLError:
        raise ValueError('Não foi possível conectar ao servidor.') from None
    if len(data) > max_bytes:
        raise ValueError('Resposta excedeu o limite permitido.')
    return data


_XTREAM_POST_SERVERS = set()

def xtream_json(server, username, password, action=None, **params):
    query = {'username': username, 'password': password}
    if action:
        query['action'] = action
    query.update(params)
    base_endpoint = server.rstrip('/') + '/player_api.php'
    print(f"[STREAMBOX] Consultando API: {action or 'autenticacao'}", flush=True)
    try:
        # Alguns provedores retornam HTTP 404 ao receber credenciais via GET,
        # mas aceitam os mesmos parametros no corpo de uma requisicao POST.
        if server in _XTREAM_POST_SERVERS:
            response = fetch(base_endpoint, post_data=urlencode(query).encode('utf-8'))
        else:
            try:
                response = fetch(base_endpoint + '?' + urlencode(query))
            except ValueError as exc:
                if 'HTTP 404:' not in str(exc):
                    raise
                print('[STREAMBOX] GET retornou HTTP 404; tentando POST.', flush=True)
                response = fetch(base_endpoint, post_data=urlencode(query).encode('utf-8'))
                _XTREAM_POST_SERVERS.add(server)
        return json.loads(response)
    except (ValueError, UnicodeError) as exc:
        if isinstance(exc, ValueError) and ('HTTP ' in str(exc) or 'servidor' in str(exc) or 'conectar' in str(exc)):
            raise
        raise ValueError('A API não retornou JSON válido.') from None


def validate_server(server, username, password):
    p = urlparse(server)
    if p.scheme not in ('http', 'https') or not p.hostname or p.username or p.password or p.query or p.fragment or p.path not in ('', '/'):
        raise ValueError('Use somente a URL base do servidor (e porta, se necessário).')
    if not username or not password:
        raise ValueError('Informe usuário e senha.')



def xtream_from_m3u_url(url):
    """Detecta URL Xtream /get.php e retorna (servidor, usuario, senha).

    Retorna None para playlists M3U tradicionais. Nunca registra credenciais.
    """
    parts = urlparse(url)
    if parts.scheme not in ('http', 'https') or not parts.hostname:
        return None
    if parts.path.rstrip('/').lower() != '/get.php':
        return None
    query = parse_qs(parts.query, keep_blank_values=True)
    username = (query.get('username') or [''])[0]
    password = (query.get('password') or [''])[0]
    if not username or not password:
        return None
    # Preserva porta explicita e hostname, sem colocar credenciais na URL base.
    if parts.username or parts.password or parts.fragment:
        return None
    server = f'{parts.scheme}://{parts.netloc}'
    validate_server(server, username, password)
    return server, username, password


def safe_ext(value, default='mp4'):
    value = str(value or '').lower().lstrip('.')
    return value if re.fullmatch(r'[a-z0-9]{1,6}', value) else default


def stream_url(server, username, password, kind, stream_id, ext):
    path = {'TV': 'live', 'Filmes': 'movie', 'Séries': 'series'}[kind]
    return f"{server.rstrip('/')}/{path}/{quote(username, safe='')}/{quote(password, safe='')}/{quote(str(stream_id), safe='')}.{safe_ext(ext, 'ts' if kind == 'TV' else 'mp4')}"


def catalog(server, username, password, *, cancelled=None):
    def check_cancelled():
        if cancelled and cancelled():
            raise InterruptedError('Consulta cancelada.')

    check_cancelled()
    validate_server(server, username, password)
    auth = xtream_json(server, username, password)
    check_cancelled()
    if not isinstance(auth, dict) or str((auth.get('user_info') or {}).get('auth')) != '1':
        raise ValueError('A API não confirmou a autenticação.')
    result = []
    for kind, cat_action, data_action in (
        ('TV', 'get_live_categories', 'get_live_streams'),
        ('Filmes', 'get_vod_categories', 'get_vod_streams'),
        ('Séries', 'get_series_categories', 'get_series')):
        try:
            check_cancelled()
            cats = xtream_json(server, username, password, cat_action)
            check_cancelled()
            streams = xtream_json(server, username, password, data_action)
            check_cancelled()
        except InterruptedError:
            raise
        except Exception as exc:
            print(f'[STREAMBOX] Falha em {kind}: {safe_public_error(exc)}', flush=True)
            continue
        if not isinstance(cats, list) or not isinstance(streams, list):
            raise ValueError(f'A API não retornou {kind} no formato esperado.')
        names = {str(c.get('category_id')): str(c.get('category_name') or 'Sem categoria') for c in cats if isinstance(c, dict)}
        for item in streams:
            if not isinstance(item, dict):
                continue
            sid = str(item.get('series_id' if kind == 'Séries' else 'stream_id', ''))
            if not sid.isdigit():
                continue
            ext = 'ts' if kind == 'TV' else safe_ext(item.get('container_extension'), 'mp4')
            url = '' if kind == 'Séries' else stream_url(server, username, password, kind, sid, ext)
            result.append(Entry(str(item.get('name') or f'{kind} {sid}'), url,
                names.get(str(item.get('category_id')), 'Sem categoria'),
                str(item.get('cover' if kind == 'Séries' else 'stream_icon' if kind == 'TV' else 'stream_icon') or ''), kind, sid, ext))
    return result


