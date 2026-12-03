"""Janela de reprodução em tela cheia."""
from PySide6.QtCore import QEasingCurve
from PySide6.QtCore import QPropertyAnimation
from PySide6.QtCore import QTimer
from PySide6.QtCore import Qt
from PySide6.QtGui import QCursor
from PySide6.QtGui import QKeySequence
from PySide6.QtGui import QShortcut
from PySide6.QtWidgets import QDialog
from PySide6.QtWidgets import QHBoxLayout
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QSlider
from PySide6.QtWidgets import QVBoxLayout
from widgets import CinemaOverlay
from widgets import SeekTenButton
import time


class VideoFullscreen(QDialog):
    """Player em tela cheia com controles flutuantes sobre a imagem VLC."""
    def __init__(self, owner):
        super().__init__(None)
        self.owner = owner
        self.setWindowTitle('STREAMBOX • Tela cheia')
        self.setWindowFlags(Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.setStyleSheet('background:#000; color:#fff;')
        self.layout_box = QVBoxLayout(self)
        self.layout_box.setContentsMargins(0, 0, 0, 0)
        self.layout_box.setSpacing(0)

        # Janela de controles separada: permanece acima da superfície nativa VLC/X11.
        self.controls = CinemaOverlay(self, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                                      Qt.WindowType.WindowStaysOnTopHint)
        self.controls.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.controls.setObjectName('fullscreenOverlay')
        self.controls.setStyleSheet('''
            QWidget#fullscreenOverlay {background:transparent; color:white;}
            QLabel {background:transparent; color:#f8f8f8; font-size:12px;}
            QPushButton {background:rgba(255,255,255,17); border:1px solid rgba(255,255,255,45);
                         border-radius:23px; color:white; min-width:44px; min-height:44px;
                         font-size:19px; font-weight:700;}
            QPushButton:hover {background:rgba(229,9,20,225); border-color:rgba(255,255,255,95);}
            QPushButton:disabled {color:rgba(255,255,255,65); background:rgba(255,255,255,8); border-color:rgba(255,255,255,20);}
            QSlider::groove:horizontal {height:4px; background:rgba(255,255,255,90); border-radius:2px;}
            QSlider::sub-page:horizontal {background:#e50914; border-radius:2px;}
            QSlider::handle:horizontal {background:white; width:12px; margin:-5px 0; border-radius:6px;}
        ''')
        panel = QVBoxLayout(self.controls)
        panel.setContentsMargins(26, 8, 26, 9)
        panel.setSpacing(7)
        self.title_label = QLabel('STREAMBOX')
        self.title_label.setStyleSheet('font-size:20px; font-weight:800; color:white;')
        panel.addWidget(self.title_label)
        progress = QHBoxLayout()
        progress.setSpacing(14)
        self.time_label = QLabel('00:00')

        inline_slider_style = """
            QSlider {background:transparent; border:0; min-height:20px; max-height:20px;}
            QSlider::groove:horizontal {height:4px; background:#454752; border:0; border-radius:2px;}
            QSlider::sub-page:horizontal {background:#e50914; border:0; border-radius:2px;}
            QSlider::add-page:horizontal {background:#454752; border:0; border-radius:2px;}
            QSlider::handle:horizontal {background:#ffffff; border:2px solid #f4f4f7;
                width:10px; height:10px; margin:-5px 0; border-radius:7px;}
            QSlider::handle:horizontal:hover {background:#ffffff; border:2px solid #e50914;}
            QSlider::handle:horizontal:disabled {background:#a2a3ad; border:2px solid #a2a3ad;}
        """
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setStyleSheet(inline_slider_style)
        self.seek.setFixedHeight(20)
        self.seek.setRange(0, 1000)
        self.seek.sliderReleased.connect(self.seek_to_position)
        self.duration_label = QLabel('--:--')
        progress.addWidget(self.time_label)
        progress.addWidget(self.seek, 1)
        progress.addWidget(self.duration_label)
        panel.addLayout(progress)
        buttons = QHBoxLayout()
        buttons.setSpacing(12)
        self.play_button = QPushButton('Ⅱ')
        self.play_button.setToolTip('Reproduzir / pausar (Espaço)')
        self.play_button.clicked.connect(owner.pause)
        buttons.addWidget(self.play_button)
        self.back_button = SeekTenButton(-1, seconds_getter=lambda: self.owner.jump_duration_ms() // 1000)
        self.back_button.setToolTip('Retroceder (duração configurável; seta esquerda)')
        self.back_button.clicked.connect(lambda: self.jump(-self.owner.jump_duration_ms()))
        buttons.addWidget(self.back_button)
        self.forward_button = SeekTenButton(1, seconds_getter=lambda: self.owner.jump_duration_ms() // 1000)
        self.forward_button.setToolTip('Avançar (duração configurável; seta direita)')
        self.forward_button.clicked.connect(lambda: self.jump(self.owner.jump_duration_ms()))
        buttons.addWidget(self.forward_button)
        stop_button = QPushButton('■')
        stop_button.setToolTip('Parar')
        stop_button.clicked.connect(owner.stop)
        buttons.addWidget(stop_button)
        # Navegação compacta: ícones separados dos saltos de 5/10/15 segundos.
        self.episode_previous = QPushButton('⏮')
        self.episode_previous.setToolTip('Episódio anterior')
        self.episode_previous.setAccessibleName('Episódio anterior')
        self.episode_previous.clicked.connect(lambda: owner.play_adjacent_episode(-1))
        self.episode_next = QPushButton('⏭')
        self.episode_next.setToolTip('Próximo episódio')
        self.episode_next.setAccessibleName('Próximo episódio')
        self.episode_next.clicked.connect(lambda: owner.play_adjacent_episode(1))
        episode_nav_style = '''
            QPushButton {background:rgba(37,38,47,235); color:white; border:1px solid #555562;
                border-radius:20px; font-size:19px; font-weight:700; padding:0;}
            QPushButton:hover {background:#e50914; border-color:#e50914;}
            QPushButton:disabled {color:#686875; background:rgba(26,26,32,180); border-color:#34343e;}
        '''
        for nav_button in (self.episode_previous, self.episode_next):
            nav_button.setFixedSize(42, 42)
            nav_button.setStyleSheet(episode_nav_style)
        self.episode_countdown_label = QLabel('')
        self.episode_watch_now = QPushButton('▶ Assistir agora')
        self.episode_watch_now.clicked.connect(lambda: owner.play_adjacent_episode(1))
        self.episode_cancel = QPushButton('Cancelar')
        self.episode_cancel.clicked.connect(owner.cancel_next_episode)
        for widget in (self.episode_previous, self.episode_next, self.episode_countdown_label,
                       self.episode_watch_now, self.episode_cancel):
            buttons.addWidget(widget)
            widget.hide()
        buttons.addStretch(1)
        self.volume_icon = QLabel('♪')
        self.volume_icon.setStyleSheet('font-size:19px; font-weight:bold;')
        buttons.addWidget(self.volume_icon)
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setFixedWidth(115)
        self.volume.setValue(max(0, owner.player.audio_get_volume()))
        self.volume.valueChanged.connect(owner.change_player_volume)
        buttons.addWidget(self.volume)
        exit_button = QPushButton('⛶')
        exit_button.setToolTip('Sair da tela cheia (Esc)')
        exit_button.clicked.connect(self.close)
        buttons.addWidget(exit_button)
        panel.addLayout(buttons)
        # Painel independente dos controles inferiores, sobre a imagem nativa do VLC.
        self.next_panel = CinemaOverlay(self, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                                        Qt.WindowType.WindowStaysOnTopHint)
        self.next_panel.setObjectName('nextEpisodePanel')
        self.next_panel.setStyleSheet("""
            QWidget#nextEpisodePanel {background:#19191f; border:1px solid #555562; border-radius:14px;}
            QLabel {color:white; background:transparent; border:none;}
            QPushButton {color:white; background:#e50914; border:0; border-radius:7px;
                         font-weight:700; padding:10px 14px; min-height:20px;}
            QPushButton#cancelNext {background:#34343e;}
        """)
        next_layout = QVBoxLayout(self.next_panel)
        next_layout.setContentsMargins(20, 15, 20, 16)
        next_layout.setSpacing(9)
        self.next_title = QLabel('A SEGUIR')
        self.next_title.setStyleSheet('color:#ff4b55; font-size:12px; font-weight:800;')
        self.next_count = QLabel('Próximo episódio em 10 segundos')
        self.next_count.setStyleSheet('font-size:19px; font-weight:800;')
        next_layout.addWidget(self.next_title)
        next_layout.addWidget(self.next_count)
        next_buttons = QHBoxLayout()
        next_watch = QPushButton('▶ Assistir agora')
        next_watch.clicked.connect(lambda: owner.play_adjacent_episode(1))
        next_cancel = QPushButton('Cancelar')
        next_cancel.setObjectName('cancelNext')
        next_cancel.clicked.connect(owner.cancel_next_episode)
        next_buttons.addWidget(next_watch, 1)
        next_buttons.addWidget(next_cancel)
        next_layout.addLayout(next_buttons)
        self.next_panel.setFixedSize(390, 158)
        self.next_panel.hide()
        self.controls.setFixedHeight(160)
        self.fade = QPropertyAnimation(self.controls, b'windowOpacity', self)
        self.fade.setDuration(200)
        self.fade.setEasingCurve(QEasingCurve.Type.InOutQuad)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_controls)
        self.timer.start(500)
        self.update_controls()
        self.owner.update_episode_actions()
        self.last_mouse_pos = QCursor.pos()
        self.last_mouse_activity = time.monotonic()
        self.mouse_timer = QTimer(self)
        self.mouse_timer.setInterval(120)
        self.mouse_timer.timeout.connect(self.track_mouse)
        self.mouse_timer.start()
        self.escape = QShortcut(QKeySequence('Escape'), self)
        self.escape.activated.connect(self.close)
        self.space = QShortcut(QKeySequence('Space'), self)
        self.space.activated.connect(owner.pause)
        self.left = QShortcut(QKeySequence('Left'), self)
        self.left.activated.connect(lambda: self.jump(-self.owner.jump_duration_ms()))
        self.right = QShortcut(QKeySequence('Right'), self)
        self.right.activated.connect(lambda: self.jump(self.owner.jump_duration_ms()))

    def show_overlay(self):
        self.position_overlay()
        self.controls.setWindowOpacity(1.0)
        self.controls.show()
        self.controls.raise_()
        if self.next_panel.isVisible():
            self.next_panel.raise_()

    def position_next_panel(self):
        if not self.isVisible():
            return
        origin = self.mapToGlobal(self.rect().topLeft())
        x = origin.x() + max(12, self.width() - self.next_panel.width() - 35)
        y = origin.y() + max(12, self.height() - self.next_panel.height() - 185)
        self.next_panel.move(x, y)

    def position_overlay(self):
        if not self.isVisible():
            return
        # Coordenadas globais reais: janelas Tool podem ter geometria própria.
        origin = self.mapToGlobal(self.rect().topLeft())
        self.controls.setGeometry(origin.x(), origin.y() + self.height() - self.controls.height(),
                                  self.width(), self.controls.height())
        self.position_next_panel()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.position_overlay()

    def track_mouse(self):
        position = QCursor.pos()
        now = time.monotonic()
        if position != self.last_mouse_pos and self.owner.preferences.get('player_mouse_controls', True):
            self.last_mouse_pos = position
            self.last_mouse_activity = now
            if not self.controls.isVisible():
                self.show_overlay()
        if (self.controls.isVisible() and now - self.last_mouse_activity > float(self.owner.preferences.get('player_controls_seconds', 3))
                and not self.seek.isSliderDown() and not self.volume.isSliderDown()):
            self.controls.hide()

    def update_controls(self):
        length = self.owner.player.get_length()
        current = max(0, self.owner.player.get_time())
        self.time_label.setText(self.owner.format_time(current))
        self.duration_label.setText(self.owner.format_time(length) if length > 0 else 'AO VIVO')
        self.seek.setEnabled(length > 0)
        self.back_button.setEnabled(length > 0)
        self.forward_button.setEnabled(length > 0)
        if length > 0 and not self.seek.isSliderDown():
            self.seek.setValue(max(0, min(1000, int(current * 1000 / length))))
        self.play_button.setText('▶' if not self.owner.player.is_playing() else 'Ⅱ')
        # play_url atualiza `now` para filmes, canais e episódios da API.
        title = self.owner.now.text().removeprefix('▶ ').strip()
        self.title_label.setText(title or 'STREAMBOX')

    def seek_to_position(self):
        self.owner.seek_playback(self.seek.value() / 1000.0)

    def jump(self, delta):
        if self.owner.player.get_length() > 0:
            self.owner.player.set_time(max(0, min(self.owner.player.get_length(),
                                                  self.owner.player.get_time() + delta)))

    def closeEvent(self, event):
        self.timer.stop()
        self.mouse_timer.stop()
        self.controls.hide()
        self.controls.close()
        self.next_panel.hide()
        self.next_panel.close()
        self.owner.restore_video()
        super().closeEvent(event)

