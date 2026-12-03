"""Operações da janela: sources."""
from PySide6.QtCore import QSize
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox
from PySide6.QtWidgets import QComboBox
from PySide6.QtWidgets import QDialog
from PySide6.QtWidgets import QDialogButtonBox
from PySide6.QtWidgets import QFileDialog
from PySide6.QtWidgets import QFormLayout
from PySide6.QtWidgets import QHBoxLayout
from PySide6.QtWidgets import QLabel
from PySide6.QtWidgets import QLineEdit
from PySide6.QtWidgets import QListWidget
from PySide6.QtWidgets import QListWidgetItem
from PySide6.QtWidgets import QMenu
from PySide6.QtWidgets import QMessageBox
from PySide6.QtWidgets import QPushButton
from PySide6.QtWidgets import QScrollArea
from PySide6.QtWidgets import QVBoxLayout
from PySide6.QtWidgets import QWidget
from interface.config import ACCOUNTS_FILE
from interface.config import APP_DIR
from interface.config import KEYRING_SERVICE
from interface.config import PREFERENCES_FILE
from pathlib import Path
from playlist import parse_m3u
from provider import safe_public_error
from provider import validate_server
from provider import xtream_from_m3u_url
from storage import atomic_private_json
from urllib.parse import urlparse
from widgets import EyeButton
from widgets import XtreamDialog
from widgets import readable_input_dialog
from workers import Loader
import json
import keyring
import storage
import uuid


