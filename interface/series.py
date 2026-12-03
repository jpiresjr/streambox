"""Operações da janela: series."""
from PySide6.QtCore import QRect
from PySide6.QtCore import QSize
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtGui import QIcon
from PySide6.QtGui import QLinearGradient
from PySide6.QtGui import QPainter
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QComboBox
from PySide6.QtWidgets import QFrame
from PySide6.QtWidgets import QHBoxLayout
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QListWidget
from PySide6.QtWidgets import QListWidgetItem
from PySide6.QtWidgets import QMessageBox
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QScrollArea
from PySide6.QtWidgets import QSplitter
from PySide6.QtWidgets import QVBoxLayout
from PySide6.QtWidgets import QWidget
from interface.config import CACHE_DIR
from program_data import metadata_summary
from provider import stream_url
from widgets import EpisodeCardDelegate
from widgets import readable_input_dialog
import hashlib
import re
import time
import vlc


class SeriesMixin:
    def build_series_page(self):
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(16, 10, 16, 12)
        layout.setSpacing(10)
        back = QPushButton('←  Voltar ao catálogo de séries')
        back.setFixedWidth(245)
        back.setStyleSheet('QPushButton {background:#24242c; border:1px solid #383840; border-radius:8px; font-weight:600;} QPushButton:hover {background:#393942;}')
        back.clicked.connect(self.close_series_page)
        layout.addWidget(back)
        # Cabeçalho editorial compacto, com informações reais do catálogo.
        header_panel = QFrame()
        header_panel.setObjectName('seriesHeaderPanel')
        header_panel.setStyleSheet('QFrame#seriesHeaderPanel {background-color:#19191f; border:1px solid #303039; border-radius:14px;} QLabel {background:transparent; border:none;}')
        header = QHBoxLayout(header_panel)
        header.setContentsMargins(18, 14, 20, 14)
        header.setSpacing(20)
        self.series_poster = QLabel()
        self.series_poster.setFixedSize(126, 172)
        self.series_poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.series_poster.setStyleSheet('background:#262630; border:0; border-radius:9px; color:#e50914; font-weight:800;')
        header.addWidget(self.series_poster)
        meta = QVBoxLayout()
        meta.setSpacing(7)
        self.series_kicker = QLabel('SÉRIE  •  STREAMBOX')
        self.series_kicker.setStyleSheet('background:transparent; border:0; font-size:11px; font-weight:800; color:#ef3546; letter-spacing:1px;')
        meta.addWidget(self.series_kicker)
        self.series_title = QLabel()
        self.series_title.setWordWrap(True)
        self.series_title.setStyleSheet('background:transparent; border:0; font-size:27px; font-weight:800; color:#ffffff;')
        meta.addWidget(self.series_title)
        self.series_stats = QLabel('Preparando temporadas e episódios...')
        self.series_stats.setStyleSheet('background:transparent; border:0; color:#f2f2f5; font-size:13px; font-weight:700;')
        meta.addWidget(self.series_stats)
        self.series_info = QLabel()
        self.series_info.setWordWrap(True)
        self.series_info.setStyleSheet('background:transparent; border:0; color:#aeb0bd; font-size:13px;')
        meta.addWidget(self.series_info)
        meta.addStretch()
        header.addLayout(meta, 1)
        layout.addWidget(header_panel)
        seasons = QHBoxLayout()
        self.series_season = QComboBox()
        self.series_season.setMinimumWidth(180)
        self.series_season.currentIndexChanged.connect(self.refresh_series_episodes)
        seasons.addWidget(self.series_season)
        seasons.addStretch()
        self.series_season.hide()
        # O combo continua como estado interno; apenas os botões de temporada ficam visíveis.
        season_label = QLabel('TEMPORADAS')
        season_label.setStyleSheet('font-size:12px; font-weight:800; letter-spacing:1px; color:#b6b6c0;')
        layout.addWidget(season_label)
        season_scroll = QScrollArea()
        season_scroll.setWidgetResizable(True)
        season_scroll.setFixedHeight(50)
        season_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        season_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        season_scroll.setStyleSheet('QScrollArea {background:transparent; border:0;} QScrollBar:horizontal {height:5px; background:transparent;} QScrollBar::handle:horizontal {background:#454550; border-radius:2px; min-width:36px;} QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {width:0; border:0;}')
        season_host = QWidget()
        self.season_buttons = QHBoxLayout(season_host)
        self.season_buttons.setContentsMargins(0, 0, 0, 0)
        self.season_buttons.setSpacing(8)
        self.season_buttons.addStretch()
        season_host.setMinimumWidth(0)
        season_scroll.setWidget(season_host)
        layout.addWidget(season_scroll)
        self.series_count = QLabel('Episódios')
        self.series_count.setStyleSheet('font-size:18px; font-weight:800; padding:3px 0;')
        layout.addWidget(self.series_count)
        self.series_cards = QListWidget()
        self.series_cards.setViewMode(QListWidget.ViewMode.IconMode)
        self.series_cards.setResizeMode(QListWidget.ResizeMode.Adjust)
        self.series_cards.setMovement(QListWidget.Movement.Static)
        self.series_cards.setWrapping(True)
        self.series_cards.setSpacing(10)
        self.series_cards.setIconSize(QSize(208, 111))
        self.series_cards.setGridSize(QSize(230, 178))
        self.series_cards.setWordWrap(True)
        self.series_cards.setUniformItemSizes(True)
        self.series_cards.setItemDelegate(EpisodeCardDelegate(self.series_cards))
        self.series_cards.setMouseTracking(True)
        self.series_cards.itemClicked.connect(self.play_series_card)
        self.series_cards.setStyleSheet('QListWidget { background:#15151c; border:0; border-radius:12px; padding:8px; outline:0; } QListWidget::item {background:transparent; border:0; padding:0;}')
        # A lista de episódios e o player compartilham a mesma página.
        self.series_splitter = QSplitter(Qt.Orientation.Horizontal)
        self.series_splitter.setChildrenCollapsible(True)
        self.series_splitter.setHandleWidth(8)
        self.series_splitter.addWidget(self.series_cards)
        layout.addWidget(self.series_splitter, 1)
        self.pages.addWidget(page)
        self.series_page = page
        self.current_series = None
        self.current_series_episodes = {}

    def attach_player_to_series(self):
        if self.player_column.parentWidget() is not self.series_splitter:
            self.series_splitter.addWidget(self.player_column)
            self.series_splitter.setSizes([750, 650])
            self.video.show()
            if self.fullscreen_window is None:
                self.player.set_xwindow(int(self.video.winId()))

    def restore_player_column(self):
        if self.player_column.parentWidget() is not self.main_splitter:
            self.main_splitter.addWidget(self.player_column)
            self.main_splitter.setSizes([650, 570])
            self.video.show()
            if self.fullscreen_window is None:
                self.player.set_xwindow(int(self.video.winId()))

    def close_series_page(self):
        self.back_to_episodes.hide()
        self.restore_player_column()
        self.section = 'Séries'
        self.heading.setText('Séries')
        self.pages.setCurrentIndex(1)
        self.refresh()
        self.cards.viewport().update()

    def return_to_series_episodes(self):
        if self.current_series is None:
            self.close_series_page()
            return
        self.back_to_episodes.hide()
        self.attach_player_to_series()
        self.pages.setCurrentWidget(self.series_page)
        self.heading.setText('Detalhes da série')
        self.subtitle.setText(self.current_series.name)

    def open_series_page(self, series):
        self.back_to_episodes.hide()
        self.attach_player_to_series()
        self.current_series = series
        self.current_series_episodes = {}
        self.series_title.setText(series.name)
        self.series_kicker.setText('SÉRIE  •  ' + (series.group or 'CATÁLOGO').upper())
        self.series_stats.setText('Carregando temporadas e episódios...')
        self.series_info.setText('Selecione uma temporada e escolha um episódio para assistir.')
        self.series_poster.clear()
        self.series_poster.setText('▶ STREAMBOX')
        if series.logo:
            key = hashlib.sha256(series.logo.encode()).hexdigest()
            pix = QPixmap(str(CACHE_DIR / (key + '.img')))
            if not pix.isNull():
                self.series_poster.setPixmap(pix.scaled(self.series_poster.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                      Qt.TransformationMode.SmoothTransformation))
        self.pages.setCurrentWidget(self.series_page)
        self.heading.setText('Detalhes da série')
        self.subtitle.setText(series.name)
        self.series_cards.clear()
        self.series_season.blockSignals(True)
        self.series_season.clear()
        self.series_season.blockSignals(False)
        if series.episodes:
            for season, number, entry in series.episodes:
                self.current_series_episodes.setdefault(int(season), []).append((int(number), entry.url, entry.name, entry.logo))
            self.populate_series_seasons()
        elif self.xtream:
            self.series_count.setText('Carregando episódios...')
            self.start_loader('episodes', (*self.xtream, series.stream_id),
                              lambda data: self.load_xtream_series_episodes(series, data))
        else:
            self.series_count.setText('Conecte-se à fonte Xtream para carregar episódios.')

    def load_xtream_series_episodes(self, series, data):
        if self.current_series is not series:
            return
        fields, plot = metadata_summary(data)
        summary = '\n'.join(f'{label}: {value}' for label, value in fields)
        self.series_info.setText((summary + ('\n\nSinopse\n' + plot if plot else '')).strip() or
                                 'Selecione uma temporada e escolha um episódio para assistir.')
        episodes = data.get('episodes', {}) if isinstance(data, dict) else {}
        if not isinstance(episodes, dict):
            episodes = {}
        if self.xtream:
            server, user, password = self.xtream
            for season, items in episodes.items():
                if not str(season).isdigit() or not isinstance(items, list):
                    continue
                for ep in items:
                    if not isinstance(ep, dict) or not str(ep.get('id', '')).isdigit():
                        continue
                    number = int(ep.get('episode_num') or 0)
                    url = stream_url(server, user, password, 'Séries', ep['id'], ep.get('container_extension') or 'mp4')
                    info = ep.get('info') if isinstance(ep.get('info'), dict) else {}
                    logo = info.get('movie_image') or ''
                    self.current_series_episodes.setdefault(int(season), []).append(
                        (number, url, str(ep.get('title') or f'Episódio {number:02d}'), logo))
        self.populate_series_seasons()

    def update_series_header_stats(self):
        seasons_count = len(self.current_series_episodes)
        episodes_count = sum(len(items) for items in self.current_series_episodes.values())
        if episodes_count:
            self.series_stats.setText(f'{seasons_count} temporada' + ('s' if seasons_count != 1 else '')
                                      + f'   •   {episodes_count} episódios disponíveis')
        else:
            self.series_stats.setText('Episódios indisponíveis neste catálogo')

    def populate_series_seasons(self):
        self.update_series_header_stats()
        self.series_season.blockSignals(True)
        self.series_season.clear()
        for season in sorted(self.current_series_episodes):
            self.series_season.addItem(f'Temporada {season}', season)
        self.series_season.blockSignals(False)
        while self.season_buttons.count():
            child = self.season_buttons.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        for season in sorted(self.current_series_episodes):
            button = QPushButton(f'Temporada {season}')
            button.setCheckable(True)
            button.setChecked(season == self.series_season.currentData())
            button.setObjectName('seasonButton')
            button.setStyleSheet('QPushButton {background:#25252e; color:#dddde4; padding:8px 16px; border:1px solid #41414d; border-radius:16px;} QPushButton:checked {background:#b20e20; color:white; border-color:#e50914; font-weight:800;} QPushButton:hover {background:#46303a;}')
            button.clicked.connect(lambda _=False, n=season: self.series_season.setCurrentIndex(self.series_season.findData(n)))
            self.season_buttons.addWidget(button)
        self.season_buttons.addStretch()
        self.refresh_series_episodes()

    def refresh_series_episodes(self, _index=None):
        self.series_cards.clear()
        season = self.series_season.currentData()
        for i in range(self.season_buttons.count()):
            button = self.season_buttons.itemAt(i).widget()
            if isinstance(button, QPushButton):
                button.setChecked(button.text() == f'Temporada {season}')
        episodes = sorted(self.current_series_episodes.get(season, []), key=lambda x: x[0])
        self.series_count.setText(f'{len(episodes)} episódios • Temporada {season}' if season is not None else 'Nenhum episódio disponível')
        for number, url, title, logo in episodes:
            # Número em destaque e título resumido, sem repetir a série inteira.
            short_title = re.sub(r'(?i)^.*?\bS\d{1,2}\s*[-._ ]*E\d{1,3}\b', '', title).strip(' -–:')
            caption = f'Episódio {number:02d}' + (f' — {short_title}' if short_title else '')
            item = QListWidgetItem(caption)
            item.setData(Qt.ItemDataRole.UserRole, (url, title))
            item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
            item.setToolTip(title)
            self.series_cards.addItem(item)
            if logo:
                key = hashlib.sha256(logo.encode()).hexdigest()
                pix = QPixmap(str(CACHE_DIR / (key + '.img')))
                if not pix.isNull():
                    item.setIcon(QIcon(pix))
            if item.icon().isNull() and self.current_series:
                item.setIcon(self.episode_placeholder_icon(number))

    def episode_placeholder_icon(self, number):
        # Miniatura paisagem legível, mesmo sem imagem específica do episódio.
        pix = QPixmap(416, 222)
        pix.fill(QColor('#25202c'))
        painter = QPainter(pix)
        grad = QLinearGradient(0, 0, 416, 222)
        grad.setColorAt(0, QColor('#3b2432'))
        grad.setColorAt(1, QColor('#171720'))
        painter.fillRect(pix.rect(), grad)
        painter.setPen(QColor('#e50914'))
        f = painter.font(); f.setPixelSize(21); f.setBold(True)
        painter.setFont(f)
        painter.drawText(QRect(18, 22, 380, 34), Qt.AlignmentFlag.AlignLeft, 'STREAMBOX')
        painter.setPen(QColor('#f2f2f5'))
        f.setPixelSize(29); painter.setFont(f)
        painter.drawText(QRect(18, 92, 380, 70), Qt.AlignmentFlag.AlignCenter, f'EPISÓDIO {number:02d}')
        painter.end()
        return QIcon(pix)

    def play_series_card(self, item):
        data = item.data(Qt.ItemDataRole.UserRole)
        if not data:
            return
        url, title = data
        if self.current_series:
            self.remember_play(self.current_series)
        # Não sair da página de detalhes: episódios e vídeo ficam lado a lado.
        self.attach_player_to_series()
        self.pages.setCurrentWidget(self.series_page)
        self.heading.setText('Detalhes da série')
        self.back_to_episodes.hide()
        self.play_url(url, title)
        self.set_playing_episode(url)
        self.subtitle.setText(f'Reproduzindo: {title} • escolha outro episódio nesta página')

    def choose_m3u_episode(self, series):
        seasons = sorted({season for season, _, _ in series.episodes})
        if not seasons:
            QMessageBox.information(self, 'Séries', 'Nenhum episódio encontrado.')
            return
        labels = [f'Temporada {season}' for season in seasons]
        selected, ok = readable_input_dialog(self, series.name, 'Escolha a temporada:', items=labels)
        if not ok:
            return
        season = seasons[labels.index(selected)]
        items = [(ep, entry) for s, ep, entry in series.episodes if s == season]
        choices = [f'Episódio {ep:02d} — {entry.name}' for ep, entry in items]
        chosen, ok = readable_input_dialog(self, series.name, 'Escolha o episódio:', items=choices)
        if not ok:
            return
        entry = items[choices.index(chosen)][1]
        self.remember_play(series)
        self.play_url(entry.url, entry.name)

    def choose_episode(self, series, data):
        if not isinstance(data, dict) or not isinstance(data.get('episodes'), dict):
            QMessageBox.warning(self, 'Séries', 'A API não retornou episódios válidos.'); return
        episodes = []
        for season, items in sorted(data['episodes'].items(), key=lambda x: int(x[0]) if str(x[0]).isdigit() else 0):
            if not isinstance(items, list): continue
            for ep in items:
                if isinstance(ep, dict) and str(ep.get('id', '')).isdigit():
                    label = f"Temporada {season} • Episódio {ep.get('episode_num', '?')} — {ep.get('title') or series.name}"
                    episodes.append((label, ep))
        if not episodes:
            QMessageBox.information(self, 'Séries', 'Nenhum episódio disponível.'); return
        labels = [x[0] for x in episodes]
        selected, ok = readable_input_dialog(self, series.name, 'Escolha um episódio:', items=labels)
        if not ok: return
        ep = episodes[labels.index(selected)][1]
        server, user, password = self.xtream
        url = stream_url(server, user, password, 'Séries', ep['id'], ep.get('container_extension') or 'mp4')
        self.remember_play(series)
        self.play_url(url, selected)

    def episode_sequence(self):
        if not self.playing_episode or self.current_series is not self.playing_episode[0]:
            return [], -1
        sequence = []
        for season in sorted(self.current_series_episodes):
            for number, url, title, logo in sorted(self.current_series_episodes[season], key=lambda x: x[0]):
                sequence.append((season, number, url, title))
        current = self.playing_episode
        index = next((i for i, ep in enumerate(sequence) if ep[0] == current[1] and ep[1] == current[2] and ep[2] == current[3]), -1)
        return sequence, index

    def set_playing_episode(self, url):
        self.playing_episode = None
        if self.current_series:
            for season, episodes in self.current_series_episodes.items():
                for number, ep_url, title, logo in episodes:
                    if ep_url == url:
                        self.playing_episode = (self.current_series, season, number, url)
                        break
                if self.playing_episode:
                    break
        self.next_episode_countdown = None
        self.next_episode_cancelled = False
        self.update_episode_actions()

    def play_adjacent_episode(self, direction):
        sequence, index = self.episode_sequence()
        target = index + direction
        if index < 0 or not (0 <= target < len(sequence)):
            return
        season, number, url, title = sequence[target]
        if self.series_season.currentData() != season:
            season_index = self.series_season.findData(season)
            if season_index >= 0:
                self.series_season.setCurrentIndex(season_index)
        self.attach_player_to_series()
        self.pages.setCurrentWidget(self.series_page)
        self.heading.setText('Detalhes da série')
        self.remember_play(self.current_series)
        self.play_url(url, title)
        self.set_playing_episode(url)
        self.subtitle.setText(f'Reproduzindo: {title} • escolha outro episódio nesta página')
        for row in range(self.series_cards.count()):
            item = self.series_cards.item(row)
            if item.data(Qt.ItemDataRole.UserRole) == (url, title):
                self.series_cards.setCurrentItem(item)
                self.series_cards.scrollToItem(item)
                break

    def cancel_next_episode(self):
        self.next_episode_cancelled = True
        self.next_episode_countdown = None
        self.update_episode_actions()

    def update_episode_actions(self):
        sequence, index = self.episode_sequence()
        has_episode = index >= 0 and bool(self.player.get_media())
        self.episode_actions.setVisible(has_episode and self.fullscreen_window is None)
        self.episode_previous.setEnabled(has_episode and index > 0)
        self.episode_next.setEnabled(has_episode and index + 1 < len(sequence))
        counting = has_episode and self.next_episode_countdown is not None
        self.episode_countdown_label.setVisible(counting and self.fullscreen_window is None)
        self.episode_watch_now.setVisible(counting and self.fullscreen_window is None)
        self.episode_cancel.setVisible(counting and self.fullscreen_window is None)
        if counting:
            self.episode_countdown_label.setText(f'Próximo episódio em {self.next_episode_countdown}s')
        dialog = self.fullscreen_window
        if dialog is not None and hasattr(dialog, 'episode_next'):
            dialog.episode_previous.setEnabled(has_episode and index > 0)
            dialog.episode_next.setEnabled(has_episode and index + 1 < len(sequence))
            dialog.episode_previous.setVisible(has_episode)
            dialog.episode_next.setVisible(has_episode)
            dialog.episode_countdown_label.hide()
            dialog.episode_watch_now.hide()
            dialog.episode_cancel.hide()
            if counting and dialog.isVisible():
                dialog.next_count.setText(f'Próximo episódio em {self.next_episode_countdown}s')
                dialog.position_next_panel()
                dialog.next_panel.show()
                dialog.next_panel.raise_()
            else:
                dialog.next_panel.hide()

    def tick_next_episode(self, length, current):
        sequence, index = self.episode_sequence()
        if index < 0 or index + 1 >= len(sequence) or self.next_episode_cancelled:
            return
        if self.paused_by_navigation:
            return
        # O VLC deixa de informar is_playing() no fim da mídia. A troca de
        # episódio não pode depender do relógio da contagem após esse ponto.
        if self.player.get_state() == vlc.State.Ended:
            self.next_episode_countdown = None
            self.play_adjacent_episode(1)
            return
        if length <= 0 or current < 0 or not self.player.is_playing():
            return
        remaining = length - current
        # Só iniciar próximo ao fim, evitando disparos por duração ainda instável.
        if self.next_episode_countdown is None:
            if 0 < remaining <= 15000 and current >= 30000:
                self.next_episode_countdown = 10
                self.next_episode_last_tick = time.monotonic()
        else:
            if remaining > 30000:  # usuário voltou na linha do tempo
                self.next_episode_countdown = None
            elif time.monotonic() - self.next_episode_last_tick >= 1:
                self.next_episode_countdown -= 1
                self.next_episode_last_tick = time.monotonic()
                if self.next_episode_countdown <= 0:
                    self.play_adjacent_episode(1)
                    return
        self.update_episode_actions()

