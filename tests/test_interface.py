"""Verifica a criação da janela sem abrir uma tela ou conectar ao VLC."""
import importlib.util
import os
import unittest
from unittest.mock import MagicMock, patch


@unittest.skipUnless(importlib.util.find_spec('PySide6') and importlib.util.find_spec('vlc')
                     and importlib.util.find_spec('keyring'), 'Dependências gráficas não instaladas')
class InterfaceTests(unittest.TestCase):
    def test_criacao_da_janela(self):
        os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
        from PySide6.QtWidgets import QApplication
        from interface.window import Window

        app = QApplication.instance() or QApplication([])
        default_profile = {'id': '0' * 32, 'name': 'Meu perfil'}
        with patch('interface.window.vlc.Instance', return_value=MagicMock()), \
             patch('interface.window.QTimer.singleShot'), \
             patch.object(Window, 'read_preferences', return_value={}), \
             patch.object(Window, 'read_profiles', return_value=([default_profile], default_profile['id'])), \
             patch.object(Window, 'read_history', return_value=[]), \
             patch.object(Window, 'read_favorites', return_value=set()), \
             patch.object(Window, 'read_playback_positions', return_value={}), \
             patch.object(Window, 'read_sources', return_value=([], None)):
            window = Window()
            self.assertEqual(window.profile_avatar(default_profile), '🎬')
            self.assertEqual(window.windowTitle(), 'STREAMBOX • v0.7.51')
            window.deleteLater()
            app.processEvents()

    def test_fechamento_aguarda_sem_bloquear_e_interrompe_tarefa(self):
        import threading
        import time
        from PySide6.QtCore import QThread
        from PySide6.QtWidgets import QApplication
        from interface.window import Window

        app = QApplication.instance() or QApplication([])
        started, release = threading.Event(), threading.Event()

        class SlowWorker(QThread):
            def run(self):
                started.set()
                release.wait(3)

        profile = {'id': '0' * 32, 'name': 'Meu perfil'}
        with patch('interface.window.vlc.Instance', return_value=MagicMock()), \
             patch('interface.window.QTimer.singleShot'), \
             patch.object(Window, 'read_preferences', return_value={}), \
             patch.object(Window, 'read_profiles', return_value=([profile], profile['id'])), \
             patch.object(Window, 'read_history', return_value=[]), \
             patch.object(Window, 'read_favorites', return_value=set()), \
             patch.object(Window, 'read_playback_positions', return_value={}), \
             patch.object(Window, 'read_sources', return_value=([], None)):
            window = Window()
            worker = SlowWorker()
            window.worker = worker
            worker.start()
            self.assertTrue(started.wait(1))
            try:
                before = time.monotonic()
                self.assertFalse(window.close())
                self.assertLess(time.monotonic() - before, 1)
                self.assertTrue(worker.isInterruptionRequested())
                self.assertFalse(window.isEnabled())
            finally:
                release.set()
                worker.wait(3000)
            self.assertTrue(window.close())
            app.processEvents()


if __name__ == '__main__':
    unittest.main()
