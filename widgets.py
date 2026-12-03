"""Componentes reutilizáveis da interface do Streambox."""
from PySide6.QtCore import Qt, QSize, QTimer, QRect, QEvent, QPropertyAnimation, QEasingCurve
from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor, QFont, QLinearGradient, QCursor, QPen
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QFrame,
    QInputDialog, QLineEdit, QListWidget, QPushButton, QStyledItemDelegate, QStyle,
    QVBoxLayout, QWidget)


class EyeButton(QPushButton):
    """Ícone vetorial para não depender de glifos ausentes no Linux."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFixedSize(38, 34)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Exibir senha')
        self.setAccessibleName('Exibir ou ocultar senha')
        self.setStyleSheet('QPushButton {background:#292a34; border:1px solid #40414d; border-radius:7px;} QPushButton:checked {background:#821529;}')
        self.toggled.connect(lambda checked: self.setToolTip('Ocultar senha' if checked else 'Exibir senha'))

    def paintEvent(self, event):
        super().paintEvent(event)
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QPainterPath
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor('#f5f5f7'), 1.9, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        cx, cy = self.width()/2, self.height()/2
        path = QPainterPath(QPointF(cx-10, cy))
        path.cubicTo(cx-5, cy-8, cx+5, cy-8, cx+10, cy)
        path.cubicTo(cx+5, cy+8, cx-5, cy+8, cx-10, cy)
        painter.drawPath(path)
        painter.setBrush(QColor('#f5f5f7'))
        painter.drawEllipse(QPointF(cx, cy), 3, 3)
        if not self.isChecked():
            painter.setPen(QPen(QColor('#292a34'), 4))
            painter.drawLine(QPointF(cx-10, cy+9), QPointF(cx+10, cy-9))
            painter.setPen(QPen(QColor('#f5f5f7'), 1.8))
            painter.drawLine(QPointF(cx-10, cy+9), QPointF(cx+10, cy-9))
        painter.end()


class ChevronButton(QPushButton):
    """Seta vetorial independente de fonte ou glifos Unicode."""

    def __init__(self, direction, parent=None, seconds_getter=None):
        super().__init__(parent)
        self.direction = direction
        self.seconds_getter = seconds_getter or (lambda: 10)
        self.setText('')
        self.setFixedSize(30, 66)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.setStyleSheet('QPushButton { background: transparent; border: none; }')

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        background = QColor(174, 13, 34, 235) if self.underMouse() else QColor(22, 22, 30, 220)
        painter.setPen(QPen(QColor(115, 115, 130, 145), 1))
        painter.setBrush(background)
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -2, -2), 8, 8)
        painter.setPen(QPen(QColor('#ffffff'), 3, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        cx, cy = self.width() / 2, self.height() / 2
        dx = -1 if self.direction < 0 else 1
        from PySide6.QtCore import QPointF
        painter.drawLine(QPointF(cx - dx * 4, cy - 7), QPointF(cx + dx * 3, cy))
        painter.drawLine(QPointF(cx + dx * 3, cy), QPointF(cx - dx * 4, cy + 7))
        painter.end()

    def enterEvent(self, event):
        self.update()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.update()
        super().leaveEvent(event)


class HorizontalShelf(QListWidget):
    """Carrossel navegável exclusivamente por setas; roda rola a página."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self._hovering = False
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.viewport().installEventFilter(self)
        # Reservar laterais fixas: setas nunca encobrem as capas dos cards.
        self.setViewportMargins(38, 0, 38, 0)
        self.installEventFilter(self)
        # Botões ficam nos corredores laterais, fora da área de cards.
        self._left_arrow = ChevronButton(-1, self)
        self._right_arrow = ChevronButton(1, self)
        for button in (self._left_arrow, self._right_arrow):
            button.installEventFilter(self)
            button.hide()
        self._left_arrow.clicked.connect(lambda: self._scroll_page(-1))
        self._right_arrow.clicked.connect(lambda: self._scroll_page(1))
        self.horizontalScrollBar().valueChanged.connect(self._update_arrows)
        self.horizontalScrollBar().rangeChanged.connect(lambda _min, _max: self._update_arrows())

    def _scroll_page(self, direction):
        """Avança um único card por clique, com animação curta."""
        bar = self.horizontalScrollBar()
        if bar.maximum() <= bar.minimum():
            return
        # O QListWidget pode ter margens e espaçamento diferentes conforme o Qt.
        # Medir os próprios itens evita saltos maiores que um card.
        stride = self.gridSize().width() or 166
        if self.count() > 1:
            first = self.visualItemRect(self.item(0))
            second = self.visualItemRect(self.item(1))
            measured = second.left() - first.left()
            if measured > 0:
                stride = measured
        # O limite é aplicado pelo scrollbar, inclusive no último card.
        start = bar.value()
        target = max(bar.minimum(), min(bar.maximum(), start + direction * stride))
        if target == start:
            return
        if hasattr(self, '_scroll_animation'):
            self._scroll_animation.stop()
        self._scroll_animation = QPropertyAnimation(bar, b'value', self)
        self._scroll_animation.setDuration(190)
        self._scroll_animation.setStartValue(start)
        self._scroll_animation.setEndValue(target)
        self._scroll_animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._scroll_animation.start()
        self._update_arrows()

    def _update_arrows(self):
        bar = self.horizontalScrollBar()
        self._left_arrow.setVisible(self._hovering and bar.value() > bar.minimum())
        self._right_arrow.setVisible(self._hovering and bar.value() < bar.maximum())
        for button in (self._left_arrow, self._right_arrow):
            if button.isVisible():
                button.raise_()

    def _position_arrows(self):
        rect = self.viewport().geometry()
        y = rect.top() + max(0, (rect.height() - self._left_arrow.height()) // 2)
        self._left_arrow.move(max(3, rect.left() - 34), y)
        self._right_arrow.move(min(self.width() - 33, rect.right() + 4), y)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._position_arrows()

    def eventFilter(self, watched, event):
        if watched is self or watched is self.viewport() or watched in (self._left_arrow, self._right_arrow):
            typ = event.type()
            if typ in (QEvent.Type.Enter, QEvent.Type.MouseMove):
                self._hovering = True
                self._update_arrows()
            elif typ == QEvent.Type.Leave:
                # A troca viewport → botão não deve ocultar a seta sob o cursor.
                QTimer.singleShot(0, self._check_hover)
            elif typ == QEvent.Type.Resize and watched is self.viewport():
                self._position_arrows()
        return super().eventFilter(watched, event)

    def _check_hover(self):
        point = self.mapFromGlobal(QCursor.pos())
        self._hovering = self.rect().contains(point)
        self._update_arrows()

    def wheelEvent(self, event):
        # Não consumir a roda: deixa o QScrollArea pai rolar verticalmente.
        event.ignore()


class EpisodeCardDelegate(QStyledItemDelegate):
    """Cards horizontais de episódio; o texto nunca depende da altura da imagem."""
    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        rect = option.rect.adjusted(5, 5, -5, -5)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#35313a' if hovered else '#28212a' if selected else '#202026'))
        painter.drawRoundedRect(rect, 12, 12)
        if selected:
            painter.setPen(QPen(QColor('#e50914'), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(rect.adjusted(1, 1, -1, -1), 11, 11)
        thumb = QRect(rect.x()+8, rect.y()+8, rect.width()-16, 111)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor('#121218'))
        painter.drawRoundedRect(thumb, 7, 7)
        icon = index.data(Qt.ItemDataRole.DecorationRole)
        if isinstance(icon, QIcon) and not icon.isNull():
            pix = icon.pixmap(thumb.size())
            if not pix.isNull():
                scaled = pix.scaled(thumb.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                    Qt.TransformationMode.SmoothTransformation)
                painter.save()
                painter.setClipRect(thumb)
                sx = (scaled.width()-thumb.width())//2
                sy = (scaled.height()-thumb.height())//2
                painter.drawPixmap(thumb.topLeft(), scaled, QRect(sx, sy, thumb.width(), thumb.height()))
                painter.restore()
        # Selo de reprodução discreto no canto inferior da miniatura.
        badge = QRect(thumb.x()+7, thumb.bottom()-29, 26, 23)
        painter.setBrush(QColor(8, 8, 12, 205))
        painter.drawRoundedRect(badge, 6, 6)
        painter.setPen(QColor('#ffffff'))
        font = painter.font(); font.setPixelSize(15); font.setBold(True)
        painter.setFont(font)
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, '▶')
        painter.setPen(QColor('#f3f3f5'))
        font.setPixelSize(13); font.setBold(True)
        painter.setFont(font)
        label = str(index.data(Qt.ItemDataRole.DisplayRole) or '').replace('▶  ', '')
        painter.drawText(QRect(rect.x()+10, thumb.bottom()+7, rect.width()-20, 37),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap, label)
        painter.restore()

    def sizeHint(self, option, index):
        return QSize(230, 178)


def readable_input_dialog(parent, title, label, *, text=None, items=None):
    """Diálogo amplo, com título e campos legíveis no Ubuntu."""
    dialog = QInputDialog(parent)
    dialog.setWindowTitle(title)
    dialog.setLabelText(label)
    dialog.setMinimumSize(560, 190)
    dialog.resize(600, 210)
    dialog.setStyleSheet("""
        QInputDialog { background-color: #19191f; color: #f4f4f6; }
        QLabel { color: #f4f4f6; font-size: 15px; }
        QLineEdit, QComboBox { min-height: 34px; font-size: 15px;
            background: #292932; color: white; border: 1px solid #50505d;
            border-radius: 6px; padding: 3px 10px; }
        QPushButton { min-width: 100px; min-height: 34px; font-size: 14px;
            padding: 4px 12px; }
    """)
    if items is not None:
        dialog.setComboBoxItems(items)
        dialog.setComboBoxEditable(False)
    elif text is not None:
        dialog.setTextValue(text)
    accepted = dialog.exec() == QDialog.DialogCode.Accepted
    return dialog.textValue(), accepted


class XtreamDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle('Adicionar fonte Xtream')
        self.setMinimumWidth(560)
        self.resize(600, 260)
        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.server = QLineEdit(); self.server.setPlaceholderText('http://servidor:porta')
        self.username = QLineEdit()
        self.password = QLineEdit(); self.password.setEchoMode(QLineEdit.EchoMode.Password)
        for label, widget in [('Servidor', self.server), ('Usuário', self.username), ('Senha', self.password)]:
            form.addRow(label, widget)
        layout.addLayout(form)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept); buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)


