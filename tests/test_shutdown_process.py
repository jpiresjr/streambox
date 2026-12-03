"""Exercita o fechamento até a saída do processo com uma consulta simulada."""
import importlib.util
import os
import subprocess
import sys
import unittest


@unittest.skipUnless(importlib.util.find_spec('PySide6') and importlib.util.find_spec('vlc')
                     and importlib.util.find_spec('keyring'), 'Dependências gráficas não instaladas')
class ShutdownProcessTests(unittest.TestCase):
    def test_fecha_durante_consulta_e_finaliza_processo(self):
        script = '''
import time
from unittest.mock import MagicMock, patch
from PySide6.QtCore import QTimer
import main
from interface.window import Window
profile = {'id': '0' * 32, 'name': 'Teste'}
class TestWindow(Window):
    def __init__(self):
        super().__init__()
        self.start_loader('xtream', ('https://example.com', 'u', 'p'), lambda _: None)
        QTimer.singleShot(30, self.close)
with patch('interface.window.vlc.Instance', return_value=MagicMock()), \\
     patch.object(Window, 'startup_profile_selection'), \\
     patch.object(Window, 'read_preferences', return_value={}), \\
     patch.object(Window, 'read_profiles', return_value=([profile], profile['id'])), \\
     patch.object(Window, 'read_history', return_value=[]), \\
     patch.object(Window, 'read_favorites', return_value=set()), \\
     patch.object(Window, 'read_playback_positions', return_value={}), \\
     patch.object(Window, 'read_sources', return_value=([], None)), \\
     patch('workers.catalog', side_effect=lambda *a, **k: (time.sleep(.3) or [])), \\
     patch.object(main, 'Window', TestWindow):
    raise SystemExit(main.main())
'''
        env = os.environ.copy()
        env['QT_QPA_PLATFORM'] = 'offscreen'
        result = subprocess.run([sys.executable, '-X', 'faulthandler', '-c', script],
                                env=env, capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == '__main__':
    unittest.main()
