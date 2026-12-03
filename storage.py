"""Leitura e gravação dos dados locais do Streambox."""
import json
import os
import re
import tempfile

DEFAULT_PROFILE_ID = '0' * 32


def atomic_private_json(path, data):
    """Grava JSON em arquivo privado e substitui o anterior apenas ao concluir."""
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    descriptor, temp_name = tempfile.mkstemp(prefix='.' + path.name + '-', dir=str(path.parent))
    try:
        with os.fdopen(descriptor, 'w', encoding='utf-8') as stream:
            json.dump(data, stream, ensure_ascii=False, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temp_name, 0o600)
        os.replace(temp_name, path)
    finally:
        if os.path.exists(temp_name):
            os.unlink(temp_name)


def read_profiles(app_dir):
    try:
        data = json.loads((app_dir / 'profiles.json').read_text(encoding='utf-8'))
        profiles = [p for p in data.get('profiles', []) if isinstance(p, dict)
                    and re.fullmatch(r'[a-f0-9]{32}', str(p.get('id', '')))
                    and str(p.get('name', '')).strip()]
        if profiles:
            active = data.get('active')
            if active not in {p['id'] for p in profiles}:
                active = profiles[0]['id']
            return profiles, active
    except (OSError, ValueError, TypeError, AttributeError):
        pass
    return [{'id': DEFAULT_PROFILE_ID, 'name': 'Meu perfil'}], DEFAULT_PROFILE_ID


def profile_file(app_dir, profile_id, filename):
    # O perfil padrão continua utilizando os arquivos anteriores aos perfis.
    if profile_id == DEFAULT_PROFILE_ID:
        return app_dir / filename
    return app_dir / 'profiles' / profile_id / filename


def read_favorites(path):
    try:
        return set(json.loads(path.read_text(encoding='utf-8')))
    except (OSError, ValueError, TypeError):
        return set()


def read_history(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return [str(x) for x in data][:100] if isinstance(data, list) else []
    except (OSError, ValueError, TypeError):
        return []


def read_dict(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError, TypeError):
        return {}


def read_sources(path):
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
        sources = data.get('sources', [])
        sources = [x for x in sources if isinstance(x, dict) and x.get('id') and x.get('kind') in ('xtream', 'm3u', 'file')]
        return sources, data.get('active')
    except (OSError, ValueError, TypeError, AttributeError):
        return [], None
