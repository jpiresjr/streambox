"""Operações da janela: profile."""
from PySide6.QtCore import QTimer
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog
from PySide6.QtWidgets import QGridLayout
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QListWidgetItem
from PySide6.QtWidgets import QMessageBox
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QVBoxLayout
from interface.config import APP_DIR
from interface.config import PROFILES_FILE
from interface.config import PROFILE_DATA_DIR
from storage import atomic_private_json
from widgets import readable_input_dialog
import storage
import time
import uuid


class ProfileMixin:
    PROFILE_AVATARS = ('🎬', '⭐', '🎮', '🚀', '🎧', '🌈', '⚽', '🐱')

    def read_profiles(self):
        return storage.read_profiles(APP_DIR)

    def active_profile(self):
        return next(p for p in self.profiles if p['id'] == self.active_profile_id)

    def save_profiles(self):
        APP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        atomic_private_json(PROFILES_FILE, {'active': self.active_profile_id, 'profiles': self.profiles})

    def profile_file(self, filename):
        return storage.profile_file(APP_DIR, self.active_profile_id, filename)

    def write_profile_json(self, filename, data):
        path = self.profile_file(filename)
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        atomic_private_json(path, data)

    def read_favorites(self):
        return storage.read_favorites(self.profile_file('favorites.json'))

    def save_favorites(self):
        self.write_profile_json('favorites.json', sorted(self.favorites))

    def read_history(self):
        return storage.read_history(self.profile_file('history.json'))

    def read_playback_positions(self):
        return storage.read_dict(self.profile_file('positions.json'))

    def remember_play(self, entry):
        key = self.entry_key(entry)
        self.history = [key] + [x for x in self.history if x != key]
        self.history = self.history[:100]
        self.write_profile_json('history.json', self.history)

    def save_current_position(self, force=False):
        context = self.playback_context
        if not context or context.get('section') == 'TV':
            return
        key = context.get('entry_key')
        if not key:
            return
        if context.get('page') == 'series':
            key += '::' + context.get('title', '')
        length = self.player.get_length()
        current = self.player.get_time()
        if length <= 0 or current < 0:
            return
        # Não gravar o último segundo como ponto de retomada.
        if current >= length - 3000:
            self.playback_positions.pop(key, None)
        else:
            self.playback_positions[key] = {'time': current, 'length': length,
                                            'title': context.get('title', '')}
        now = time.monotonic()
        if force or now - self._last_progress_save >= 10:
            self.write_profile_json('positions.json', self.playback_positions)
            self._last_progress_save = now

    def refresh_profile_ui(self):
        if hasattr(self, 'profile_button'):
            self.profile_button.setText(self.profile_avatar(self.active_profile()) + '  ' + self.profile_name)
        if hasattr(self, 'profile_list'):
            self.profile_list.blockSignals(True)
            self.profile_list.clear()
            for profile in self.profiles:
                item = QListWidgetItem(('✓  ' if profile['id'] == self.active_profile_id else '   ') + self.profile_avatar(profile) + '  ' + profile['name'])
                item.setData(Qt.ItemDataRole.UserRole, profile['id'])
                self.profile_list.addItem(item)
                if profile['id'] == self.active_profile_id:
                    self.profile_list.setCurrentItem(item)
            self.profile_list.blockSignals(False)
        if hasattr(self, 'account_profile_label'):
            self.account_profile_label.setText('Perfil ativo: ' + self.profile_name)

    def create_profile(self):
        name, ok = readable_input_dialog(self, 'Novo perfil', 'Nome do perfil:')
        name = name.strip() if ok else ''
        if not name:
            return
        if len(name) > 32:
            QMessageBox.warning(self, 'Perfil', 'Use no máximo 32 caracteres.')
            return
        if len(self.profiles) >= 8:
            QMessageBox.warning(self, 'Perfis', 'Limite de 8 perfis atingido.')
            return
        profile = {'id': uuid.uuid4().hex, 'name': name, 'avatar': '🎬'}
        self.profiles.append(profile)
        self.save_profiles()
        self.switch_profile(profile['id'])

    def rename_profile(self):
        item = self.profile_list.currentItem()
        if item is None:
            return
        profile = next((p for p in self.profiles if p['id'] == item.data(Qt.ItemDataRole.UserRole)), None)
        if profile is None:
            return
        name, ok = readable_input_dialog(self, 'Renomear perfil', 'Novo nome:', text=profile['name'])
        name = name.strip() if ok else ''
        if not name or len(name) > 32:
            return
        profile['name'] = name
        self.profile_name = self.active_profile()['name']
        self.save_profiles()
        self.refresh_profile_ui()

    def delete_profile(self):
        item = self.profile_list.currentItem()
        if item is None or len(self.profiles) <= 1:
            QMessageBox.information(self, 'Perfis', 'É necessário manter pelo menos um perfil.')
            return
        profile_id = item.data(Qt.ItemDataRole.UserRole)
        if profile_id == '0' * 32:
            QMessageBox.information(self, 'Perfis', 'O perfil original não pode ser excluído; você pode renomeá-lo.')
            return
        profile = next((p for p in self.profiles if p['id'] == profile_id), None)
        if QMessageBox.question(self, 'Excluir perfil',
                f'Excluir o perfil "{profile["name"]}" e seus favoritos e histórico?') != QMessageBox.StandardButton.Yes:
            return
        if profile_id == self.active_profile_id:
            self.switch_profile(next(p['id'] for p in self.profiles if p['id'] != profile_id))
        self.profiles = [p for p in self.profiles if p['id'] != profile_id]
        self.save_profiles()
        import shutil
        shutil.rmtree(PROFILE_DATA_DIR / profile_id, ignore_errors=True)
        self.refresh_profile_ui()

    def switch_profile(self, profile_id):
        if profile_id == self.active_profile_id:
            self.refresh_profile_ui()
            return
        if profile_id not in {p['id'] for p in self.profiles}:
            return
        self.save_current_position(force=True)
        self.stop()
        self.active_profile_id = profile_id
        self.profile_name = self.active_profile()['name']
        self.favorites = self.read_favorites()
        self.history = self.read_history()
        self.playback_positions = self.read_playback_positions()
        self.save_profiles()
        self.home_dirty = True
        self.refresh_profile_ui()
        self.switch_section('Início')
        self.statusBar().showMessage('Perfil ativo: ' + self.profile_name)

    def profile_avatar(self, profile):
        avatar = profile.get('avatar', '🎬')
        return avatar if avatar in self.PROFILE_AVATARS else '🎬'

    def edit_profile_avatar(self):
        item = self.profile_list.currentItem() if hasattr(self, 'profile_list') else None
        if item is None:
            return
        profile = next((p for p in self.profiles if p['id'] == item.data(Qt.ItemDataRole.UserRole)), None)
        if profile is None:
            return
        avatar, ok = readable_input_dialog(self, 'Avatar do perfil', 'Escolha um avatar:', items=list(self.PROFILE_AVATARS))
        if ok:
            profile['avatar'] = avatar
            self.save_profiles()
            self.refresh_profile_ui()

    def startup_profile_selection(self):
        # Evita carregar a lista do provedor antes de escolher o perfil.
        if self.choose_profile(startup=True):
            QTimer.singleShot(200, self.autoconnect_last_source)
        else:
            self.close()

    def choose_profile(self, startup=False):
        dialog = QDialog(self)
        dialog.setWindowTitle('STREAMBOX • Quem está assistindo?')
        dialog.setMinimumWidth(530)
        dialog.setStyleSheet('''
            QDialog {background:#101014; color:white;}
            QLabel#profileTitle {font-size:27px; font-weight:800; color:white;}
            QPushButton#profileCard {background:#23232b; border:2px solid #34343f;
                border-radius:14px; padding:12px; text-align:center;
                font-size:18px; font-weight:700; min-height:110px;}
            QPushButton#profileCard:hover {border-color:#e50914; background:#30242b;}
        ''')
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(26, 26, 26, 26)
        layout.setSpacing(16)
        title = QLabel('Quem está assistindo?')
        title.setObjectName('profileTitle')
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)
        subtitle = QLabel('Escolha um perfil para acessar seu catálogo e continuar assistindo.')
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setWordWrap(True)
        layout.addWidget(subtitle)
        grid = QGridLayout()
        grid.setSpacing(12)
        selected = {'id': None}
        def select(pid):
            selected['id'] = pid
            dialog.accept()
        for index, profile in enumerate(self.profiles):
            avatar = self.profile_avatar(profile)
            button = QPushButton(f'{avatar}\n\n{profile["name"]}')
            button.setObjectName('profileCard')
            button.setToolTip('Entrar como ' + profile['name'])
            button.clicked.connect(lambda _=False, pid=profile['id']: select(pid))
            grid.addWidget(button, index // 3, index % 3)
        if len(self.profiles) < 8:
            add = QPushButton('＋\n\nAdicionar perfil')
            add.setObjectName('profileCard')
            add.clicked.connect(lambda: select('__new__'))
            index = len(self.profiles)
            grid.addWidget(add, index // 3, index % 3)
        layout.addLayout(grid)
        if not startup:
            close = QPushButton('Cancelar')
            close.clicked.connect(dialog.reject)
            layout.addWidget(close)
        result = dialog.exec()
        if result != QDialog.DialogCode.Accepted:
            return False
        if selected['id'] == '__new__':
            self.create_profile()
        elif selected['id']:
            self.switch_profile(selected['id'])
        return True

