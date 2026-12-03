"""Ponto de entrada do Streambox."""
import sys

from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication
from shiboken6 import isValid

from interface.window import Window


def main():
    app = QApplication(sys.argv)
    app.setStyle('Fusion')
    win = Window()
    win.showMaximized()
    result = app.exec()
    # Destruir a janela enquanto a aplicação Qt ainda existe.
    if isValid(win):
        win.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    return result


if __name__ == '__main__':
    sys.exit(main())