class HeroFrame(QFrame):
    """Banner com imagem opcional e contraste legível."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.poster = QPixmap()
        self.setMinimumHeight(290)

    def set_poster(self, pixmap):
        self.poster = pixmap if pixmap and not pixmap.isNull() else QPixmap()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.fillRect(self.rect(), QColor('#27202a'))
        if not self.poster.isNull():
            target = self.rect()
            scaled = self.poster.scaled(target.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                        Qt.TransformationMode.SmoothTransformation)
            # Desenha em proporção correta: recorte central, sem deformar o pôster.
            source = scaled.rect()
            source.setX(max(0, (scaled.width() - target.width()) // 2))
            source.setY(max(0, (scaled.height() - target.height()) // 2))
            source.setWidth(min(target.width(), scaled.width()))
            source.setHeight(min(target.height(), scaled.height()))
            painter.drawPixmap(target, scaled, source)
        gradient = QLinearGradient(0, 0, self.width(), 0)
        gradient.setColorAt(0, QColor(9, 9, 14, 248))
        gradient.setColorAt(0.45, QColor(9, 9, 14, 190))
        gradient.setColorAt(1, QColor(9, 9, 14, 35))
        painter.fillRect(self.rect(), gradient)
        painter.end()


class CinemaOverlay(QWidget):
    """Janela translúcida com degradê, acima do vídeo nativo do libVLC."""
    def paintEvent(self, event):
        painter = QPainter(self)
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0.0, QColor(0, 0, 0, 0))
        gradient.setColorAt(0.30, QColor(0, 0, 0, 90))
        gradient.setColorAt(0.68, QColor(0, 0, 0, 195))
        gradient.setColorAt(1.0, QColor(0, 0, 0, 235))
        painter.fillRect(self.rect(), gradient)
        painter.end()


class SeekTenButton(QPushButton):
    """Botão circular de salto que mostra a duração configurada."""
    def __init__(self, direction, parent=None, seconds_getter=None):
        super().__init__(parent)
        self.direction = direction
        self.seconds_getter = seconds_getter or (lambda: 10)
        self.setText('')
        self.setFixedSize(44, 44)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip('Retroceder 10 segundos' if direction < 0 else 'Avançar 10 segundos')
        self.setStyleSheet('QPushButton {background:transparent; border:none; padding:0;}')

    def paintEvent(self, event):
        # O botão tem 38 px no player interno e 44 px na tela cheia.
        # Desenhar em coordenadas normalizadas evita cortes e desalinhamento.
        from PySide6.QtCore import QRectF, QPointF
        from PySide6.QtGui import QPolygonF
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.scale(self.width() / 44.0, self.height() / 44.0)
        active = self.isEnabled()
        ink = QColor(250, 250, 252, 245 if active else 85)
        fill = QColor('#b80b1c') if self.underMouse() and active else QColor(35, 38, 49, 215)
        painter.setPen(QPen(QColor(255, 255, 255, 45 if active else 20), 1))
        painter.setBrush(fill)
        painter.drawEllipse(QRectF(1, 1, 42, 42))

        # Arco amplo, com a ponta da seta fora da área do número.
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(ink, 1.9, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        if self.direction < 0:
            painter.drawArc(QRectF(10, 10, 24, 24), 35 * 16, 285 * 16)
            arrow = [QPointF(8.5, 17), QPointF(16.5, 17.5), QPointF(11.5, 24)]
        else:
            painter.drawArc(QRectF(10, 10, 24, 24), 60 * 16, 285 * 16)
            arrow = [QPointF(35.5, 17), QPointF(27.5, 17.5), QPointF(32.5, 24)]
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(ink)
        painter.drawPolygon(QPolygonF(arrow))

        painter.setPen(ink)
        font = QFont(self.font())
        font.setPixelSize(11)
        font.setBold(True)
        painter.setFont(font)
        painter.drawText(QRectF(11, 15, 22, 16), Qt.AlignmentFlag.AlignCenter, str(self.seconds_getter()))
        painter.end()


class CompactPlayerButton(QPushButton):
    """Ícones vetoriais centralizados, sem depender de glifos do sistema."""
    def __init__(self, symbol, parent=None):
        super().__init__(parent)
        self.symbol = symbol
        self.setText('')
        self.setFixedSize(38, 38)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet('QPushButton {background:transparent; border:none; padding:0;}')

    def setPlaying(self, playing):
        if self.symbol in ('play', 'pause'):
            self.symbol = 'pause' if playing else 'play'
            self.update()

    def paintEvent(self, event):
        from PySide6.QtCore import QPointF, QRectF
        from PySide6.QtGui import QPolygonF
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        active = self.isEnabled()
        fill = QColor('#b20d20') if self.underMouse() and active else QColor('#252733')
        painter.setBrush(fill)
        painter.setPen(QPen(QColor(255, 255, 255, 75 if active else 25), 1))
        painter.drawEllipse(QRectF(1, 1, 36, 36))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(255, 255, 255, 240 if active else 85))
        if self.symbol == 'play':
            painter.drawPolygon(QPolygonF([QPointF(15, 11), QPointF(15, 27), QPointF(27, 19)]))
        elif self.symbol == 'pause':
            painter.drawRoundedRect(QRectF(13, 12, 4, 14), 1, 1)
            painter.drawRoundedRect(QRectF(21, 12, 4, 14), 1, 1)
        elif self.symbol == 'stop':
            painter.drawRoundedRect(QRectF(13, 13, 12, 12), 1.5, 1.5)
        elif self.symbol == 'fullscreen':
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(255,255,255, 240 if active else 85), 2,
                                Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            for a, b, c in [((12,17),(12,12),(17,12)), ((21,12),(26,12),(26,17)),
                            ((12,21),(12,26),(17,26)), ((21,26),(26,26),(26,21))]:
                painter.drawLine(QPointF(*a), QPointF(*b))
                painter.drawLine(QPointF(*b), QPointF(*c))
        painter.end()

