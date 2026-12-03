"""Janela principal do Streambox."""
from PySide6.QtCore import QTimer
from PySide6.QtCore import QThread
from shiboken6 import isValid
from interface.guide import MultiEpgDialog
from PySide6.QtCore import Qt
from PySide6.QtNetwork import QNetworkAccessManager
from PySide6.QtWidgets import QAbstractItemView
from PySide6.QtWidgets import QComboBox
from PySide6.QtWidgets import QFrame
from PySide6.QtWidgets import QHBoxLayout
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QLineEdit
from PySide6.QtWidgets import QListWidget
from PySide6.QtWidgets import QMainWindow
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QScrollArea
from PySide6.QtWidgets import QSlider
from PySide6.QtWidgets import QSplitter
from PySide6.QtWidgets import QStackedWidget
from PySide6.QtWidgets import QVBoxLayout
from PySide6.QtWidgets import QWidget
from collections import OrderedDict
from collections import deque
from interface.catalog import CatalogMixin
from interface.player import PlayerMixin
from interface.profile import ProfileMixin
from interface.series import SeriesMixin
from interface.sources import SourcesMixin
from widgets import CompactPlayerButton
from widgets import HeroFrame
from widgets import SeekTenButton
import vlc


class Window(ProfileMixin, CatalogMixin, SeriesMixin, PlayerMixin, SourcesMixin, QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('STREAMBOX • v0.7.51')
        self.resize(1380, 820)
        self.entries, self.visible_entries = [], []
        self.section_entries = {}
        self.category_groups = {}
        self.poster_icons = OrderedDict()
        self.cover_icons = OrderedDict()
        self.search_index = {}
        self.home_dirty = True
        self.section, self.category = 'Início', 'Todas'
        self.active_entry = None
        self.playback_context = None
        self.paused_by_navigation = False
        self.playing_episode = None  # (series, season, number, url)
        self.next_episode_countdown = None
        self.next_episode_cancelled = False
        self.next_episode_last_tick = 0.0
        self.catalog_batch_size = 30
        self.catalog_loaded = 0
        self.catalog_loading = False
        self.player_panel_closed = False
        self.preferences = self.read_preferences()
        self.profiles, self.active_profile_id = self.read_profiles()
        self.profile_name = self.active_profile()['name']
        self.history = self.read_history()
        self.favorites = self.read_favorites()
        self.playback_positions = self.read_playback_positions()
        self._last_progress_save = 0.0
        self.xtream = None
        self.saved_sources, self.active_source_id = self.read_sources()
        self.worker = None
        self.epg_cache = {}
        self.epg_worker = None
        self.epg_pending = None
        self.epg_requested_id = None
        self.instance = vlc.Instance('--no-video-title-show')
        self.player = self.instance.media_player_new()
        self.player.audio_set_volume(int(self.preferences.get('player_volume', 80)))
        self.net = QNetworkAccessManager(self)
        self.pending_covers = {}
        self.cover_queue = deque()
        self.cover_timer = QTimer(self)
        self.cover_timer.setInterval(140)
        self.cover_timer.timeout.connect(self.process_cover_queue)
        self.cover_generation = 0
        self.build_ui()
        # A conexão só começa depois da escolha do perfil.
        QTimer.singleShot(0, self.startup_profile_selection)
        QTimer.singleShot(0, lambda: self.switch_section(self.preferences.get('startup_section', 'Início')) if self.preferences.get('startup_section', 'Início') != 'Início' else None)
        self.setStyleSheet("""
            QWidget {background:#101014; color:#f4f4f6; font-size:14px;}
            QPushButton {background:#25252c; border:0; border-radius:8px; padding:11px 14px; text-align:left;}
            QPushButton:hover {background:#3b3b46;}
            QPushButton#primary {background:#e50914; color:white; font-weight:800;}
            QPushButton#nav {background:transparent; font-size:16px; padding:13px;}
            QPushButton#nav:hover {background:#282830;}
            QLineEdit, QComboBox {background:#222228; border:1px solid #383840; border-radius:8px; padding:9px;}
            QListWidget {background:#16161b; border:0; border-radius:9px; padding:7px; outline:0;}
            QListWidget::item {border-radius:7px; padding:6px;}
            QListWidget::item:selected {background:#8d1521;}
            QLabel#heading {font-size:29px; font-weight:800;}
            QLabel#subheading {color:#a8a8b0;}
            QLabel#heroTitle {font-size:34px; font-weight:900; color:white;}
            QLabel#rowTitle {font-size:21px; font-weight:800;}
            QFrame#hero {background:#27202a; border-radius:14px;}
            QLabel#heroInfo {font-size:15px; color:#dedee3; background:transparent;}
            QLabel#heroTitle {background:transparent;}
            QLabel#rowTitle {padding:4px 0; background:transparent;}
            QPushButton#heroSecondary {background:#f1f1f4; color:#18181c;
                font-weight:800; padding:12px 20px; border-radius:8px;}
            QPushButton#heroSecondary:hover {background:#cfcfd5;}
            QFrame#video {background:#000; border-radius:9px;}
            QScrollArea {border:0; background:transparent;}
            QFrame#playerControls {background:#19191f; border-radius:10px;}
            QPushButton#playerButton {background:#292932; border:1px solid #3b3b45;
                border-radius:8px; padding:9px 12px; text-align:center; font-weight:600;}
            QPushButton#playerButton:hover {background:#a8192a; border-color:#c3293c;}
            QSlider::groove:horizontal {height:5px; background:#353540; border-radius:2px;}
            QSlider::sub-page:horizontal {background:#e50914; border-radius:2px;}
            QSlider::handle:horizontal {background:#eeeeef; width:12px; height:12px;
                margin:-4px 0; border-radius:6px;}
        """)

    def build_ui(self):
        root = QWidget(); self.setCentralWidget(root)
        outer = QHBoxLayout(root); outer.setContentsMargins(16, 16, 16, 16); outer.setSpacing(18)
        sidebar = QVBoxLayout(); sidebar.setSpacing(8)
        brand = QLabel('▶ STREAMBOX')
        brand.setStyleSheet('font-size:23px; font-weight:900; color:#e50914; padding:12px 0 24px;')
        sidebar.addWidget(brand)
        self.profile_button = QPushButton(self.profile_avatar(self.active_profile()) + '  ' + self.profile_name)
        self.profile_button.setToolTip('Trocar perfil de usuário')
        self.profile_button.clicked.connect(self.choose_profile)
        sidebar.addWidget(self.profile_button)
        for name, icon in [('Início','⌂'), ('TV','▣'), ('Filmes','▤'), ('Séries','▦'), ('Favoritos','★'), ('Minha Conta','♙'), ('Personalização','⚙'), ('Reprodutor de Vídeo','▷')]:
            b = QPushButton(f'{icon}   {name}'); b.setObjectName('nav')
            b.clicked.connect(lambda _=False, n=name: self.switch_section(n))
            sidebar.addWidget(b)
        self.now_playing_nav = QPushButton('▶   Assistindo agora')
        self.now_playing_nav.setObjectName('nowPlayingNav')
        self.now_playing_nav.setStyleSheet('QPushButton#nowPlayingNav {background:#35191f; color:#fff; border:1px solid #b41b2d; border-radius:8px; font-weight:800; padding:12px 9px; text-align:left;} QPushButton#nowPlayingNav:hover {background:#6b1b2a;}')
        self.now_playing_nav.setToolTip('Voltar ao conteúdo que estava assistindo')
        self.now_playing_nav.clicked.connect(self.return_to_now_playing)
        self.now_playing_nav.hide()
        sidebar.addWidget(self.now_playing_nav)
        sidebar.addSpacing(24)
        for label, callback, primary in [('＋ Login Xtream', self.open_xtream, True),
                                         ('＋ URL M3U', self.open_url, False),
                                         ('＋ Arquivo M3U', self.open_file, False)]:
            b = QPushButton(label); b.setObjectName('primary' if primary else '')
            b.clicked.connect(callback); sidebar.addWidget(b)
        sidebar.addStretch()
        side = QWidget(); side.setFixedWidth(190); side.setLayout(sidebar); outer.addWidget(side)

        content = QVBoxLayout(); content.setSpacing(12)
        top = QHBoxLayout()
        self.heading = QLabel('Início'); self.heading.setObjectName('heading'); top.addWidget(self.heading)
        top.addStretch()
        self.search = QLineEdit(); self.search.setPlaceholderText('Buscar filmes, séries e canais...')
        self.search.setFixedWidth(330)
        self.search_timer = QTimer(self)
        self.search_timer.setSingleShot(True)
        self.search_timer.setInterval(220)
        self.search_timer.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda _text: self.search_timer.start())
        top.addWidget(self.search); content.addLayout(top)
        self.subtitle = QLabel('Seu cinema, suas séries e sua TV em um só lugar')
        self.subtitle.setObjectName('subheading'); content.addWidget(self.subtitle)

        self.pages = QStackedWidget()
        self.home_scroll = QScrollArea(); self.home_scroll.setWidgetResizable(True)
        self.home_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.home_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.home_root = QWidget(); self.home_layout = QVBoxLayout(self.home_root)
        self.home_layout.setContentsMargins(4, 4, 12, 10); self.home_layout.setSpacing(22)
        self.hero = HeroFrame(); self.hero.setObjectName('hero')
        hero_layout = QVBoxLayout(self.hero); hero_layout.setContentsMargins(36, 28, 36, 28)
        self.hero_title = QLabel('Bem-vindo ao STREAMBOX'); self.hero_title.setObjectName('heroTitle')
        self.hero_title.setWordWrap(True); hero_layout.addWidget(self.hero_title)
        self.hero_info = QLabel('Entre com sua fonte Xtream ou importe uma playlist M3U.')
        self.hero_info.setObjectName('heroInfo')
        self.hero_info.setWordWrap(True); hero_layout.addWidget(self.hero_info)
        hero_layout.addStretch()
        hero_layout.addSpacing(12)
        hero_buttons = QHBoxLayout()
        self.hero_play = QPushButton('▶  Assistir agora'); self.hero_play.setObjectName('primary')
        self.hero_play.clicked.connect(self.play_hero); hero_buttons.addWidget(self.hero_play)
        self.hero_details = QPushButton('ⓘ  Mais informações')
        self.hero_details.setObjectName('heroSecondary')
        self.hero_details.clicked.connect(lambda: self.show_details(self.featured_entry))
        hero_buttons.addWidget(self.hero_details)
        hero_buttons.addStretch(); hero_layout.addLayout(hero_buttons)
        self.home_layout.addWidget(self.hero)
        self.home_rows = QWidget(); self.home_rows_layout = QVBoxLayout(self.home_rows)
        self.home_rows_layout.setContentsMargins(0, 0, 0, 0); self.home_rows_layout.setSpacing(18)
        self.home_layout.addWidget(self.home_rows)
        self.home_layout.addStretch()
        self.home_scroll.setWidget(self.home_root); self.pages.addWidget(self.home_scroll)

        splitter = QSplitter(Qt.Orientation.Horizontal)
        library = QWidget(); library_layout = QVBoxLayout(library)
        library_layout.setContentsMargins(0, 0, 0, 0)
        category_row = QHBoxLayout()
        category_label = QLabel('Categoria')
        category_label.setStyleSheet('font-weight:700; color:#bdbdc6;')
        category_row.addWidget(category_label)
        self.categories = QComboBox()
        self.categories.setMinimumHeight(38)
        self.categories.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.categories.setMinimumContentsLength(22)
        self.categories.currentIndexChanged.connect(self.select_category)
        category_row.addWidget(self.categories, 1)
        library_layout.addLayout(category_row)
        self.epg_panel = QFrame()
        self.epg_panel.setStyleSheet('QFrame {background:#1a1a22; border:1px solid #353540; border-radius:9px;} QLabel {border:0; background:transparent;}')
        epg_layout = QVBoxLayout(self.epg_panel)
        epg_layout.setContentsMargins(12, 8, 12, 8)
        epg_layout.setSpacing(5)
        epg_title_row = QHBoxLayout()
        self.epg_heading = QLabel('📺 Guia de programação')
        self.epg_heading.setStyleSheet('font-weight:800; color:#f4f4f6;')
        epg_title_row.addWidget(self.epg_heading)
        epg_title_row.addStretch()
        epg_title_row.addWidget(QLabel('Ajuste EPG:'))
        self.epg_offset = QComboBox()
        self.epg_offset.setToolTip('Corrige horários deslocados pelo provedor. Não altera o relógio do Ubuntu.')
        self.epg_offset.setMinimumWidth(125)
        for half_hours in range(-24, 25):
            minutes = half_hours * 30
            label = 'Sem ajuste' if minutes == 0 else f'{"+" if minutes > 0 else "−"}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}'
            self.epg_offset.addItem(label, minutes)
        selected_offset = int(self.preferences.get('epg_offset_minutes', 0))
        idx = self.epg_offset.findData(selected_offset)
        self.epg_offset.setCurrentIndex(idx if idx >= 0 else self.epg_offset.findData(0))
        self.epg_offset.currentIndexChanged.connect(self.change_epg_offset)
        epg_title_row.addWidget(self.epg_offset)
        self.epg_refresh = QPushButton('↻ Atualizar EPG')
        self.epg_refresh.setToolTip('Consultar novamente a programação deste canal')
        self.epg_refresh.clicked.connect(lambda: self.request_selected_epg(force=True))
        epg_title_row.addWidget(self.epg_refresh)
        epg_layout.addLayout(epg_title_row)
        self.epg_now = QLabel('Selecione um canal para consultar a programação.')
        self.epg_now.setWordWrap(True)
        self.epg_now.setStyleSheet('font-weight:600; color:#e8e8ed;')
        epg_layout.addWidget(self.epg_now)
        self.epg_next = QLabel('')
        self.epg_next.setWordWrap(True)
        self.epg_next.setStyleSheet('color:#b5b5c2;')
        epg_layout.addWidget(self.epg_next)
        self.epg_expand = QPushButton('▾  Ver grade completa')
        self.epg_expand.setCheckable(True)
        self.epg_expand.setToolTip('Mostrar programas anteriores, atual e próximos disponíveis no EPG')
        self.epg_expand.toggled.connect(self.toggle_epg_guide)
        self.epg_multi = QPushButton('▦  Programação de vários canais')
        self.epg_multi.clicked.connect(self.open_multi_epg)
        epg_layout.addWidget(self.epg_multi)
        epg_layout.addWidget(self.epg_expand)
        self.epg_guide = QListWidget()
        self.epg_guide.setMinimumHeight(180)
        self.epg_guide.setMaximumHeight(260)
        self.epg_guide.setAlternatingRowColors(True)
        self.epg_guide.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.epg_guide.setStyleSheet('QListWidget {background:#13131a; border:1px solid #353540; border-radius:6px; color:#e9e9ef;} QListWidget::item {padding:7px 9px;} QListWidget::item:alternate {background:#202029;}')
        self.epg_guide.hide()
        epg_layout.addWidget(self.epg_guide)
        self.epg_panel.hide()
        library_layout.addWidget(self.epg_panel)
        self.cards = QListWidget(); self.configure_cards(self.cards)
        self.cards.itemClicked.connect(self.show_selected)
        self.cards.currentItemChanged.connect(self.on_catalog_selection_changed)
        self.cards.itemDoubleClicked.connect(self.play_selected)
        self.cards.verticalScrollBar().valueChanged.connect(self.check_catalog_scroll)
        library_layout.addWidget(self.cards, 1)
        self.reopen_player_button = QPushButton('▶  Mostrar player')
        self.reopen_player_button.setToolTip('Reabrir o painel de reprodução')
        self.reopen_player_button.clicked.connect(self.reopen_player_panel)
        self.reopen_player_button.hide()
        library_layout.addWidget(self.reopen_player_button)
        details_button = QPushButton('ⓘ  Ver detalhes do título')
        details_button.clicked.connect(lambda: self.show_details(self.selected_entry()))
        library_layout.addWidget(details_button)
        fav = QPushButton('☆  Adicionar / remover favorito')
        fav.clicked.connect(self.toggle_favorite); library_layout.addWidget(fav)
        splitter.addWidget(library)
        player_col = QWidget(); player_layout = QVBoxLayout(player_col)
        player_layout.setContentsMargins(0, 0, 0, 0)
        player_header = QHBoxLayout()
        player_header.addStretch()
        self.close_player_button = QPushButton('✕  Fechar player')
        self.close_player_button.setToolTip('Parar a reprodução e fechar o painel do player')
        self.close_player_button.clicked.connect(self.close_player_panel)
        player_header.addWidget(self.close_player_button)
        player_layout.addLayout(player_header)
        self.video = QFrame(); self.video.setObjectName('video'); self.video.setMinimumSize(160, 120)
        self.video.installEventFilter(self)
        player_layout.addWidget(self.video, 1)
        self.video_layout = player_layout
        self.video_parent = player_col
        self.fullscreen_window = None
        self.back_to_episodes = QPushButton('←  Voltar aos episódios')
        self.back_to_episodes.clicked.connect(self.return_to_series_episodes)
        self.back_to_episodes.hide()
        player_layout.addWidget(self.back_to_episodes)
        self.now = QLabel('Selecione um conteúdo para começar.')
        self.now.setWordWrap(True)
        self.player_controls = QFrame()
        self.player_controls.setObjectName('playerControls')
        self.player_controls.setStyleSheet('''
            QFrame#playerControls {background:#17181f; border:1px solid #30323c; border-radius:12px;}
            QFrame#playerControls QLabel {background:transparent; color:#d4d6e0; border:0;}
            QFrame#playerControls QSlider::groove:horizontal {height:4px; background:#444650; border-radius:2px;}
            QFrame#playerControls QSlider::sub-page:horizontal {background:#e50914; border-radius:2px;}
            QFrame#playerControls QSlider::handle:horizontal {background:#fff; width:11px;
                margin:-5px 0; border-radius:6px;}
        ''')
        player_controls_layout = QVBoxLayout(self.player_controls)
        player_controls_layout.setContentsMargins(12, 9, 12, 9)
        player_controls_layout.setSpacing(7)
        self.now.setObjectName('inlineNowPlaying')
        self.now.setStyleSheet('font-size:12px; font-weight:700; color:#f1f1f5;')
        self.now.setMaximumHeight(35)
        player_controls_layout.addWidget(self.now)
        timeline = QHBoxLayout()
        timeline.setSpacing(10)
        self.elapsed = QLabel('00:00')
        self.elapsed.setMinimumWidth(40)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setRange(0, 1000)
        self.seek.setEnabled(False)
        self.seek.sliderReleased.connect(self.seek_to_position)
        self.duration = QLabel('--:--')
        self.duration.setMinimumWidth(40)
        self.duration.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        timeline.addWidget(self.elapsed)
        timeline.addWidget(self.seek, 1)
        timeline.addWidget(self.duration)
        player_controls_layout.addLayout(timeline)
        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        self.inline_play = CompactPlayerButton('pause')
        self.inline_play.setToolTip('Reproduzir / pausar')
        self.inline_play.clicked.connect(self.pause)
        self.inline_back = SeekTenButton(-1, seconds_getter=lambda: self.jump_duration_ms() // 1000)
        self.inline_back.setFixedSize(38, 38)
        self.inline_back.setToolTip('Retroceder (duração configurável)')
        self.inline_back.clicked.connect(lambda: self.jump_playback(-self.jump_duration_ms()))
        self.inline_forward = SeekTenButton(1, seconds_getter=lambda: self.jump_duration_ms() // 1000)
        self.inline_forward.setFixedSize(38, 38)
        self.inline_forward.setToolTip('Avançar (duração configurável)')
        self.inline_forward.clicked.connect(lambda: self.jump_playback(self.jump_duration_ms()))
        self.inline_stop = CompactPlayerButton('stop')
        self.inline_stop.setToolTip('Parar')
        self.inline_stop.clicked.connect(self.stop)
        self.inline_fullscreen = CompactPlayerButton('fullscreen')
        self.inline_fullscreen.setToolTip('Tela cheia')
        self.inline_fullscreen.clicked.connect(self.fullscreen)
        for button in (self.inline_play, self.inline_back, self.inline_forward, self.inline_stop):
            buttons.addWidget(button)
        buttons.addStretch(1)
        volume_label = QLabel('♫')
        volume_label.setStyleSheet('font-size:16px; color:#c9cbd4;')
        buttons.addWidget(volume_label)
        self.volume = QSlider(Qt.Orientation.Horizontal)
        # Estilo local do player compacto (não depende do overlay de tela cheia).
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
        self.seek.setStyleSheet(inline_slider_style)
        self.seek.setFixedHeight(20)
        self.volume.setStyleSheet(inline_slider_style)
        self.volume.setFixedHeight(20)
        self.volume.setFixedWidth(88)
        self.volume.setRange(0, 100)
        self.volume.setValue(int(self.preferences.get('player_volume', 80)))
        self.volume.valueChanged.connect(self.change_player_volume)
        buttons.addWidget(self.volume)
        buttons.addSpacing(3)
        buttons.addWidget(self.inline_fullscreen)
        player_controls_layout.addLayout(buttons)
        player_layout.addWidget(self.player_controls)
        # Navegação de episódios disponível também no player compacto.
        self.episode_actions = QWidget()
        episode_row = QHBoxLayout(self.episode_actions)
        episode_row.setContentsMargins(0, 2, 0, 2)
        self.episode_previous = QPushButton('⏮ Episódio anterior')
        self.episode_previous.clicked.connect(lambda: self.play_adjacent_episode(-1))
        self.episode_next = QPushButton('Próximo episódio ⏭')
        self.episode_next.clicked.connect(lambda: self.play_adjacent_episode(1))
        self.episode_countdown_label = QLabel('')
        self.episode_countdown_label.setStyleSheet('color:#f0f0f5; font-weight:700;')
        self.episode_watch_now = QPushButton('▶ Assistir agora')
        self.episode_watch_now.setObjectName('primary')
        self.episode_watch_now.clicked.connect(lambda: self.play_adjacent_episode(1))
        self.episode_cancel = QPushButton('Cancelar')
        self.episode_cancel.clicked.connect(self.cancel_next_episode)
        for widget in (self.episode_previous, self.episode_next, self.episode_countdown_label,
                       self.episode_watch_now, self.episode_cancel):
            episode_row.addWidget(widget)
        episode_row.addStretch(1)
        player_layout.addWidget(self.episode_actions)
        self.episode_actions.hide()
        self.progress_timer = QTimer(self)
        self.progress_timer.setInterval(500)
        self.progress_timer.timeout.connect(self.update_progress)
        self.progress_timer.start()
        self.main_splitter = splitter
        self.player_column = player_col
        splitter.addWidget(player_col)
        splitter.setChildrenCollapsible(True)
        library.setMinimumWidth(0)
        player_col.setMinimumWidth(0)
        splitter.setHandleWidth(8)
        splitter.setSizes([650, 570]); self.pages.addWidget(splitter)
        self.build_series_page()
        self.build_account_page()
        self.refresh_profile_ui()
        self.build_preferences_page()
        self.build_video_settings_page()
        content.addWidget(self.pages, 1)
        container = QWidget(); container.setLayout(content); outer.addWidget(container, 1)
        self.statusBar().showMessage('Adicione uma fonte Xtream ou uma playlist M3U.')
        self.refresh()

    def closeEvent(self, event):
        if not getattr(self, '_closing', False):
            self._closing = True
            self.epg_pending = None
            self.progress_timer.stop()
            self.search_timer.stop()
            self.cover_timer.stop()
            self.cover_queue.clear()
            for reply in list(self.pending_covers):
                if isValid(reply):
                    reply.abort()
            self.save_current_position(force=True)
            if self.fullscreen_window is not None:
                self.fullscreen_window.close()
            for dialog in self.findChildren(MultiEpgDialog):
                dialog.close()
            workers = [self.worker, self.epg_worker, *self.findChildren(QThread)]
            self._shutdown_workers = list({id(w): w for w in workers
                                           if w is not None and isValid(w) and w.isRunning()}.values())
            for worker in self._shutdown_workers:
                worker.requestInterruption()

        self._shutdown_workers = [worker for worker in self._shutdown_workers
                                  if isValid(worker) and worker.isRunning()]
        if self._shutdown_workers:
            event.ignore()
            self.setEnabled(False)
            self.statusBar().showMessage('Aguardando a consulta atual terminar para fechar…')
            if not getattr(self, '_shutdown_scheduled', False):
                self._shutdown_scheduled = True
                QTimer.singleShot(100, self._retry_close)
            return
        self.player.stop(); self.player.release(); self.instance.release()
        super().closeEvent(event)

    def _retry_close(self):
        self._shutdown_scheduled = False
        self.close()
