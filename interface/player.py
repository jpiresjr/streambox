"""Operações da janela: player."""
from PySide6.QtCore import QTimer
from interface.config import APP_DIR
from interface.config import PREFERENCES_FILE
from interface.fullscreen import VideoFullscreen
from storage import atomic_private_json
import vlc


class PlayerMixin:
    def play_url(self, url, title):
        self.playing_episode = None
        self.next_episode_countdown = None
        self.next_episode_cancelled = False
        if self.player_panel_closed:
            self.reopen_player_panel()
        self.save_current_position(force=True)
        self.player.stop()
        self._playback_generation = getattr(self, '_playback_generation', 0) + 1
        generation = self._playback_generation
        self.paused_by_navigation = False
        current_page = 'series' if self.pages.currentWidget() is self.series_page else 'catalog'
        current_entry = self.current_series if current_page == 'series' else self.selected_entry()
        self.playback_context = {
            'section': 'Séries' if current_page == 'series' else self.section,
            'page': current_page,
            'title': title,
            'entry_key': self.entry_key(current_entry) if current_entry else None,
            'catalog_section': self.section,
        }
        self.now_playing_nav.setToolTip('Voltar para: ' + title)
        self.now_playing_nav.show()
        media = self.instance.media_new(url)
        buffer_ms = {'Baixo (300 ms)': 300, 'Equilibrado (1000 ms)': 1000,
                     'Alto (3000 ms)': 3000, 'Máximo (5000 ms)': 5000}.get(
                         self.preferences.get('player_buffer', 'Equilibrado (1000 ms)'), 1000)
        # Canais ao vivo precisam de mais margem para oscilações da rede.
        # Identificar pelo tipo do item, inclusive em Início/Favoritos, sem
        # alterar o buffer de filmes e episódios sob demanda.
        is_live = bool(current_entry and getattr(current_entry, 'kind', None) == 'TV')
        if not is_live and current_page != 'series' and self.section == 'TV':
            is_live = True
        if is_live:
            buffer_ms = max(buffer_ms, 1500)
        media.add_option(f':network-caching={buffer_ms}')
        media.add_option(f':live-caching={buffer_ms}')
        agent = str(self.preferences.get('player_user_agent', '')).strip()
        if agent:
            media.add_option(':http-user-agent=' + agent.replace('\r', '').replace('\n', ''))
        self.player.set_media(media)
        self.player.set_xwindow(int(self.video.winId()))
        self.player.play()
        position_key = self.playback_context.get('entry_key')
        if position_key and current_page == 'series':
            position_key += '::' + title
        saved_position = self.playback_positions.get(position_key, {}) if position_key else {}
        resume_ms = int(saved_position.get('time', 0)) if isinstance(saved_position, dict) else 0
        if resume_ms > 5000:
            # Espera o demuxer do VLC preparar a mídia; não interfere em outro vídeo.
            expected_media = media
            def resume_when_ready(attempt=0):
                if generation != self._playback_generation or self.player.get_media() is None or self.playback_context is None or self.playback_context.get('title') != title:
                    return
                length = self.player.get_length()
                if length > 0:
                    if resume_ms < length - 15000:
                        self.player.set_time(resume_ms)
                elif attempt < 8:
                    QTimer.singleShot(500, lambda: resume_when_ready(attempt + 1))
            QTimer.singleShot(800, resume_when_ready)
        self.now.setText('▶ ' + title)
        self.update_episode_actions()
        self.statusBar().showMessage('Abrindo transmissão...')
        if self.preferences.get('player_start_fullscreen', False) and self.fullscreen_window is None:
            QTimer.singleShot(350, self.fullscreen)

    def update_progress(self):
        try:
            length = self.player.get_length()
            current = self.player.get_time()
            self.inline_back.setEnabled(length > 0)
            self.inline_forward.setEnabled(length > 0)
            self.inline_play.setPlaying(bool(self.player.is_playing()))
            self.tick_next_episode(length, current)
            self.save_current_position()
            if length > 0:
                self.seek.setEnabled(True)
                if not self.seek.isSliderDown():
                    self.seek.setValue(max(0, min(1000, int(current * 1000 / length))))
                self.elapsed.setText(self.format_time(current))
                self.duration.setText(self.format_time(length))
            else:
                self.seek.setEnabled(False)
                self.elapsed.setText(self.format_time(max(0, current)))
                self.duration.setText('--:--')
        except Exception:
            pass

    @staticmethod
    def format_time(milliseconds):
        seconds = max(0, milliseconds // 1000)
        hours, remainder = divmod(seconds, 3600)
        minutes, seconds = divmod(remainder, 60)
        return f'{hours:02}:{minutes:02}:{seconds:02}' if hours else f'{minutes:02}:{seconds:02}'

    def seek_playback(self, position):
        """Permite voltar na linha do tempo mesmo após o VLC encerrar a mídia."""
        position = max(0.0, min(0.995, float(position)))
        if self.player.get_media() is None:
            return
        if self.player.get_state() == vlc.State.Ended:
            # Reabrir a mesma mídia reinicializa o demuxer; set_position sozinho
            # não funciona no estado Ended do libVLC.
            media = self.player.get_media()
            self.next_episode_countdown = None
            self.next_episode_cancelled = True  # evita avançar durante o reinício
            self.player.stop()
            self.player.set_media(media)
            self.player.set_xwindow(int(self.video.winId()))
            self.player.play()
            def apply_seek(attempt=0):
                if self.player.get_state() in (vlc.State.Playing, vlc.State.Paused):
                    self.player.set_position(position)
                    self.next_episode_cancelled = False
                    self.update_episode_actions()
                elif attempt < 16:
                    QTimer.singleShot(250, lambda: apply_seek(attempt + 1))
                else:
                    self.next_episode_cancelled = False
            QTimer.singleShot(250, apply_seek)
        elif self.player.get_length() > 0:
            self.player.set_position(position)
            if self.next_episode_countdown is not None:
                self.next_episode_countdown = None
                self.update_episode_actions()

    def seek_to_position(self):
        self.seek_playback(self.seek.value() / 1000.0)

    def jump_playback(self, delta):
        length = self.player.get_length()
        if length > 0:
            current = max(0, self.player.get_time())
            self.player.set_time(max(0, min(length, current + delta)))

    def jump_duration_ms(self):
        return int(self.preferences.get('player_jump_seconds', 10)) * 1000

    def change_player_volume(self, value):
        self.player.audio_set_volume(value)
        if self.fullscreen_window is not None and self.fullscreen_window.volume.value() != value:
            self.fullscreen_window.volume.blockSignals(True)
            self.fullscreen_window.volume.setValue(value)
            self.fullscreen_window.volume.blockSignals(False)
        if self.volume.value() != value:
            self.volume.blockSignals(True)
            self.volume.setValue(value)
            self.volume.blockSignals(False)
        if self.preferences.get('player_remember_volume', True):
            self.preferences['player_volume'] = value
            APP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
            atomic_private_json(PREFERENCES_FILE, self.preferences)

    def wheelEvent(self, event):
        if self.preferences.get('player_wheel_volume', False) and self.player.get_media():
            change = 5 if event.angleDelta().y() > 0 else -5
            self.change_player_volume(max(0, min(100, self.player.audio_get_volume() + change)))
            event.accept()
            return
        super().wheelEvent(event)

    def pause(self): self.player.pause()

    def stop(self):
        self.save_current_position(force=True)
        self.player.stop()
        self.playing_episode = None
        self.next_episode_countdown = None
        self.update_episode_actions()
        self.playback_context = None
        self.paused_by_navigation = False
        self.now_playing_nav.hide()
        self.statusBar().showMessage('Reprodução parada.')

    def close_player_panel(self):
        """Fecha o painel interno, libera o catálogo e encerra a mídia."""
        if self.fullscreen_window is not None:
            self.fullscreen_window.close()
        self.stop()
        self.player_panel_closed = True
        self.player_column.hide()
        self.reopen_player_button.show()
        self.statusBar().showMessage('Player fechado. Clique em Mostrar player para reabrir.')

    def reopen_player_panel(self):
        """Reabre o painel vazio; um novo título pode ser iniciado normalmente."""
        self.player_panel_closed = False
        self.player_column.show()
        self.reopen_player_button.hide()
        if self.fullscreen_window is None and self.video.parentWidget() is self.player_column:
            self.player.set_xwindow(int(self.video.winId()))

    def fullscreen(self):
        if self.fullscreen_window is not None:
            self.fullscreen_window.close()
            return
        self.fullscreen_window = VideoFullscreen(self)
        self.video_layout.removeWidget(self.video)
        self.video.setParent(self.fullscreen_window)
        self.video.setMinimumSize(0, 0)
        self.fullscreen_window.layout_box.insertWidget(0, self.video, 1)
        self.video.show()
        # A janela independente evita que o gerenciador de janelas do Ubuntu
        # mantenha o diálogo dentro da janela principal.
        screen = self.screen()
        if screen is not None:
            self.fullscreen_window.setGeometry(screen.geometry())
        self.fullscreen_window.showFullScreen()
        self.update_episode_actions()
        self.fullscreen_window.raise_()
        self.fullscreen_window.activateWindow()
        self.player.set_xwindow(int(self.video.winId()))
        QTimer.singleShot(180, lambda dialog=self.fullscreen_window:
                          dialog.show_overlay() if dialog is self.fullscreen_window and dialog.isVisible() else None)

    def restore_video(self):
        if self.fullscreen_window is None:
            return
        dialog = self.fullscreen_window
        dialog.layout_box.removeWidget(self.video)
        self.video.setParent(self.video_parent)
        self.video.setMinimumSize(160, 120)
        self.video_layout.insertWidget(0, self.video, 1)
        self.video.show()
        self.fullscreen_window = None
        self.player.set_xwindow(int(self.video.winId()))

    def eventFilter(self, watched, event):
        if watched is self.video and event.type() == event.Type.MouseButtonDblClick:
            self.fullscreen()
            return True
        return super().eventFilter(watched, event)

    def toggle_favorite(self):
        e = self.selected_entry()
        if not e: return
        key = self.entry_key(e)
        if key in self.favorites: self.favorites.remove(key)
        else: self.favorites.add(key)
        self.save_favorites(); self.home_dirty = True; self.refresh()

