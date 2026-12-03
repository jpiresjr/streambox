"""Guia visual de programação."""
from PySide6.QtCore import QRect
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtGui import QPainter
from PySide6.QtGui import QPen
from PySide6.QtWidgets import QComboBox
from PySide6.QtWidgets import QDialog
from PySide6.QtWidgets import QGridLayout
from PySide6.QtWidgets import QHBoxLayout
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QMessageBox
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QScrollArea
from PySide6.QtWidgets import QVBoxLayout
from PySide6.QtWidgets import QWidget
from datetime import datetime
from program_data import epg_equivalence_key
from workers import MultiEpgLoader
import time


class EpgTimelineRow(QWidget):
    """Faixa de programas alinhada a uma régua de horários comum."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.programs = []
        self.offset = 0
        self.anchor = 0
        self.pixels_per_minute = 3
        self.setFixedSize(1440, 62)  # 8 horas
        self.setToolTip('Passe o mouse sobre um bloco para ver a programação.')

    def configure(self, programs, anchor, offset):
        self.programs = list(programs)
        self.anchor = anchor
        self.offset = offset
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor('#191920'))
        now = time.time()
        for program in self.programs:
            start = program['start'] + self.offset
            end = program['end'] + self.offset
            left = int((start-self.anchor)/60*self.pixels_per_minute)
            right = int((end-self.anchor)/60*self.pixels_per_minute)
            if right < 0 or left > self.width():
                continue
            x = max(0,left)
            w = max(1,min(self.width(),right)-x)
            active = start <= now < end
            rect = QRect(x+2, 5, max(1,w-4), self.height()-10)
            painter.setPen(QPen(QColor('#f45a6a' if active else '#484854'), 1))
            painter.setBrush(QColor('#87202e' if active else '#30303b'))
            painter.drawRoundedRect(rect, 5, 5)
            painter.setPen(QColor('#ffffff' if active else '#dddded'))
            painter.drawText(rect.adjusted(8,0,-5,0), Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextSingleLine,
                             program['title'])
        painter.end()

    def mouseMoveEvent(self, event):
        stamp = self.anchor + event.position().x()/self.pixels_per_minute*60
        for program in self.programs:
            if program['start']+self.offset <= stamp < program['end']+self.offset:
                title = program['title']
                start = datetime.fromtimestamp(program['start']+self.offset).strftime('%H:%M')
                end = datetime.fromtimestamp(program['end']+self.offset).strftime('%H:%M')
                self.setToolTip(f"{start}–{end} • {title}\n{program.get('description','')}")
                return
        self.setToolTip('Sem programação informada neste horário.')


class MultiEpgDialog(QDialog):
    """Guia visual por canais; consulta limitada a 12 canais por página."""
    def __init__(self, owner):
        super().__init__(owner)
        self.owner = owner
        self.setWindowTitle('STREAMBOX • Guia visual de programação')
        self.resize(1220, 740)
        self.entries = list(owner.section_entries.get('TV', []))
        self.page = 0
        self.page_size = 12
        self.worker = None
        self.page_entries = []
        self.page_results = {}
        self.rows = {}
        self.anchor = 0
        root = QVBoxLayout(self)
        root.addWidget(QLabel('Guia visual • programação de vários canais'))
        controls = QHBoxLayout()
        controls.addWidget(QLabel('Categoria:'))
        self.category = QComboBox()
        self.category.addItem('Todas')
        for name in sorted({e.group for e in self.entries}, key=str.casefold):
            self.category.addItem(name)
        self.category.currentIndexChanged.connect(self.reset_page)
        controls.addWidget(self.category, 1)
        self.previous = QPushButton('◀ Anteriores')
        self.previous.clicked.connect(lambda: self.move_page(-1))
        controls.addWidget(self.previous)
        self.next = QPushButton('Próximos ▶')
        self.next.clicked.connect(lambda: self.move_page(1))
        controls.addWidget(self.next)
        self.reload = QPushButton('↻ Atualizar página')
        self.reload.clicked.connect(lambda: self.load_page(True))
        controls.addWidget(self.reload)
        root.addLayout(controls)
        self.info = QLabel('')
        root.addWidget(self.info)
        self.guide_scroll = QScrollArea()
        self.guide_scroll.setWidgetResizable(True)
        self.guide_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.guide_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.guide_content = QWidget()
        self.guide_layout = QGridLayout(self.guide_content)
        self.guide_layout.setSpacing(3)
        self.guide_layout.setContentsMargins(4,4,4,4)
        self.guide_scroll.setWidget(self.guide_content)
        root.addWidget(self.guide_scroll, 1)
        root.addWidget(QLabel('Clique no nome de um canal para selecioná-lo. EPG equivalente é sinalizado e pode diferir da transmissão.'))
        self.load_page()

    def filtered(self):
        group = self.category.currentText()
        return [e for e in self.entries if group == 'Todas' or e.group == group]

    def reset_page(self, _=None):
        self.page = 0
        self.load_page()

    def move_page(self, delta):
        self.page += delta
        self.load_page()

    def clear_grid(self):
        while self.guide_layout.count():
            item = self.guide_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.rows.clear()

    def load_page(self, force=False):
        if self.worker is not None and self.worker.isRunning():
            self.info.setText('Aguarde a consulta da página atual terminar…')
            return
        entries = self.filtered()
        self.page = max(0, min(self.page, max(0, (len(entries)-1)//self.page_size)))
        self.page_entries = entries[self.page*self.page_size:(self.page+1)*self.page_size]
        self.page_results = {}
        offset = int(self.owner.preferences.get('epg_offset_minutes', 0))*60
        now = time.time()
        self.anchor = int((now-3600)//1800)*1800
        self.info.setText(f'Canais {self.page*self.page_size+1 if self.page_entries else 0}–{self.page*self.page_size+len(self.page_entries)} de {len(entries)} • ajuste EPG {self.owner.epg_offset.currentText()} • deslize horizontalmente para ver os próximos horários')
        self.clear_grid()
        title = QLabel('CANAL')
        title.setFixedWidth(205)
        self.guide_layout.addWidget(title,0,0)
        header = QWidget()
        header.setFixedSize(1440, 42)
        # Rótulos de meia em meia hora, alinhados com os blocos de programas.
        header_layout = QHBoxLayout(header)
        header_layout.setSpacing(0)
        header_layout.setContentsMargins(0,0,0,0)
        for n in range(16):
            label = QLabel(datetime.fromtimestamp(self.anchor+n*1800).strftime('%H:%M'))
            label.setFixedWidth(90)
            label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            header_layout.addWidget(label)
        self.guide_layout.addWidget(header,0,1)
        for row, entry in enumerate(self.page_entries,1):
            channel = QPushButton(entry.name[:35])
            channel.setFixedSize(205,62)
            channel.setToolTip('Selecionar ' + entry.name)
            channel.clicked.connect(lambda checked=False, e=entry: self.open_channel(e))
            self.guide_layout.addWidget(channel,row,0)
            timeline = EpgTimelineRow()
            timeline.configure([],self.anchor,offset)
            self.guide_layout.addWidget(timeline,row,1)
            self.rows[str(entry.stream_id)] = (channel,timeline)
        self.guide_layout.setRowStretch(len(self.page_entries)+1,1)
        if not self.owner.xtream:
            self.info.setText('O guia requer uma fonte Xtream Codes conectada.')
            return
        cache = {} if force else self.owner.epg_cache
        self.worker = MultiEpgLoader(self.owner.xtream,self.page_entries,cache)
        self.worker.received.connect(self.update_channel)
        self.worker.finished.connect(self.load_finished)
        self.worker.start()
        self.previous.setEnabled(False)
        self.next.setEnabled(False)
        self.reload.setEnabled(False)
        self.category.setEnabled(False)

    def update_channel(self, sid, programs):
        if sid not in self.rows:
            return
        self.page_results[sid] = programs
        self.owner.epg_cache[sid] = (time.time(),programs)
        self.render_rows()

    def render_rows(self):
        # Somente nomes normalizados idênticos podem compartilhar uma grade.
        # A fonte é explicitamente indicada para não apresentar suposições como dados oficiais.
        for entry in self.page_entries:
            sid = str(entry.stream_id)
            if sid not in self.page_results:
                continue
            programs = self.page_results[sid]
            source = None
            if not programs:
                key = epg_equivalence_key(entry.name)
                for other in self.page_entries:
                    other_sid = str(other.stream_id)
                    candidate = self.page_results.get(other_sid)
                    if other_sid != sid and candidate and epg_equivalence_key(other.name) == key:
                        programs = candidate
                        source = other.name
                        break
            button,timeline = self.rows[sid]
            offset = int(self.owner.preferences.get('epg_offset_minutes',0))*60
            timeline.configure(programs,self.anchor,offset)
            if source:
                button.setText('≈ ' + entry.name[:31])
                button.setToolTip(f'EPG de canal equivalente: {source}. A programação pode diferir.')
                timeline.setToolTip(f'Programação de {source} (equivalente; não confirmada para {entry.name}).')
            elif not programs:
                button.setToolTip('O provedor não informou EPG para este canal.')
                timeline.setToolTip('Sem programação disponível para este canal.')
            else:
                button.setToolTip('Selecionar ' + entry.name)

    def load_finished(self):
        self.worker = None
        self.render_rows()
        self.category.setEnabled(True)
        self.reload.setEnabled(True)
        self.previous.setEnabled(self.page > 0)
        self.next.setEnabled((self.page+1)*self.page_size < len(self.filtered()))

    def open_channel(self, entry):
        # A transmissão deve iniciar mesmo se o canal estiver fora da página
        # atualmente renderizada do catálogo (carregamento progressivo).
        if not entry.url:
            QMessageBox.warning(self, 'Canal indisponível',
                                'Este canal não possui endereço de reprodução.')
            return
        self.accept()
        self.owner.switch_section('TV')
        # Selecionar no catálogo é opcional: não deve impedir a reprodução.
        for row in range(self.owner.cards.count()):
            item = self.owner.cards.item(row)
            if item and item.data(Qt.ItemDataRole.UserRole) == entry:
                self.owner.cards.setCurrentItem(item)
                self.owner.cards.scrollToItem(item)
                break
        self.owner.remember_play(entry)
        self.owner.play_url(entry.url, entry.name)
        # play_url usa o item selecionado para construir o contexto. Para
        # canais fora dos primeiros itens, registrar o canal real escolhido.
        if self.owner.playback_context:
            self.owner.playback_context['section'] = 'TV'
            self.owner.playback_context['catalog_section'] = 'TV'
            self.owner.playback_context['entry_key'] = self.owner.entry_key(entry)

    def closeEvent(self, event):
        if self.worker is not None and self.worker.isRunning():
            self.worker.requestInterruption()
            self.worker.received.disconnect(self.update_channel)
            self.worker.finished.disconnect(self.load_finished)
            self.worker.setParent(self.owner)
            self.owner._multi_epg_closing_workers = getattr(self.owner,'_multi_epg_closing_workers',[])
            self.owner._multi_epg_closing_workers.append(self.worker)
            self.worker.finished.connect(self.worker.deleteLater)
        super().closeEvent(event)

