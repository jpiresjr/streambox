"""Modelos e leitura de playlists M3U, independentes da interface."""

import hashlib
import re
from dataclasses import dataclass, field
from urllib.parse import urlparse

MAX_M3U_LINE = 16384
MAX_M3U_ENTRIES = 100000


@dataclass
class Entry:
    name: str
    url: str
    group: str = 'Sem categoria'
    logo: str = ''
    kind: str = 'TV'
    stream_id: str = ''
    extension: str = 'mp4'
    episodes: list = field(default_factory=list)


def classify_m3u(name, group, url, tvg_id=''):
    """Classifica pelo endpoint, sem confundir gênero/categoria com tipo de mídia.

    Em listas Xtream, 'Filmes & Séries' pode ser uma categoria de canais
    lineares. Por isso group-title nunca promove um stream a VOD sozinho.
    """
    parsed = urlparse(url)
    path = parsed.path.casefold()
    segments = [part for part in path.split('/') if part]

    # Caminhos explícitos têm prioridade absoluta sobre títulos e categorias.
    if any(part in ('live', 'tv') for part in segments):
        return 'TV'
    if any(part in ('series', 'serie') for part in segments):
        return 'Séries'
    if any(part in ('movie', 'movies', 'vod', 'film') for part in segments):
        return 'Filmes'

    # Programação contínua, inclusive canais sem extensão ou tvg-id.
    if re.search(r'\[\s*24\s*h\s*\]|\b24\s*h(?:oras)?\b', name, re.I):
        return 'TV'
    if tvg_id.strip():
        return 'TV'

    # Um episódio com padrão inequívoco pode ser identificado sem /series/.
    if re.search(r'\bS\d{1,2}\s*E\d{1,3}\b|\b\d{1,2}x\d{2,3}\b', name, re.I):
        return 'Séries'

    # Sem evidência de VOD, preferimos TV. Extensão .mp4 sozinha não basta:
    # alguns canais lineares também usam esse contêiner.
    return 'TV'


EPISODE_PATTERN = re.compile(r"(?i)\bS(?P<season>\d{1,2})\s*[-._ ]*E(?P<episode>\d{1,3})\b|\b(?P<season2>\d{1,2})x(?P<episode2>\d{1,3})\b")


def episode_parts(name):
    match = EPISODE_PATTERN.search(name)
    if not match:
        return None
    title = name[:match.start()].strip(' -._[]()')
    if not title:
        return None
    return title, int(match.group('season') or match.group('season2')), int(match.group('episode') or match.group('episode2'))


def group_m3u_series(entries):
    """Agrupa episódios uma vez, durante a importação (fora da thread da UI)."""
    grouped = {}
    output = []
    for entry in entries:
        if entry.kind != 'Séries' or not entry.url:
            output.append(entry)
            continue
        parts = episode_parts(entry.name)
        if not parts:
            output.append(entry)
            continue
        title, season, episode = parts
        key = (title.casefold(), entry.group.casefold())
        series = grouped.get(key)
        if series is None:
            series = Entry(title, '', entry.group, entry.logo, 'Séries',
                           'm3u:' + hashlib.sha256(('|'.join(key)).encode()).hexdigest())
            grouped[key] = series
            output.append(series)
        if not series.logo and entry.logo:
            series.logo = entry.logo
        series.episodes.append((season, episode, entry))
    for series in grouped.values():
        series.episodes.sort(key=lambda item: (item[0], item[1]))
    return output


def parse_m3u(content):
    entries, pending = [], None
    for raw in content.lstrip('\ufeff').splitlines():
        if len(raw) > MAX_M3U_LINE:
            raise ValueError('Lista M3U excedeu os limites de segurança.')
        line = raw.strip()
        if line.startswith('#EXTINF:'):
            attrs = dict(re.findall(r'([\w-]+)\s*=\s*"([^"]*)"', line))
            name = line.split(',', 1)[1].strip() if ',' in line else attrs.get('tvg-name', 'Sem nome')
            pending = (name, attrs.get('group-title', '') or 'Sem categoria',
                       attrs.get('tvg-logo', ''), attrs.get('tvg-id', ''))
        elif line.startswith('#EXTGRP:') and pending:
            name, _, logo, tvg_id = pending
            pending = (name, line.partition(':')[2].strip() or 'Sem categoria', logo, tvg_id)
        elif line and not line.startswith('#'):
            # Remote playlists must not instruct the player to read local files.
            if urlparse(line).scheme.lower() not in ('http', 'https', 'rtsp', 'rtmp', 'udp', 'rtp'):
                pending = None
                continue
            name, group, logo, tvg_id = pending or (line, 'Sem categoria', '', '')
            entries.append(Entry(name, line, group, logo, classify_m3u(name, group, line, tvg_id)))
            if len(entries) > MAX_M3U_ENTRIES:
                raise ValueError('Lista M3U excedeu os limites de segurança.')
            pending = None
    return group_m3u_series(entries)


