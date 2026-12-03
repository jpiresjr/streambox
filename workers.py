"""Tarefas de rede executadas fora da interface gráfica."""
import time

from PySide6.QtCore import QThread, Signal

from playlist import parse_m3u
from program_data import epg_programs
from provider import catalog, fetch, safe_public_error, xtream_json


class MetadataLoader(QThread):
    loaded = Signal(object)
    failed = Signal(str)

    def __init__(self, credentials, kind, stream_id, parent=None):
        super().__init__(parent)
        self.credentials = credentials
        self.kind = kind
        self.stream_id = stream_id

    def run(self):
        try:
            action = 'get_vod_info' if self.kind == 'Filmes' else 'get_series_info'
            data = xtream_json(*self.credentials, action, **({'vod_id': self.stream_id} if self.kind == 'Filmes' else {'series_id': self.stream_id}))
            if not self.isInterruptionRequested():
                self.loaded.emit(data if isinstance(data, dict) else {})
        except Exception:
            if not self.isInterruptionRequested():
                self.failed.emit('Não foi possível consultar os detalhes deste título.')


class Loader(QThread):
    loaded = Signal(object)
    failed = Signal(str)
    def __init__(self, mode, args):
        super().__init__()
        self.mode, self.args = mode, args
    def run(self):
        try:
            if self.mode == 'xtream':
                result = catalog(*self.args, cancelled=self.isInterruptionRequested)
            elif self.mode == 'episodes':
                result = xtream_json(*self.args[:3], 'get_series_info', series_id=self.args[3])
            else:
                content = fetch(self.args[0], 'application/x-mpegURL, text/plain, */*').decode('utf-8-sig', errors='replace')
                if not content.lstrip().startswith('#EXTM3U'):
                    raise ValueError('O servidor não retornou uma lista M3U válida.')
                result = parse_m3u(content)
            if not self.isInterruptionRequested():
                self.loaded.emit(result)
        except Exception as exc:
            # Não mostrar URLs com credenciais em erros.
            if not self.isInterruptionRequested():
                self.failed.emit(safe_public_error(exc))


class EpgLoader(QThread):
    loaded = Signal(str, object)
    def __init__(self, credentials, stream_id):
        super().__init__()
        self.credentials = credentials
        self.stream_id = str(stream_id)

    def run(self):
        try:
            data = xtream_json(*self.credentials, 'get_short_epg', stream_id=self.stream_id, limit=60)
            if not self.isInterruptionRequested():
                self.loaded.emit(self.stream_id, epg_programs(data))
        except Exception:
            # EPG é opcional; uma falha nunca deve impedir a reprodução.
            if not self.isInterruptionRequested():
                self.loaded.emit(self.stream_id, [])


class MultiEpgLoader(QThread):
    received = Signal(str, object)
    def __init__(self, credentials, entries, cache):
        super().__init__()
        self.credentials = credentials
        self.entries = list(entries)
        self.cache = dict(cache)

    def run(self):
        for entry in self.entries:
            if self.isInterruptionRequested():
                break
            sid = str(entry.stream_id)
            cached = self.cache.get(sid)
            if cached and time.time() - cached[0] < 300:
                self.received.emit(sid, cached[1])
                continue
            try:
                payload = xtream_json(*self.credentials, 'get_short_epg', stream_id=sid, limit=60)
                programs = epg_programs(payload)
            except Exception:
                programs = []
            if not self.isInterruptionRequested():
                self.received.emit(sid, programs)