class SourcesMixin:
    def start_loader(self, mode, args, on_success):
        if self.worker is not None and self.worker.isRunning():
            QMessageBox.information(self, 'Aguarde', 'Uma importação já está em andamento.'); return
        self.statusBar().showMessage('Carregando dados...')
        self.worker = Loader(mode, args)
        self.worker.loaded.connect(on_success)
        self.worker.failed.connect(lambda message: QMessageBox.warning(self, 'Falha ao carregar', message))
        self.worker.failed.connect(lambda _: self.statusBar().showMessage('Falha na consulta.'))
        self.worker.start()

    def import_entries(self, entries):
        if not entries:
            QMessageBox.warning(self, 'Sem conteúdo', 'Nenhum conteúdo válido foi encontrado.'); return
        self.entries = entries
        # Índice de pesquisa calculado uma única vez por importação, sem reprocessar
        # nomes e categorias a cada tecla ou troca de seção.
        self.search_index = {id(e): (e.name + ' ' + e.group).casefold() for e in entries}
        self.section_entries = {kind: [e for e in entries if e.kind == kind]
                                for kind in ('TV', 'Filmes', 'Séries')}
        self.category_groups = {kind: sorted({e.group for e in items}, key=str.casefold)
                                for kind, items in self.section_entries.items()}
        self.epg_cache.clear()
        self.epg_pending = None
        self.home_dirty = True
        self.refresh() if self.section == 'Início' else self.switch_section('Início')
        counts = {kind: sum(e.kind == kind for e in entries) for kind in ('TV', 'Filmes', 'Séries')}
        self.statusBar().showMessage(f"Importados: {counts['TV']} canais, {counts['Filmes']} filmes, {counts['Séries']} séries/títulos.")

    def read_sources(self):
        return storage.read_sources(ACCOUNTS_FILE)

    def persist_sources(self):
        APP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        payload = {'sources': self.saved_sources, 'active': self.active_source_id}
        atomic_private_json(ACCOUNTS_FILE, payload)

    def store_source(self, kind, label, secret, path=None):
        """Secrets are kept in the desktop secret service, never in accounts.json."""
        source_id = uuid.uuid4().hex
        try:
            keyring.set_password(KEYRING_SERVICE, source_id, json.dumps(secret, ensure_ascii=False))
        except Exception:
            QMessageBox.warning(self, 'Armazenamento seguro indisponível',
                'Não foi possível salvar as credenciais no cofre do sistema. Instale e desbloqueie o GNOME Keyring. A lista foi carregada, mas não será salva.')
            return
        record = {'id': source_id, 'kind': kind, 'name': label.strip() or 'Minha lista'}
        if path is not None:
            record['path'] = path
        self.saved_sources.append(record)
        self.active_source_id = source_id
        self.persist_sources()
        self.refresh_account_page()

    def load_source(self, record, auto=False):
        if self.worker is not None and self.worker.isRunning():
            if not auto:
                QMessageBox.information(self, 'Aguarde', 'Há uma importação em andamento.')
            return
        try:
            raw = keyring.get_password(KEYRING_SERVICE, record['id'])
            if not raw:
                raise ValueError('Credenciais não encontradas no cofre do sistema.')
            secret = json.loads(raw)
            kind = record['kind']
            if kind == 'xtream':
                credentials = (secret['server'], secret['user'], secret['password'])
                validate_server(*credentials)
                def finished(entries):
                    self.xtream = credentials
                    self.import_entries(entries)
                    self.activate_source(record['id'])
                self.start_loader('xtream', credentials, finished)
            elif kind == 'm3u':
                url = secret['url']
                def finished(entries):
                    self.xtream = None
                    self.import_entries(entries)
                    self.activate_source(record['id'])
                self.start_loader('m3u', (url,), finished)
            else:
                file_path = secret['path']
                entries = parse_m3u(Path(file_path).read_text(encoding='utf-8-sig', errors='replace'))
                self.xtream = None
                self.import_entries(entries)
                self.activate_source(record['id'])
        except Exception as exc:
            if auto:
                self.statusBar().showMessage('Conexão automática indisponível. Abra Minha Conta para reconectar.')
            else:
                QMessageBox.warning(self, 'Não foi possível conectar',
                    'Verifique o cofre de senhas e os dados da lista. ' + (str(exc) if isinstance(exc, (ValueError, OSError)) else ''))

    def activate_source(self, source_id):
        self.active_source_id = source_id
        self.persist_sources()
        self.refresh_account_page()

    def autoconnect_last_source(self):
        if not self.active_source_id:
            return
        record = next((x for x in self.saved_sources if x['id'] == self.active_source_id), None)
        if record:
            self.load_source(record, auto=True)

    def read_preferences(self):
        return storage.read_dict(PREFERENCES_FILE)

    def save_preferences(self):
        APP_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
        atomic_private_json(PREFERENCES_FILE, self.preferences)
        self.home_dirty = True
        if self.section in ('Início', 'TV', 'Filmes', 'Séries', 'Favoritos'):
            self.refresh()

    def set_preference(self, key, value):
        self.preferences[key] = value
        self.save_preferences()
        if key == 'player_jump_seconds':
            for button_name in ('inline_back', 'inline_forward'):
                button = getattr(self, button_name, None)
                if button is not None:
                    button.update()
            fullscreen = getattr(self, 'fullscreen_window', None)
            if fullscreen is not None:
                for button_name in ('back_button', 'forward_button'):
                    button = getattr(fullscreen, button_name, None)
                    if button is not None:
                        button.update()

    def clear_viewing_history(self):
        reply = QMessageBox.question(self, 'Limpar histórico',
            'Remover todos os itens de Continue de onde parou? Esta ação não pode ser desfeita.',
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
        if reply != QMessageBox.StandardButton.Yes:
            return
        self.history.clear()
        self.playback_positions.clear()
        self.write_profile_json('history.json', [])
        self.write_profile_json('positions.json', {})
        self.home_dirty = True
        self.statusBar().showMessage('Histórico de visualização apagado.')

    def build_preferences_page(self):
        self.preferences_scroll = QScrollArea()
        self.preferences_scroll.setWidgetResizable(True)
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 18, 24, 26)
        layout.setSpacing(12)
        heading = QLabel('⚙  Personalização')
        heading.setStyleSheet('font-size:24px; font-weight:800;')
        layout.addWidget(heading)
        desc = QLabel('As alterações são salvas automaticamente neste computador.')
        desc.setStyleSheet('color:#a8a8b0;')
        layout.addWidget(desc)

        def section(title):
            label = QLabel(title)
            label.setStyleSheet('font-size:18px; font-weight:800; color:#f4f4f6; margin-top:14px;')
            layout.addWidget(label)

        def toggle(text, key, default=False):
            check = QCheckBox(text)
            check.setChecked(bool(self.preferences.get(key, default)))
            check.setMinimumHeight(36)
            check.setStyleSheet('QCheckBox {spacing:12px; color:#e2e2e9;} QCheckBox::indicator {width:19px; height:19px;}')
            check.toggled.connect(lambda checked, k=key: self.set_preference(k, checked))
            layout.addWidget(check)

        def choice(text, key, options, default):
            row = QHBoxLayout()
            label = QLabel(text)
            label.setMinimumWidth(260)
            row.addWidget(label, 1)
            combo = QComboBox()
            combo.setMinimumWidth(240)
            combo.addItems(options)
            current = self.preferences.get(key, default)
            index = combo.findText(current)
            combo.setCurrentIndex(max(index, 0))
            combo.currentTextChanged.connect(lambda value, k=key: self.set_preference(k, value))
            row.addWidget(combo)
            layout.addLayout(row)

        section('Geral')
        choice('Abrir o aplicativo em', 'startup_section',
               ['Início', 'TV', 'Filmes', 'Séries', 'Favoritos', 'Minha Conta'], 'Início')
        choice('Formato de hora', 'time_format', ['Automático', '24 horas', '12 horas'], 'Automático')
        choice('Idioma preferido de áudio', 'audio_language',
               ['Automático', 'Português', 'Inglês', 'Espanhol'], 'Automático')
        choice('Idioma preferido das legendas', 'subtitle_language',
               ['Automático', 'Desativado', 'Português', 'Inglês', 'Espanhol'], 'Automático')
        note = QLabel('Idiomas de áudio e legendas serão aplicados ao reprodutor em uma etapa futura.')
        note.setWordWrap(True)
        note.setStyleSheet('color:#92929f; font-size:12px;')
        layout.addWidget(note)

        for kind, title in [('tv','TV ao vivo'), ('filmes','Filmes'), ('séries','Séries')]:
            section(title)
            toggle('Mostrar favoritos primeiro', kind + '_favorites_first')
            choice('Ordenação do catálogo', kind + '_order',
                   ['Original', 'Nome (A–Z)', 'Nome (Z–A)'], 'Original')
        section('Histórico e início')
        toggle('Mostrar Continue de onde parou na página inicial', 'show_recent', True)
        clear = QPushButton('🗑  Limpar histórico de visualização')
        clear.setStyleSheet('QPushButton {color:#ff7c89; background:#242027; padding:12px; border-radius:8px;}')
        clear.clicked.connect(self.clear_viewing_history)
        layout.addWidget(clear)
        layout.addStretch()
        self.preferences_scroll.setWidget(root)
        self.pages.addWidget(self.preferences_scroll)

    def build_video_settings_page(self):
        self.video_settings_scroll = QScrollArea()
        self.video_settings_scroll.setWidgetResizable(True)
        root = QWidget()
        layout = QVBoxLayout(root)
        layout.setContentsMargins(24, 18, 24, 28)
        layout.setSpacing(15)
        title = QLabel('▷  Configurações do Reprodutor de Vídeo')
        title.setStyleSheet('font-size:24px; font-weight:800;')
        layout.addWidget(title)
        desc = QLabel('Motor de reprodução: libVLC. As alterações são salvas automaticamente.')
        desc.setStyleSheet('color:#a8a8b0;')
        layout.addWidget(desc)

        def heading(value):
            label = QLabel(value)
            label.setStyleSheet('font-size:18px; font-weight:800; margin-top:12px;')
            layout.addWidget(label)

        def choice(label, key, options, default):
            row = QHBoxLayout()
            name = QLabel(label)
            row.addWidget(name, 1)
            combo = QComboBox()
            combo.setMinimumWidth(260)
            combo.addItems(options)
            combo.setCurrentText(str(self.preferences.get(key, default)))
            combo.currentTextChanged.connect(lambda value, k=key: self.set_preference(k, value))
            row.addWidget(combo)
            layout.addLayout(row)

        def toggle(label, key, default):
            check = QCheckBox(label)
            check.setChecked(bool(self.preferences.get(key, default)))
            check.setMinimumHeight(38)
            check.toggled.connect(lambda checked, k=key: self.set_preference(k, checked))
            layout.addWidget(check)

        heading('Reprodução')
        choice('Duração do salto', 'player_jump_seconds', ['5', '10', '15', '30'], '10')
        choice('Buffer de rede', 'player_buffer',
               ['Baixo (300 ms)', 'Equilibrado (1000 ms)', 'Alto (3000 ms)', 'Máximo (5000 ms)'],
               'Equilibrado (1000 ms)')
        note = QLabel('O buffer será aplicado ao iniciar o próximo vídeo ou canal. Valores maiores podem reduzir interrupções, mas aumentam a espera.')
        note.setWordWrap(True)
        note.setStyleSheet('color:#92929f; font-size:12px;')
        layout.addWidget(note)
        heading('Identificação do servidor')
        layout.addWidget(QLabel('User-Agent personalizado (opcional)'))
        agent = QLineEdit()
        agent.setPlaceholderText('Padrão do libVLC')
        agent.setText(str(self.preferences.get('player_user_agent', '')))
        agent.editingFinished.connect(lambda: self.set_preference('player_user_agent', agent.text().strip()))
        layout.addWidget(agent)
        clear = QPushButton('Limpar User-Agent personalizado')
        clear.clicked.connect(lambda: (agent.clear(), self.set_preference('player_user_agent', '')))
        layout.addWidget(clear)
        heading('Controles e aparência')
        choice('Ocultar controles após', 'player_controls_seconds', ['2', '3', '5', '10'], '3')
        toggle('Mostrar controles ao mover o mouse', 'player_mouse_controls', True)
        toggle('Ajustar volume com a roda do mouse', 'player_wheel_volume', False)
        toggle('Lembrar volume de reprodução', 'player_remember_volume', True)
        toggle('Iniciar reprodução em tela cheia', 'player_start_fullscreen', False)
        layout.addStretch()
        self.video_settings_scroll.setWidget(root)
        self.pages.addWidget(self.video_settings_scroll)

    def build_account_page(self):
        self.account_page = QWidget()
        layout = QVBoxLayout(self.account_page)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(16)
        title = QLabel('◉  Perfis de usuário')
        title.setStyleSheet('font-size:24px; font-weight:800;')
        layout.addWidget(title)
        self.account_profile_label = QLabel('Perfil ativo: ' + self.profile_name)
        layout.addWidget(self.account_profile_label)
        self.profile_list = QListWidget()
        self.profile_list.setMaximumHeight(165)
        layout.addWidget(self.profile_list)
        profile_actions = QHBoxLayout()
        for label, callback in [('＋ Novo perfil', self.create_profile),
                                ('✓ Ativar perfil', lambda: self.switch_profile(self.profile_list.currentItem().data(Qt.ItemDataRole.UserRole)) if self.profile_list.currentItem() else None),
                                ('✎ Renomear', self.rename_profile), ('☺ Avatar', self.edit_profile_avatar), ('✕ Excluir', self.delete_profile)]:
            button = QPushButton(label)
            button.clicked.connect(callback)
            profile_actions.addWidget(button)
        layout.addLayout(profile_actions)
        self.refresh_profile_ui()
        info = QLabel('As listas ficam salvas neste computador. Senhas e URLs privadas ficam no cofre de senhas do Ubuntu.')
        info.setWordWrap(True)
        info.setStyleSheet('color:#a8a8b0;')
        layout.addWidget(info)
        row = QHBoxLayout()
        for text, action in [('＋ Xtream', self.open_xtream), ('＋ URL M3U', self.open_url), ('＋ Arquivo M3U', self.open_file)]:
            button = QPushButton(text)
            button.clicked.connect(action)
            row.addWidget(button)
        row.addStretch()
        layout.addLayout(row)
        layout.addWidget(QLabel('MINHAS LISTAS'))
        self.source_list = QListWidget()
        self.source_list.setSpacing(5)
        self.source_list.setStyleSheet('QListWidget { background:#19191f; border:1px solid #292933; border-radius:12px; padding:7px; } QListWidget::item { border:none; }')
        layout.addWidget(self.source_list, 1)
        actions = QHBoxLayout()
        for text, action in [('▶  Conectar', self.connect_selected_source),
                             ('✎  Editar', self.edit_selected_source),
                             ('⟳  Atualizar', self.update_selected_source),
                             ('✕  Excluir', self.remove_selected_source)]:
            button = QPushButton(text)
            button.clicked.connect(action)
            actions.addWidget(button)
        actions.addStretch()
        layout.addLayout(actions)
        self.pages.addWidget(self.account_page)
        self.refresh_account_page()

    def refresh_account_page(self):
        if not hasattr(self, 'source_list'):
            return
        selected = self.source_list.currentItem()
        selected_id = selected.data(Qt.ItemDataRole.UserRole) if selected else None
        self.source_list.clear()
        for record in self.saved_sources:
            kind_label = {'xtream': 'Xtream Codes', 'm3u': 'URL M3U', 'file': 'Arquivo M3U'}[record['kind']]
            active = record['id'] == self.active_source_id
            item = QListWidgetItem()
            item.setData(Qt.ItemDataRole.UserRole, record['id'])
            item.setSizeHint(QSize(350, 65))
            self.source_list.addItem(item)
            cell = QWidget()
            cell.setStyleSheet('background:#24242c; border-radius:8px;')
            row = QHBoxLayout(cell)
            row.setContentsMargins(14, 7, 9, 7)
            info = QVBoxLayout()
            title = QLabel(record['name'] + ('   ● ATIVA' if active else ''))
            title.setStyleSheet('color:#ffffff; font-weight:700; font-size:13px;' if not active else 'color:#ff4055; font-weight:800; font-size:13px;')
            subtitle = QLabel(kind_label)
            subtitle.setStyleSheet('color:#aaaab5; font-size:11px;')
            info.addWidget(title); info.addWidget(subtitle)
            row.addLayout(info, 1)
            menu_button = QPushButton('⋯')
            menu_button.setToolTip('Ações desta lista')
            menu_button.setFixedSize(36, 36)
            menu_button.setStyleSheet('QPushButton {background:#33333e; color:white; font-size:22px; border-radius:8px;} QPushButton:hover {background:#ae0d22;}')
            menu_button.clicked.connect(lambda checked=False, source_id=record['id'], button=menu_button: self.show_source_menu(source_id, button))
            row.addWidget(menu_button)
            self.source_list.setItemWidget(item, cell)
            if record['id'] == selected_id or (selected_id is None and active):
                self.source_list.setCurrentItem(item)

    def show_source_menu(self, source_id, button):
        for index in range(self.source_list.count()):
            item = self.source_list.item(index)
            if item.data(Qt.ItemDataRole.UserRole) == source_id:
                self.source_list.setCurrentItem(item)
                break
        menu = QMenu(button)
        menu.addAction('▶  Conectar', self.connect_selected_source)
        menu.addAction('⟳  Atualizar', self.update_selected_source)
        menu.addAction('✎  Editar', self.edit_selected_source)
        menu.addSeparator()
        menu.addAction('✕  Excluir', self.remove_selected_source)
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    def edit_selected_source(self):
        record = self.selected_source()
        if not record:
            return
        try:
            raw = keyring.get_password(KEYRING_SERVICE, record['id'])
            if not raw:
                raise ValueError('Credenciais não encontradas no cofre do sistema.')
            secret = json.loads(raw)
        except Exception:
            QMessageBox.warning(self, 'Cofre de senhas', 'Não foi possível ler os dados desta lista no cofre do Ubuntu.')
            return
        dialog = QDialog(self)
        dialog.setWindowTitle('Editar lista IPTV')
        dialog.setMinimumWidth(560)
        dialog.resize(600, 280)
        form = QFormLayout(dialog)
        name_input = QLineEdit(record['name'])
        form.addRow('Nome da lista', name_input)
        fields = {}
        if record['kind'] == 'xtream':
            keys = [('server', 'Servidor'), ('user', 'Usuário'), ('password', 'Senha')]
        elif record['kind'] == 'm3u':
            keys = [('url', 'URL M3U')]
        else:
            keys = [('path', 'Caminho do arquivo')]
        for key, label in keys:
            field = QLineEdit(str(secret.get(key, '')))
            if key == 'password':
                field.setEchoMode(QLineEdit.EchoMode.Password)
                password_row = QWidget(dialog)
                password_layout = QHBoxLayout(password_row)
                password_layout.setContentsMargins(0, 0, 0, 0)
                password_layout.setSpacing(6)
                password_layout.addWidget(field, 1)
                reveal_button = EyeButton(password_row)
                reveal_button.toggled.connect(
                    lambda checked, password_field=field: password_field.setEchoMode(
                        QLineEdit.EchoMode.Normal if checked else QLineEdit.EchoMode.Password))
                password_layout.addWidget(reveal_button)
                form.addRow(label, password_row)
            else:
                form.addRow(label, field)
            fields[key] = field
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Save).setText('Salvar alterações')
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        name = name_input.text().strip()
        updated = {key: field.text().strip() for key, field in fields.items()}
        if not name or any(not value for value in updated.values()):
            QMessageBox.warning(self, 'Dados incompletos', 'Preencha todos os campos.')
            return
        try:
            if record['kind'] == 'xtream':
                validate_server(updated['server'], updated['user'], updated['password'])
            elif record['kind'] == 'm3u' and urlparse(updated['url']).scheme not in ('http', 'https'):
                raise ValueError('Informe uma URL HTTP ou HTTPS válida.')
            elif record['kind'] == 'file' and not Path(updated['path']).is_file():
                raise ValueError('O arquivo M3U informado não foi encontrado.')
            keyring.set_password(KEYRING_SERVICE, record['id'], json.dumps(updated, ensure_ascii=False))
        except ValueError as exc:
            QMessageBox.warning(self, 'Dados inválidos', str(exc))
            return
        except Exception:
            QMessageBox.warning(self, 'Cofre de senhas', 'Não foi possível salvar as alterações no cofre do Ubuntu.')
            return
        record['name'] = name
        self.persist_sources()
        self.refresh_account_page()
        self.statusBar().showMessage('Lista atualizada. Use Conectar ou Atualizar para carregar os novos dados.')

    def update_selected_source(self):
        record = self.selected_source()
        if record:
            self.statusBar().showMessage('Atualizando catálogo da lista selecionada...')
            self.load_source(record)

    def selected_source(self):
        item = self.source_list.currentItem()
        if not item:
            QMessageBox.information(self, 'Minha Conta', 'Selecione uma lista.')
            return None
        return next((x for x in self.saved_sources if x['id'] == item.data(Qt.ItemDataRole.UserRole)), None)

    def connect_selected_source(self):
        record = self.selected_source()
        if record:
            self.load_source(record)

    def rename_selected_source(self):
        record = self.selected_source()
        if not record:
            return
        name, ok = readable_input_dialog(self, 'Renomear lista', 'Nome da lista:', text=record['name'])
        if ok and name.strip():
            record['name'] = name.strip()
            self.persist_sources()
            self.refresh_account_page()

    def remove_selected_source(self):
        record = self.selected_source()
        if not record:
            return
        if QMessageBox.question(self, 'Excluir lista', f"Excluir '{record['name']}' deste computador?") != QMessageBox.StandardButton.Yes:
            return
        try:
            keyring.delete_password(KEYRING_SERVICE, record['id'])
        except keyring.errors.PasswordDeleteError:
            pass
        except Exception:
            QMessageBox.warning(self, 'Cofre de senhas', 'Não foi possível apagar o segredo do cofre. Confira o GNOME Keyring.')
            return
        self.saved_sources = [x for x in self.saved_sources if x['id'] != record['id']]
        if self.active_source_id == record['id']:
            self.active_source_id = None
        self.persist_sources()
        self.refresh_account_page()

    def open_xtream(self):
        dialog = XtreamDialog(self)
        if dialog.exec() != QDialog.DialogCode.Accepted: return
        server, user, password = dialog.server.text().strip(), dialog.username.text().strip(), dialog.password.text()
        dialog.password.clear()
        try: validate_server(server, user, password)
        except ValueError as exc:
            QMessageBox.warning(self, 'Dados inválidos', str(exc)); return
        def finished(entries):
            self.xtream = (server, user, password)
            self.import_entries(entries)
            self.store_source('xtream', f'Xtream · {urlparse(server).hostname}',
                              {'server': server, 'user': user, 'password': password})
        self.start_loader('xtream', (server, user, password), finished)

    def open_url(self):
        dialog = QDialog(self)
        dialog.setWindowTitle('Adicionar lista por URL M3U')
        dialog.resize(620, 190)
        layout = QVBoxLayout(dialog)
        label = QLabel('Cole a URL completa da sua lista M3U ou M3U Plus.')
        label.setWordWrap(True)
        layout.addWidget(label)
        url_input = QLineEdit()
        url_input.setPlaceholderText('http://servidor/get.php?username=...&password=...&type=m3u_plus')
        url_input.setClearButtonEnabled(True)
        layout.addWidget(url_input)
        tip = QLabel('A URL pode conter credenciais. Ela será salva no cofre de senhas do Ubuntu para conexão automática e não será exibida no log.')
        tip.setWordWrap(True)
        tip.setStyleSheet('color:#a8a8b0;')
        layout.addWidget(tip)
        actions = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        actions.button(QDialogButtonBox.StandardButton.Ok).setText('Carregar lista')
        actions.accepted.connect(dialog.accept)
        actions.rejected.connect(dialog.reject)
        layout.addWidget(actions)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        url = url_input.text().strip()
        url_input.clear()
        if urlparse(url).scheme not in ('http', 'https'):
            QMessageBox.warning(self, 'URL inválida', 'Informe uma URL HTTP ou HTTPS completa.')
            return
        try:
            credentials = xtream_from_m3u_url(url)
        except ValueError as exc:
            QMessageBox.warning(self, 'URL inválida', str(exc))
            return
        if credentials:
            # /get.php pode responder 404 mesmo quando /player_api.php funciona.
            # Reutilizar o carregador Xtream existente, inclusive fallback GET -> POST.
            def finished(entries):
                self.xtream = credentials
                self.import_entries(entries)
                self.store_source('xtream', f'Xtream · {urlparse(credentials[0]).hostname}',
                                  {'server': credentials[0], 'user': credentials[1], 'password': credentials[2]})
            self.start_loader('xtream', credentials, finished)
        else:
            # URLs M3U nao Xtream continuam usando a importacao original.
            def finished(entries):
                self.xtream = None
                self.import_entries(entries)
                self.store_source('m3u', f'M3U · {urlparse(url).hostname}', {'url': url})
            self.start_loader('m3u', (url,), finished)

    def open_file(self):
        name, _ = QFileDialog.getOpenFileName(self, 'Abrir playlist', '', 'Playlists (*.m3u *.m3u8);;Todos (*)')
        if name:
            try:
                entries = parse_m3u(Path(name).read_text(encoding='utf-8-sig', errors='replace'))
                if not entries:
                    QMessageBox.warning(self, 'Sem conteúdo', 'Nenhum conteúdo válido foi encontrado.')
                    return
                self.xtream = None
                self.import_entries(entries)
                self.store_source('file', Path(name).stem, {'path': str(Path(name).resolve())})
            except OSError:
                QMessageBox.warning(self, 'Arquivo', 'Não foi possível abrir o arquivo.')
            except ValueError as exc:
                QMessageBox.warning(self, 'Arquivo', safe_public_error(exc))

