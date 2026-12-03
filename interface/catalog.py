"""Operações da janela: catalog."""
from PySide6.QtCore import QSize
from PySide6.QtCore import QTimer
from PySide6.QtCore import QUrl
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtGui import QFont
from PySide6.QtGui import QIcon
from PySide6.QtGui import QPainter
from PySide6.QtGui import QPixmap
from PySide6.QtNetwork import QNetworkRequest
from PySide6.QtWidgets import QAbstractItemView
from PySide6.QtWidgets import QDialog
from PySide6.QtWidgets import QFrame
from PySide6.QtWidgets import QHBoxLayout
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QListWidget
from PySide6.QtWidgets import QListWidgetItem
from PySide6.QtWidgets import QMessageBox
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QScrollArea
from PySide6.QtWidgets import QVBoxLayout
from PySide6.QtWidgets import QWidget
from datetime import datetime
from interface.config import APP_DIR
from interface.config import CACHE_DIR
from interface.config import PREFERENCES_FILE
from interface.guide import MultiEpgDialog
from program_data import metadata_summary
from provider import _safe_cover_url
from shiboken6 import isValid
from storage import atomic_private_json
from widgets import HorizontalShelf
from workers import EpgLoader
from workers import MetadataLoader
import hashlib
import time


class CatalogMixin:
    def configure_cards(self, widget):
        widget.setViewMode(QListWidget.ViewMode.IconMode)
        widget.setResizeMode(QListWidget.ResizeMode.Adjust)
        widget.setMovement(QListWidget.Movement.Static)
        widget.setWrapping(True); widget.setSpacing(12)
        widget.setIconSize(QSize(130, 176)); widget.setGridSize(QSize(166, 244))
        widget.setWordWrap(True)
        widget.setUniformItemSizes(True)

    def leave_playback_for_navigation(self):
        """Pausa somente quando se abandona a página do vídeo atual."""
        if not self.playback_context:
            return
        if self.fullscreen_window is not None:
            self.fullscreen_window.close()
        if self.paused_by_navigation:
            return
        try:
            if self.player.is_playing():
                self.player.set_pause(1)
                self.paused_by_navigation = True
        except Exception:
            pass

    def return_to_now_playing(self):
        """Restaura a tela original sem recriar a mídia ou perder a posição."""
        context = self.playback_context
        if not context:
            return
        section = context['section']
        self.search_timer.stop()
        self.search.blockSignals(True)
        self.search.clear()
        self.search.blockSignals(False)
        self.section = section
        self.category = 'Todas'
        self.search.show()
        if context['page'] == 'series' and self.current_series is not None:
            self.attach_player_to_series()
            self.pages.setCurrentWidget(self.series_page)
            self.heading.setText('Detalhes da série')
            self.subtitle.setText(f"Reproduzindo: {context['title']} • escolha outro episódio nesta página")
        else:
            self.restore_player_column()
            if self.player_panel_closed:
                self.reopen_player_panel()
            self.pages.setCurrentWidget(self.main_splitter)
            self.heading.setText('TV ao vivo' if section == 'TV' else section)
            self.subtitle.setText(f"Assistindo: {context['title']}")
            # Reconstroi o catálogo correto após navegar por outras seções.
            self.refresh()
            entry_key = context.get('entry_key')
            if entry_key:
                for index in range(self.cards.count()):
                    item = self.cards.item(index)
                    entry = item.data(Qt.ItemDataRole.UserRole)
                    if entry is not None and self.entry_key(entry) == entry_key:
                        self.cards.setCurrentItem(item)
                        break
        if self.paused_by_navigation:
            try:
                self.player.set_pause(0)
            except Exception:
                pass
            self.paused_by_navigation = False
        self.statusBar().showMessage('Reprodução retomada: ' + context['title'])

    def switch_section(self, section):
        if section == 'Assistindo agora':
            self.return_to_now_playing()
            return
        if self.playback_context and self.pages.currentWidget() in (self.series_page, self.main_splitter):
            self.leave_playback_for_navigation()
        if section == 'Reprodutor de Vídeo':
            self.section = section
            self.heading.setText('Reprodutor de Vídeo')
            self.subtitle.setText('Configure a reprodução com libVLC')
            self.search.hide()
            self.pages.setCurrentWidget(self.video_settings_scroll)
            return
        if section == 'Personalização':
            self.section = section
            self.heading.setText('Personalização')
            self.subtitle.setText('Ajuste o STREAMBOX ao seu jeito')
            self.search.hide()
            self.pages.setCurrentWidget(self.preferences_scroll)
            return
        if section == 'Minha Conta':
            self.section = section
            self.heading.setText('Minha Conta')
            self.subtitle.setText('Gerencie suas listas IPTV e a conexão automática')
            self.search.hide()
            self.pages.setCurrentWidget(self.account_page)
            self.refresh_account_page()
            return
        self.search.show()
        if section != self.section:
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
        if section == self.section and not self.search.text() and self.pages.currentIndex() == 1 and self.cards.count():
            return
        self.search_timer.stop()
        self.section, self.category = section, 'Todas'
        self.subtitle.setText('Seu cinema, suas séries e sua TV em um só lugar')
        self.active_entry = None
        self.heading.setText('TV ao vivo' if section == 'TV' else section)
        self.restore_player_column()
        self.pages.setCurrentIndex(0 if section == 'Início' else 1)
        self.refresh()

    def select_category(self, index):
        if index < 0:
            return
        self.category = self.categories.itemData(index)
        self.refresh_cards()

    def refresh(self):
        if self.section == 'Início':
            if self.home_dirty or self.search.text().strip():
                self.refresh_home()
                self.home_dirty = False
            return
        subset = self.section_entries.get(self.section, [])
        if self.section == 'Favoritos':
            subset = [e for e in self.entries if self.entry_key(e) in self.favorites]
        groups = self.category_groups.get(self.section)
        if groups is None or self.section == 'Favoritos':
            groups = sorted({e.group for e in subset}, key=str.casefold)
        if self.category not in groups:
            self.category = 'Todas'
        self.categories.blockSignals(True)
        self.categories.clear()
        for group in ['Todas'] + groups:
            self.categories.addItem(group, group)
        index = self.categories.findData(self.category)
        self.categories.setCurrentIndex(max(0, index))
        self.categories.blockSignals(False)
        self.epg_panel.setVisible(self.section == 'TV')
        if self.section == 'TV':
            self.request_selected_epg()
        self.refresh_cards()

    def refresh_cards(self):
        # Descarta downloads enfileirados de telas anteriores antes de reconstruir cartões.
        self.cover_queue.clear()
        for reply in list(self.pending_covers):
            reply.abort()
        self.pending_covers.clear()
        term = self.search.text().casefold().strip()
        subset = self.section_entries.get(self.section, [])
        if self.section == 'Favoritos':
            subset = [e for e in self.entries if self.entry_key(e) in self.favorites]
        if self.section in ('TV', 'Filmes', 'Séries') and self.preferences.get(self.section.lower() + '_favorites_first', False):
            subset = sorted(subset, key=lambda e: self.entry_key(e) not in self.favorites)
        order = self.preferences.get(self.section.lower() + '_order', 'Original')
        if order == 'Nome (A–Z)':
            subset = sorted(subset, key=lambda e: e.name.casefold())
        elif order == 'Nome (Z–A)':
            subset = sorted(subset, key=lambda e: e.name.casefold(), reverse=True)
        self.visible_entries = [e for e in subset if
            (self.category == 'Todas' or e.group == self.category)
            and (not term or term in self.search_index[id(e)])]
        self.catalog_loading = True
        self.cards.setUpdatesEnabled(False)
        self.cards.clear()
        if self.section == 'TV':
            self.epg_requested_id = None
            self.epg_now.setText('Selecione um canal para consultar a programação.')
            self.epg_next.clear()
        self.active_entry = None
        self.catalog_loaded = 0
        self.cards.setUpdatesEnabled(True)
        self.catalog_loading = False
        self.load_next_catalog_batch()

    def load_next_catalog_batch(self):
        """Adiciona apenas um lote, preservando fluidez em catálogos grandes."""
        if self.catalog_loading or self.catalog_loaded >= len(self.visible_entries):
            return
        self.catalog_loading = True
        start = self.catalog_loaded
        end = min(start + self.catalog_batch_size, len(self.visible_entries))
        self.cards.setUpdatesEnabled(False)
        try:
            for entry in self.visible_entries[start:end]:
                item = self.make_item(entry)
                self.cards.addItem(item)
                self.prepare_cover(entry, item, self.cards)
            self.catalog_loaded = end
        finally:
            self.cards.setUpdatesEnabled(True)
            self.catalog_loading = False
        self.subtitle.setText(
            f'{len(self.visible_entries)} itens • {self.section} • {self.category}'
            + (f' • exibindo {end} de {len(self.visible_entries)}' if end < len(self.visible_entries) else '')
        )
        # Se um lote ainda não preencheu a área visível, carrega outro sem exigir rolagem.
        if end < len(self.visible_entries):
            QTimer.singleShot(0, self.check_catalog_scroll)

    def check_catalog_scroll(self, _value=None):
        if self.catalog_loading or self.catalog_loaded >= len(self.visible_entries):
            return
        bar = self.cards.verticalScrollBar()
        if bar.maximum() <= 0 or bar.value() >= bar.maximum() - max(160, bar.pageStep() // 2):
            QTimer.singleShot(0, self.load_next_catalog_batch)

    def make_item(self, entry):
        item = QListWidgetItem(('★ ' if self.entry_key(entry) in self.favorites else '') + entry.name)
        item.setData(Qt.ItemDataRole.UserRole, entry)
        item.setToolTip(f'{entry.name}\n{entry.group}')
        item.setTextAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom)
        return item

    def refresh_home(self):
        term = self.search.text().casefold().strip()
        matches = [e for e in self.entries if term in self.search_index[id(e)]]
        self.subtitle.setText(f'{len(matches)} títulos disponíveis • descubra o que assistir')
        while self.home_rows_layout.count():
            part = self.home_rows_layout.takeAt(0)
            widget = part.widget()
            if widget is not None:
                widget.deleteLater()
        self.cover_queue.clear()
        for reply in list(self.pending_covers):
            reply.abort()
        self.pending_covers.clear()
        featured = next((e for e in matches if e.kind == 'Filmes'), None) or (matches[0] if matches else None)
        self.featured_entry = featured
        self.hero_title.setText(featured.name if featured else 'Bem-vindo ao STREAMBOX')
        self.hero_info.setText(f'{featured.kind}   •   {featured.group}' if featured else
                               'Entre com sua fonte Xtream ou importe uma playlist M3U.')
        self.hero_play.setEnabled(featured is not None)
        self.hero_details.setEnabled(featured is not None)
        self.hero.set_poster(None)
        if featured and featured.logo:
            key = hashlib.sha256(featured.logo.encode()).hexdigest()
            pix = QPixmap(str(CACHE_DIR / (key + '.img')))
            if not pix.isNull():
                self.hero.set_poster(pix)
        seen = set()
        recent = []
        by_key = {self.entry_key(e): e for e in matches}
        for key in self.history:
            if key in by_key and key not in seen:
                recent.append(by_key[key]); seen.add(key)
        # Uma única passagem evita filtrar catálogos grandes repetidamente.
        movie_rows, series_rows, live_rows = [], [], []
        for entry in matches:
            if entry.kind == 'Filmes' and len(movie_rows) < 24:
                movie_rows.append(entry)
            elif entry.kind == 'Séries' and len(series_rows) < 24:
                series_rows.append(entry)
            elif entry.kind == 'TV' and len(live_rows) < 24:
                live_rows.append(entry)
        groups = [('▶  Continue de onde parou', recent[:16] if self.preferences.get('show_recent', True) else []),
                  ('★  Filmes em destaque', movie_rows),
                  ('▦  Séries para maratonar', series_rows),
                  ('◉  Canais ao vivo', live_rows)]
        for title, entries in groups:
            if not entries: continue
            section = QWidget(); layout = QVBoxLayout(section)
            layout.setContentsMargins(0, 0, 0, 0); layout.setSpacing(8)
            heading = QLabel(title); heading.setObjectName('rowTitle'); layout.addWidget(heading)
            cards = HorizontalShelf(); self.configure_cards(cards)
            cards.setWrapping(False)
            cards.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            cards.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            cards.setFixedHeight(263)
            cards.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
            cards.setToolTip('Passe o mouse para revelar as setas. A roda do mouse rola a página.')
            for entry in entries:
                item = self.make_item(entry); cards.addItem(item)
                self.prepare_cover(entry, item, cards)
            cards.itemClicked.connect(self.home_select)
            cards.itemDoubleClicked.connect(self.home_play)
            layout.addWidget(cards); self.home_rows_layout.addWidget(section)

    def home_select(self, item):
        self.active_entry = item.data(Qt.ItemDataRole.UserRole)
        if self.active_entry:
            self.statusBar().showMessage(f'{self.active_entry.name} • dê dois cliques para ver detalhes')

    def open_from_home(self, entry):
        if entry is None:
            return
        # Exibe o painel VLC antes de iniciar a reprodução.
        self.switch_section(entry.kind)
        self.search.setText(entry.name)
        for index in range(self.cards.count()):
            item = self.cards.item(index)
            candidate = item.data(Qt.ItemDataRole.UserRole)
            if self.entry_key(candidate) == self.entry_key(entry):
                self.cards.setCurrentItem(item)
                self.play_selected()
                return
        self.statusBar().showMessage('Título não encontrado na seção selecionada.')

    def home_play(self, item):
        self.show_details(item.data(Qt.ItemDataRole.UserRole))

    def play_hero(self):
        self.open_from_home(self.featured_entry)

    def show_details(self, entry):
        if entry is None:
            return
        if entry.kind == 'Séries' and (entry.episodes or not entry.url):
            self.open_series_page(entry)
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('Detalhes • ' + entry.name)
        dialog.resize(800, 540)
        layout = QHBoxLayout(dialog)
        poster = QLabel()
        poster.setFixedSize(210, 310)
        poster.setAlignment(Qt.AlignmentFlag.AlignCenter)
        key = hashlib.sha256(entry.logo.encode()).hexdigest() if entry.logo else ''
        pix = QPixmap(str(CACHE_DIR / (key + '.img'))) if key else QPixmap()
        if not pix.isNull():
            poster.setPixmap(pix.scaled(poster.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation))
        else:
            poster.setText('▶ STREAMBOX')
            poster.setStyleSheet('background:#29232e; color:#fff; border-radius:12px;')
        layout.addWidget(poster, 0, Qt.AlignmentFlag.AlignTop)
        right_widget = QWidget()
        right = QVBoxLayout(right_widget)
        name = QLabel(entry.name)
        name.setWordWrap(True)
        name.setStyleSheet('font-size:23px; font-weight:800;')
        right.addWidget(name)
        info = QLabel(f'{entry.kind}  •  {entry.group}')
        info.setWordWrap(True)
        right.addWidget(info)
        details = QLabel('Consultando informações do provedor...' if self.xtream and entry.stream_id and entry.kind == 'Filmes' else
                         'Informações adicionais não disponíveis nesta fonte.')
        details.setWordWrap(True)
        details.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        details.setStyleSheet('color:#c6c6d1; line-height:1.3;')
        synopsis = QLabel('')
        synopsis.setWordWrap(True)
        synopsis.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        synopsis.setStyleSheet('color:#dedee5;')
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll_content = QWidget()
        scroll_layout = QVBoxLayout(scroll_content)
        scroll_layout.addWidget(details)
        scroll_layout.addWidget(synopsis)
        scroll_layout.addStretch()
        scroll.setWidget(scroll_content)
        right.addWidget(scroll, 1)
        buttons = QHBoxLayout()
        watch = QPushButton('▶  Assistir' if entry.kind != 'Séries' else '▶  Escolher episódio')
        watch.setObjectName('primary')
        def start():
            dialog.accept()
            self.open_from_home(entry)
        watch.clicked.connect(start)
        buttons.addWidget(watch)
        close = QPushButton('Voltar')
        close.clicked.connect(dialog.reject)
        buttons.addWidget(close)
        right.addLayout(buttons)
        layout.addWidget(right_widget, 1)
        if self.xtream and entry.stream_id and entry.kind == 'Filmes':
            worker = MetadataLoader(tuple(self.xtream), entry.kind, entry.stream_id, self)
            def populated(data):
                fields, plot = metadata_summary(data)
                details.setText('\n'.join(f'{label}: {value}' for label, value in fields) or
                                'O provedor não disponibilizou informações adicionais.')
                synopsis.setText(('\nSinopse\n' + plot) if plot else '')
            worker.loaded.connect(populated)
            worker.failed.connect(details.setText)
            worker.finished.connect(worker.deleteLater)
            worker.start()
        dialog.exec()

    def fallback_icon(self, entry):
        """Cartaz local para títulos sem imagem ou com download pendente."""
        key = entry.name[:85]
        cached = self.poster_icons.get(key)
        if cached is not None:
            self.poster_icons.move_to_end(key)
            return cached
        pix = QPixmap(130, 176)
        pix.fill(QColor('#29242d'))
        painter = QPainter(pix)
        painter.setPen(QColor('#e50914'))
        painter.setFont(QFont('Sans', 11, QFont.Weight.Bold))
        painter.drawText(10, 12, 110, 22, Qt.AlignmentFlag.AlignCenter, 'STREAMBOX')
        painter.setPen(QColor('#f3f3f5'))
        font = QFont('Sans', 10)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(9, 45, 112, 110,
                         Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap,
                         entry.name[:85])
        painter.end()
        icon = QIcon(pix)
        self.poster_icons[key] = icon
        if len(self.poster_icons) > 180:
            self.poster_icons.popitem(last=False)
        return icon

    def prepare_cover(self, entry, item, owner):
        item.setIcon(self.fallback_icon(entry))
        url = entry.logo.strip()
        if not _safe_cover_url(url):
            return
        key = hashlib.sha256(url.encode()).hexdigest()
        path = CACHE_DIR / (key + '.img')
        cached_icon = self.cover_icons.get(key)
        if cached_icon is not None:
            self.cover_icons.move_to_end(key)
            item.setIcon(cached_icon)
            return
        if path.exists():
            pix = QPixmap(str(path))
            if not pix.isNull():
                icon = QIcon(pix.scaled(130, 176, Qt.AspectRatioMode.KeepAspectRatio,
                                        Qt.TransformationMode.SmoothTransformation))
                self.remember_cover_icon(key, icon)
                item.setIcon(icon)
                if getattr(self, 'featured_entry', None) is entry:
                    self.hero.set_poster(pix)
                return
        self.cover_queue.append((url, item, path, owner))
        if not self.cover_timer.isActive():
            self.cover_timer.start()

    def remember_cover_icon(self, key, icon):
        """Mantém apenas as capas recentes na memória; arquivos continuam no cache em disco."""
        self.cover_icons[key] = icon
        self.cover_icons.move_to_end(key)
        if len(self.cover_icons) > 160:
            self.cover_icons.popitem(last=False)

    @staticmethod
    def cover_item_alive(owner, item):
        # QListWidgetItem não é QObject: o wrapper Python pode sobreviver ao item C++.
        try:
            return isValid(owner) and isValid(item) and owner.row(item) >= 0
        except RuntimeError:
            return False

    def process_cover_queue(self):
        if not self.cover_queue:
            self.cover_timer.stop()
            return
        if len(self.pending_covers) >= 3:
            return
        url, item, path, owner = self.cover_queue.popleft()
        if not self.cover_item_alive(owner, item):
            return
        request = QNetworkRequest(QUrl(url))
        request.setAttribute(
            QNetworkRequest.Attribute.RedirectPolicyAttribute,
            QNetworkRequest.RedirectPolicy.NoLessSafeRedirectPolicy)
        request.setRawHeader(b'User-Agent', b'curl/8.5.0')
        request.setTransferTimeout(15000)
        reply = self.net.get(request)
        self.pending_covers[reply] = (item, path, owner)
        reply.redirected.connect(lambda target, r=reply: self.check_cover_redirect(r, target))
        reply.readyRead.connect(lambda r=reply: self.check_cover_size(r))
        reply.finished.connect(lambda r=reply: self.cover_finished(r))

    def check_cover_redirect(self, reply, target):
        # Prevent cover redirects to local/private addresses or other protocols.
        if not _safe_cover_url(target.toString()):
            reply.abort()

    def check_cover_size(self, reply):
        # QNetworkRequest owns KnownHeaders (not QNetworkReply).
        # Avoid touching responses already aborted or closed.
        if not reply.isOpen() or not reply.isReadable():
            return
        limit = 2 * 1024 * 1024
        if reply.bytesAvailable() > limit:
            reply.abort()
            return
        declared = reply.header(QNetworkRequest.KnownHeaders.ContentLengthHeader)
        if declared is not None:
            try:
                if int(declared) > limit:
                    reply.abort()
            except (ValueError, TypeError):
                pass

    def cover_finished(self, reply):
        item_path = self.pending_covers.pop(reply, None)
        if item_path:
            item, path, owner = item_path
            data = b''
            if reply.error() == reply.NetworkError.NoError and reply.isOpen() and reply.isReadable():
                data = bytes(reply.readAll())
            if 0 < len(data) <= 2 * 1024 * 1024:
                pix = QPixmap()
                if pix.loadFromData(data):
                    CACHE_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
                    try:
                        path.write_bytes(data)
                        path.chmod(0o600)
                    except OSError:
                        pass
                    key = path.stem
                    icon = QIcon(pix.scaled(130, 176, Qt.AspectRatioMode.KeepAspectRatio,
                                            Qt.TransformationMode.SmoothTransformation))
                    self.remember_cover_icon(key, icon)
                    if self.cover_item_alive(owner, item):
                        item.setIcon(icon)
                    featured = getattr(self, 'featured_entry', None)
                    if featured and featured.logo:
                        featured_path = CACHE_DIR / (hashlib.sha256(featured.logo.encode()).hexdigest() + '.img')
                        if path == featured_path:
                            self.hero.set_poster(pix)
        reply.deleteLater()

    def entry_key(self, entry):
        # Evita persistir URL com usuário/senha no arquivo de favoritos.
        return hashlib.sha256((entry.kind + '|' + entry.name + '|' + entry.group + '|' + entry.stream_id).encode()).hexdigest()

    def selected_entry(self):
        if self.section == 'Início':
            return self.active_entry
        item = self.cards.currentItem()
        return item.data(Qt.ItemDataRole.UserRole) if item else None

    def on_catalog_selection_changed(self, current, _previous):
        if self.section == 'TV' and self.epg_panel.isVisible():
            self.request_selected_epg()

    def change_epg_offset(self, _index):
        minutes = self.epg_offset.currentData()
        if minutes is None:
            return
        self.preferences['epg_offset_minutes'] = int(minutes)
        # Evita reconstruir o catálogo ou reiniciar o vídeo apenas por ajustar o EPG.
        APP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        atomic_private_json(PREFERENCES_FILE, self.preferences)
        if self.section == 'TV' and self.epg_requested_id:
            cached = self.epg_cache.get(self.epg_requested_id)
            if cached:
                self.render_epg(cached[1])

    def request_selected_epg(self, force=False):
        entry = self.selected_entry()
        if self.section != 'TV' or not entry or entry.kind != 'TV':
            self.epg_requested_id = None
            self.epg_now.setText('Selecione um canal para consultar a programação.')
            self.epg_next.clear()
            return
        self.epg_heading.setText('Guia de programação • ' + entry.name[:65])
        if not self.xtream or not entry.stream_id:
            self.epg_now.setText('EPG não disponível para esta fonte.')
            self.epg_next.setText('A consulta automática está disponível para listas Xtream Codes.')
            return
        stream_id = str(entry.stream_id)
        self.epg_requested_id = stream_id
        cached = self.epg_cache.get(stream_id)
        if cached and not force and time.time() - cached[0] < 300:
            self.render_epg(cached[1])
            return
        self.epg_now.setText('Consultando programação…')
        self.epg_next.clear()
        # Apenas uma consulta em andamento; mantém a última seleção pendente.
        if self.epg_worker is not None and self.epg_worker.isRunning():
            self.epg_pending = (stream_id, bool(force))
            return
        self.start_epg_request(stream_id)

    def start_epg_request(self, stream_id):
        if not self.xtream:
            return
        self.epg_worker = EpgLoader(self.xtream, stream_id)
        self.epg_worker.loaded.connect(self.epg_result)
        self.epg_worker.finished.connect(self.epg_finished)
        self.epg_worker.start()

    def epg_result(self, stream_id, programs):
        self.epg_cache[stream_id] = (time.time(), programs)
        if self.section == 'TV' and self.epg_requested_id == stream_id:
            self.render_epg(programs)

    def epg_finished(self):
        self.epg_worker = None
        pending = self.epg_pending
        self.epg_pending = None
        if pending and self.section == 'TV' and self.epg_requested_id == pending[0]:
            self.start_epg_request(pending[0])

    def open_multi_epg(self):
        if not self.xtream:
            QMessageBox.information(self, 'EPG', 'Conecte uma lista Xtream Codes para consultar vários canais.')
            return
        self.multi_epg_dialog = MultiEpgDialog(self)
        self.multi_epg_dialog.show()

    def toggle_epg_guide(self, expanded):
        self.epg_guide.setVisible(bool(expanded))
        self.epg_expand.setText('▴  Ocultar grade completa' if expanded else '▾  Ver grade completa')
        if expanded:
            cached = self.epg_cache.get(self.epg_requested_id)
            if cached:
                self.render_epg_guide(cached[1])
            else:
                self.epg_guide.clear()
                self.epg_guide.addItem('Selecione um canal e aguarde a programação.')

    def render_epg_guide(self, programs):
        if not self.epg_expand.isChecked():
            return
        self.epg_guide.clear()
        if not programs:
            self.epg_guide.addItem('O provedor não informou uma grade para este canal.')
            return
        now = time.time()
        offset = int(self.preferences.get('epg_offset_minutes', 0)) * 60
        current_row = -1
        for index, program in enumerate(sorted(programs, key=lambda x: x['start'])):
            start = program['start'] + offset
            end = program['end'] + offset
            status = 'AGORA' if start <= now < end else ('ENCERRADO' if end <= now else 'A SEGUIR')
            interval = f"{datetime.fromtimestamp(start):%H:%M}–{datetime.fromtimestamp(end):%H:%M}"
            item = QListWidgetItem(f"{interval}   •   {status}   •   {program['title']}")
            item.setToolTip(program.get('description') or 'Descrição não informada pelo provedor.')
            if status == 'AGORA':
                item.setForeground(QColor('#ff5a68'))
                font = item.font()
                font.setBold(True)
                item.setFont(font)
                current_row = index
            elif status == 'ENCERRADO':
                item.setForeground(QColor('#858594'))
            self.epg_guide.addItem(item)
        if current_row >= 0:
            self.epg_guide.scrollToItem(self.epg_guide.item(current_row), QAbstractItemView.ScrollHint.PositionAtCenter)

    def render_epg(self, programs):
        self.render_epg_guide(programs)
        if not programs:
            self.epg_now.setText('Programação indisponível para este canal.')
            self.epg_next.setText('O provedor pode não fornecer EPG. A reprodução continua normalmente.')
            return
        now = time.time()
        offset = int(self.preferences.get('epg_offset_minutes', 0)) * 60
        # O offset corrige a interpretação dos timestamps do provedor, não o relógio local.
        current = next((x for x in programs if x['start'] + offset <= now < x['end'] + offset), None)
        upcoming = next((x for x in programs if x['start'] + offset > now), None)
        def show_time(stamp):
            return datetime.fromtimestamp(stamp + offset).strftime('%H:%M')
        if current:
            self.epg_now.setText(f"AGORA  {show_time(current['start'])}–{show_time(current['end'])}  •  {current['title']}")
            self.epg_now.setToolTip(current['description'])
        else:
            self.epg_now.setText('Nenhum programa no horário atual. Confira o ajuste EPG acima.')
            self.epg_now.setToolTip('')
        if upcoming:
            self.epg_next.setText(f"A SEGUIR  {show_time(upcoming['start'])}–{show_time(upcoming['end'])}  •  {upcoming['title']}")
            self.epg_next.setToolTip(upcoming['description'])
        else:
            self.epg_next.setText('Próximo programa não informado.')
            self.epg_next.setToolTip('')

    def show_selected(self, _=None):
        e = self.selected_entry()
        if e:
            self.now.setText(f'{e.name}  •  {e.group}' + ('\nClique em Assistir para escolher o episódio.' if e.kind == 'Séries' and not e.url else ''))

    def play_selected(self, _=None):
        e = self.selected_entry()
        if not e:
            return
        if e.kind == 'Séries' and (e.episodes or not e.url):
            self.open_series_page(e)
            return
        self.remember_play(e)
        self.play_url(e.url, e.name)

