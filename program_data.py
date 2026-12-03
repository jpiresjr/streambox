"""Normalização de informações de títulos e guias de programação."""
import base64
import re


def metadata_summary(data):
    """Normaliza informações opcionais retornadas pela API Xtream."""
    info = data.get('info', {}) if isinstance(data, dict) else {}
    if not isinstance(info, dict):
        info = {}
    movie = data.get('movie_data', {}) if isinstance(data, dict) else {}
    if not isinstance(movie, dict):
        movie = {}
    def value(*keys):
        for key in keys:
            v = info.get(key) or movie.get(key)
            if isinstance(v, (str, int, float)) and str(v).strip():
                return str(v).strip()
        return ''
    fields = [
        ('Título original', value('o_name', 'original_name')),
        ('Lançamento', value('releasedate', 'releaseDate', 'year')),
        ('Gênero', value('genre')),
        ('Avaliação', value('rating', 'rating_5based')),
        ('Duração', value('duration')),
        ('Direção', value('director')),
        ('Elenco', value('cast', 'actors')),
        ('País', value('country')),
    ]
    synopsis = value('plot', 'description', 'overview')
    return [(name, text) for name, text in fields if text], synopsis


def decode_epg_text(value):
    """Xtream short_epg normalmente codifica título/descrição em base64."""
    if not isinstance(value, str):
        return ''
    if not value:
        return ''
    try:
        # Evita interpretar texto comum como base64.
        if len(value) % 4 == 0 and re.fullmatch(r'[A-Za-z0-9+/]+={0,2}', value):
            decoded = base64.b64decode(value, validate=True).decode('utf-8')
            if decoded.isprintable():
                return decoded.strip()
    except (ValueError, UnicodeError):
        pass
    return value.strip()


def epg_programs(payload):
    """Normaliza respostas de get_short_epg, sem presumir fuso horário do provedor."""
    if not isinstance(payload, dict):
        return []
    listings = payload.get('epg_listings') or []
    if not isinstance(listings, list):
        return []
    result = []
    for row in listings[:120]:
        if not isinstance(row, dict):
            continue
        title = decode_epg_text(row.get('title')) or 'Programa sem título'
        desc = decode_epg_text(row.get('description'))
        try:
            start = int(row.get('start_timestamp'))
            end = int(row.get('stop_timestamp'))
            if end <= start:
                continue
        except (ValueError, TypeError):
            continue
        result.append({'title': title, 'description': desc, 'start': start, 'end': end})
    return sorted(result, key=lambda item: item['start'])


def epg_equivalence_key(name):
    """Conservador: remove somente sufixos técnicos de qualidade e resolução."""
    name = re.sub(r"\b(?:UHD|FHD|HD|SD|H265|HEVC|4K|1080P|720P)\b", " ", name.upper())
    name = re.sub(r"\s+", " ", name).strip(' -_|')
    return name


