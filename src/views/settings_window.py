"""Unified settings window for general preferences and the active server."""

import os
import uuid
from datetime import datetime
from typing import Optional

from PySide6.QtGui import QIntValidator, QTextOption
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QStackedWidget,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from src.config.settings import Settings, SettingsConfig
from src.controllers.destination_profile_controller import (
    DestinationProfileController,
)
from src.models.errors import (
    ConfigurationSaveError,
    InvalidConfigurationError,
    IPAddressValidationError,
    PathValidationError,
    SSHKeyValidationError,
)
from src.utils.constants import (
    CONN_TYPE_ADB,
    CONN_TYPE_KEY,
    CONN_TYPE_SSH,
    DEFAULT_REMOTE_BASE_DIR,
    SOFTWARE_NAME,
)
from src.utils.logging_signal import logger
from src.views.dialogs.destination_profiles_dialog import DestinationProfilesWidget
from src.widgets.connection_form_widget import ConnectionFormWidget
from src.widgets.toggle_switch import ToggleSwitch


class SettingsWindow(QDialog):
    """Settings dialog with a sidebar and focused settings pages."""

    def __init__(
        self,
        settings: Settings,
        server_id: Optional[str] = None,
        initial_tab: Optional[str] = None,
        initial_server_tab: Optional[str] = None,
        create_new_server: bool = False,
        destination_profile_controller: Optional[DestinationProfileController] = None,
    ) -> None:
        super().__init__()
        self.setWindowTitle(f"{SOFTWARE_NAME} - Settings")
        self.setMinimumSize(800, 620)

        self.settings = settings
        self.destination_profile_controller = destination_profile_controller
        if self.destination_profile_controller is None:
            from src.services.destination_profile_service import (
                DestinationProfileService,
            )

            self.destination_profile_controller = DestinationProfileController(
                DestinationProfileService(settings)
            )
        self.server_id = (
            None
            if create_new_server
            else server_id or settings.config.current_server_id or None
        )
        self.create_new_server = create_new_server
        self.server_config = {}

        if self.server_id:
            self.server_config = settings.get_server(self.server_id) or {}
            self.server_config = self.server_config.copy()
            for secret_field in (
                "password",
                "key_passphrase",
                "jellyfin_api_key",
                "qbittorrent_password",
            ):
                secret = settings.get_server_secret(self.server_id, secret_field)
                if secret:
                    self.server_config[secret_field] = secret

        self.server_name_input = None

        # Main layout
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Settings navigation and content
        body = QWidget()
        body_layout = QHBoxLayout(body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.setSpacing(0)

        sidebar = QFrame()
        sidebar.setObjectName("settings_sidebar")
        sidebar.setFixedWidth(172)
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(12, 18, 12, 12)
        sidebar_layout.setSpacing(8)

        sidebar_title = QLabel("Settings")
        sidebar_title.setObjectName("settings_nav_title")
        sidebar_layout.addWidget(sidebar_title)

        self.settings_navigation = QListWidget()
        self.settings_navigation.setObjectName("settings_navigation_list")
        self.settings_navigation.setAccessibleName("Settings sections")
        self.settings_navigation.setSpacing(2)
        sidebar_layout.addWidget(self.settings_navigation, stretch=1)

        self.settings_pages = QStackedWidget()
        self.settings_navigation.currentRowChanged.connect(
            self.settings_pages.setCurrentIndex
        )

        body_layout.addWidget(sidebar)
        body_layout.addWidget(self.settings_pages, stretch=1)

        self._setup_general_page()
        self._setup_server_page()
        self._setup_destinations_page()
        self._setup_appearance_page()

        selected_section = {
            "Server & Torrents": "Server",
        }.get(initial_tab or "General", initial_tab or "General")
        for index in range(self.settings_navigation.count()):
            if self.settings_navigation.item(index).text() == selected_section:
                self.settings_navigation.setCurrentRow(index)
                break
        if initial_server_tab:
            for index in range(self.server_tabs.count()):
                if self.server_tabs.tabText(index) == initial_server_tab:
                    self.server_tabs.setCurrentIndex(index)
                    break

        main_layout.addWidget(body, stretch=1)
        self._setup_footer(main_layout)

    def _add_settings_page(self, title: str, page: QWidget) -> None:
        """Add a settings page and its matching sidebar item."""
        self.settings_navigation.addItem(title)
        self.settings_pages.addWidget(page)
        if self.settings_navigation.currentRow() < 0:
            self.settings_navigation.setCurrentRow(0)

    # ------------------------------------------------------------------
    # Server Section
    # ------------------------------------------------------------------
    def _setup_server_page(self) -> None:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.server_tabs = QTabWidget()
        self.server_tabs.setDocumentMode(True)
        self.server_tabs.addTab(self._build_connection_page(), "Connection")
        self.server_tabs.addTab(self._build_transfer_page(), "Transfer")
        self.server_tabs.addTab(self._build_jellyfin_page(), "Jellyfin")
        self.server_tabs.addTab(self._build_qbittorrent_page(), "qBittorrent")
        layout.addWidget(self.server_tabs)
        self._add_settings_page("Server", page)

    @staticmethod
    def _new_server_form_page() -> tuple[QScrollArea, QVBoxLayout]:
        """Create a scrollable page with consistent form spacing."""
        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(content)
        return scroll, layout

    def _build_connection_page(self) -> QScrollArea:
        scroll, layout = self._new_server_form_page()

        layout.addWidget(self._section_heading("Server Connection"))
        layout.addWidget(QLabel("Server name"))
        self.server_name_input = QLineEdit(self.server_config.get("name", ""))
        self.server_name_input.setPlaceholderText("e.g., Living Room Server")
        layout.addWidget(self.server_name_input)

        # Connection form widget (handles SSH/ADB fields + test)
        config = (
            {CONN_TYPE_KEY: CONN_TYPE_SSH}
            if self.create_new_server
            else self.server_config
        ) or {
            CONN_TYPE_KEY: CONN_TYPE_SSH,
            "username": self.settings.username,
            "host": self.settings.host,
            "ssh_port": self.settings.ssh_port,
            "ssh_key_path": self.settings.ssh_key_path,
            "remote_base_dir": self.settings.remote_base_dir,
            "password": self.settings.get_server_secret("", "password") or "",
            "key_passphrase": self.settings.get_server_secret("", "key_passphrase")
            or "",
        }
        self.connection_form = ConnectionFormWidget(config=config)
        layout.addWidget(self.connection_form)
        layout.addStretch()
        return scroll

    def _build_transfer_page(self) -> QScrollArea:
        scroll, layout = self._new_server_form_page()

        layout.addWidget(self._section_heading("Transfer Behavior"))

        # Per-server download directory
        dl_row = QHBoxLayout()
        dl_row.setSpacing(8)
        self.server_download_dir_input = QLineEdit(
            self.server_config.get("download_directory", "")
        )
        self.server_download_dir_input.setPlaceholderText(
            "Leave empty to use global setting"
        )
        dl_row.addWidget(QLabel("Download to:"))
        dl_row.addWidget(self.server_download_dir_input)
        layout.addLayout(dl_row)

        # Per-server file extension filter
        layout.addWidget(QLabel("File Extension Filter"))
        self.server_filter_input = QLineEdit(
            self.server_config.get("extension_filter", "")
        )
        self.server_filter_input.setPlaceholderText(
            "e.g., .mp4, .mkv, .avi (leave empty for all)"
        )
        layout.addWidget(self.server_filter_input)

        # Per-server: move to trash after transfer
        self.server_delete_after_combo = QComboBox()
        self.server_delete_after_combo.addItem("Use General default", None)
        self.server_delete_after_combo.addItem("Move to Trash", True)
        self.server_delete_after_combo.addItem("Keep source files", False)
        delete_val = self.server_config.get("delete_after_transfer")
        delete_index = self.server_delete_after_combo.findData(delete_val)
        self.server_delete_after_combo.setCurrentIndex(
            delete_index if delete_index >= 0 else 0
        )
        row = QHBoxLayout()
        row.addWidget(QLabel("Local files after transfer"))
        row.addStretch()
        row.addWidget(self.server_delete_after_combo)
        layout.addLayout(row)

        self.server_activity_history_checkbox = ToggleSwitch()
        history_val = self.server_config.get("activity_history_enabled")
        if history_val is None:
            self.server_activity_history_checkbox.setChecked(True)
        else:
            self.server_activity_history_checkbox.setChecked(bool(history_val))
        row = QHBoxLayout()
        row.addWidget(QLabel("Save to Activity History"))
        row.addStretch()
        row.addWidget(self.server_activity_history_checkbox)
        layout.addLayout(row)

        layout.addStretch()
        return scroll

    def _build_jellyfin_page(self) -> QScrollArea:
        scroll, layout = self._new_server_form_page()

        layout.addWidget(self._section_heading("Jellyfin Library Scans"))
        info = QLabel(
            "Optional. FileSling can request a library scan after transfers or "
            "torrent downloads complete."
        )
        info.setObjectName("secondary_label")
        info.setWordWrap(True)
        layout.addWidget(info)

        # Jellyfin library refresh after completed uploads
        self.jellyfin_enabled_checkbox = ToggleSwitch()
        self.jellyfin_enabled_checkbox.setChecked(
            bool(self.server_config.get("jellyfin_enabled", False))
        )
        row = QHBoxLayout()
        row.addWidget(QLabel("Scan after uploads and torrents"))
        row.addStretch()
        row.addWidget(self.jellyfin_enabled_checkbox)
        layout.addLayout(row)

        self.jellyfin_url_input = QLineEdit(self.server_config.get("jellyfin_url", ""))
        self.jellyfin_url_input.setPlaceholderText("http://jellyfin-host:8096")
        layout.addWidget(QLabel("Jellyfin server URL"))
        layout.addWidget(self.jellyfin_url_input)

        self.jellyfin_api_key_input = QLineEdit(
            self.server_config.get("jellyfin_api_key", "")
        )
        self.jellyfin_api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.jellyfin_api_key_input.setPlaceholderText("Jellyfin API key")
        layout.addWidget(QLabel("Jellyfin API key"))
        layout.addWidget(self.jellyfin_api_key_input)

        jellyfin_hint = QLabel(
            "FileSling requests a scan after upload batches and monitored "
            "torrent downloads complete."
        )
        jellyfin_hint.setObjectName("secondary_label")
        jellyfin_hint.setWordWrap(True)
        layout.addWidget(jellyfin_hint)
        layout.addStretch()
        return scroll

    def _build_qbittorrent_page(self) -> QScrollArea:
        scroll, layout = self._new_server_form_page()

        layout.addWidget(self._section_heading("Remote Torrent Downloads"))
        info = QLabel(
            "Optional. FileSling uses qBittorrent running on this SSH server to "
            "download torrent data directly to the server."
        )
        info.setObjectName("secondary_label")
        info.setWordWrap(True)
        layout.addWidget(info)

        self.qbittorrent_port_input = QLineEdit(
            str(self.server_config.get("qbittorrent_webui_port", 8080))
        )
        self.qbittorrent_port_input.setPlaceholderText("8080")
        self.qbittorrent_port_input.setMaxLength(5)
        self.qbittorrent_port_input.setValidator(
            QIntValidator(1, 65535, self.qbittorrent_port_input)
        )
        layout.addWidget(QLabel("Web UI port"))
        layout.addWidget(self.qbittorrent_port_input)

        self.qbittorrent_username_input = QLineEdit(
            self.server_config.get("qbittorrent_username", "admin")
        )
        self.qbittorrent_username_input.setPlaceholderText("admin")
        layout.addWidget(QLabel("Web UI username"))
        layout.addWidget(self.qbittorrent_username_input)

        self.qbittorrent_password_input = QLineEdit(
            self.server_config.get("qbittorrent_password", "")
        )
        self.qbittorrent_password_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.qbittorrent_password_input.setPlaceholderText(
            "qBittorrent Web UI password"
        )
        layout.addWidget(QLabel("Web UI password"))
        layout.addWidget(self.qbittorrent_password_input)

        self.qbittorrent_path_input = QLineEdit(
            self.server_config.get("qbittorrent_download_path", "")
        )
        self.qbittorrent_path_input.setPlaceholderText(
            "Optional default, for example /media/movies"
        )
        layout.addWidget(QLabel("Default download folder on the server"))
        layout.addWidget(self.qbittorrent_path_input)

        self.qbittorrent_auto_remove_checkbox = ToggleSwitch()
        self.qbittorrent_auto_remove_checkbox.setChecked(
            bool(self.server_config.get("qbittorrent_auto_remove_completed", False))
        )
        auto_remove_row = QHBoxLayout()
        auto_remove_row.addWidget(QLabel("Remove completed FileSling jobs"))
        auto_remove_row.addStretch()
        auto_remove_row.addWidget(self.qbittorrent_auto_remove_checkbox)
        layout.addLayout(auto_remove_row)

        auto_remove_hint = QLabel(
            "Removes the qBittorrent job at 100% and keeps downloaded files. "
            "Seeding stops. Applies to torrents added through FileSling."
        )
        auto_remove_hint.setObjectName("secondary_label")
        auto_remove_hint.setWordWrap(True)
        layout.addWidget(auto_remove_hint)

        torrent_hint = QLabel(
            "FileSling sends torrent jobs through the verified SSH connection. "
            "The Web UI password is stored in the OS credential store."
        )
        torrent_hint.setObjectName("secondary_label")
        torrent_hint.setWordWrap(True)
        layout.addWidget(torrent_hint)

        layout.addStretch()
        return scroll

    # ------------------------------------------------------------------
    # General Tab
    # ------------------------------------------------------------------
    def _setup_general_page(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        # Transfer behavior
        layout.addWidget(self._section_heading("Transfer Behavior"))

        self.delete_after_transfer_checkbox = ToggleSwitch()
        self.delete_after_transfer_checkbox.setChecked(
            self.settings.delete_after_transfer
        )
        row = QHBoxLayout()
        row.addWidget(QLabel("Move local files to Trash after successful transfer"))
        row.addStretch()
        row.addWidget(self.delete_after_transfer_checkbox)
        layout.addLayout(row)

        info = QLabel(
            "This is the default behavior. A server can override it in Server → Transfer."
        )
        info.setObjectName("secondary_label")
        info.setWordWrap(True)
        layout.addWidget(info)

        # Download directory
        layout.addWidget(self._section_heading("Download Directory"))
        download_row = QHBoxLayout()
        download_row.setSpacing(8)
        self.download_dir_input = QLineEdit(self.settings.download_directory)
        self.download_dir_input.setPlaceholderText("~/Downloads")
        download_row.addWidget(self.download_dir_input)

        browse_btn = QPushButton("Browse")
        browse_btn.setMaximumWidth(80)
        browse_btn.clicked.connect(self._browse_download_dir)
        download_row.addWidget(browse_btn)
        layout.addLayout(download_row)
        layout.addSpacing(10)

        self.reveal_in_finder_checkbox = ToggleSwitch()
        self.reveal_in_finder_checkbox.setChecked(
            self.settings.config.reveal_in_finder_after_download
        )
        row = QHBoxLayout()
        row.addWidget(QLabel("Open in Finder after download"))
        row.addStretch()
        row.addWidget(self.reveal_in_finder_checkbox)
        layout.addLayout(row)

        self.notify_checkbox = ToggleSwitch()
        self.notify_checkbox.setChecked(
            self.settings.config.notify_on_transfer_complete
        )
        row = QHBoxLayout()
        row.addWidget(QLabel("Notify when transfers complete"))
        row.addStretch()
        row.addWidget(self.notify_checkbox)
        layout.addLayout(row)

        self.notify_sound_checkbox = ToggleSwitch()
        self.notify_sound_checkbox.setChecked(self.settings.config.notify_sound)
        row = QHBoxLayout()
        row.addWidget(QLabel("Play sound on completion"))
        row.addStretch()
        row.addWidget(self.notify_sound_checkbox)
        layout.addLayout(row)

        self.prevent_sleep_checkbox = ToggleSwitch()
        self.prevent_sleep_checkbox.setChecked(
            self.settings.config.prevent_sleep_during_transfer
        )
        self.prevent_sleep_checkbox.setToolTip(
            "When enabled, your Mac won't go to sleep while uploads,\n"
            "downloads, or conversions are active."
        )
        row = QHBoxLayout()
        row.addWidget(QLabel("Prevent sleep during transfers"))
        row.addStretch()
        row.addWidget(self.prevent_sleep_checkbox)
        layout.addLayout(row)

        # Hide NFO files
        self.hide_nfo_checkbox = ToggleSwitch()
        self.hide_nfo_checkbox.setChecked(self.settings.config.hide_nfo_files)
        self.hide_nfo_checkbox.setToolTip(
            "When enabled, .nfo sidecar files are hidden in the file browser.\n"
            "They still exist on the server and Jellyfin still reads them."
        )
        row = QHBoxLayout()
        row.addWidget(QLabel("Hide .nfo metadata files in explorer"))
        row.addStretch()
        row.addWidget(self.hide_nfo_checkbox)
        layout.addLayout(row)

        # Detail panel
        self.detail_panel_checkbox = ToggleSwitch()
        self.detail_panel_checkbox.setChecked(self.settings.config.show_detail_panel)
        self.detail_panel_checkbox.setToolTip(
            "Show the file info panel on the right side of the explorer.\n"
            "You can always toggle it with ⌘I."
        )
        row = QHBoxLayout()
        row.addWidget(QLabel("Show detail panel on startup"))
        row.addStretch()
        row.addWidget(self.detail_panel_checkbox)
        layout.addLayout(row)

        # Skip patterns
        layout.addWidget(self._section_heading("Skip Patterns"))
        self.skip_patterns_input = QTextEdit(
            ", ".join(sorted(self.settings.skip_patterns))
        )
        self.skip_patterns_input.setMaximumHeight(80)
        self.skip_patterns_input.setAcceptRichText(False)
        self.skip_patterns_input.setWordWrapMode(QTextOption.WrapMode.WordWrap)
        self.skip_patterns_input.setPlaceholderText(".DS_Store, Thumbs.db, ._*")
        layout.addWidget(self.skip_patterns_input)

        info = QLabel("Hidden files (starting with .) are automatically skipped.")
        info.setObjectName("secondary_label")
        layout.addWidget(info)

        # IMDb / OMDb metadata lookup
        layout.addWidget(self._section_heading("Metadata Lookup"))

        self.omdb_api_key_input = QLineEdit(self.settings.omdb_api_key)
        self.omdb_api_key_input.setPlaceholderText("OMDb API key (primary)")
        self.omdb_api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.omdb_api_key_input.setToolTip(
            "Primary source for metadata lookups by IMDb ID.\n"
            "Get a free key at https://www.omdbapi.com/apikey.aspx"
        )
        omdb_row = QHBoxLayout()
        omdb_row.addWidget(QLabel("OMDb key:"))
        omdb_row.addWidget(self.omdb_api_key_input, stretch=1)
        layout.addLayout(omdb_row)

        self.tmdb_api_key_input = QLineEdit(self.settings.tmdb_api_key)
        self.tmdb_api_key_input.setPlaceholderText("TMDB API key (fallback, optional)")
        self.tmdb_api_key_input.setEchoMode(QLineEdit.EchoMode.Password)
        self.tmdb_api_key_input.setToolTip(
            "Fallback used when OMDb has no record for an IMDb ID\n"
            "(common for brand-new episodes).\n"
            "Get a free key at https://www.themoviedb.org/settings/api"
        )
        tmdb_row = QHBoxLayout()
        tmdb_row.addWidget(QLabel("TMDB key:"))
        tmdb_row.addWidget(self.tmdb_api_key_input, stretch=1)
        layout.addLayout(tmdb_row)

        info = QLabel(
            'Enables "Fetch from IMDb" when editing metadata. OMDb is tried '
            "first; TMDB is used as a fallback for titles OMDb doesn't have yet."
        )
        info.setObjectName("secondary_label")
        info.setWordWrap(True)
        layout.addWidget(info)

        layout.addStretch()
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(tab)
        self._add_settings_page("General", scroll)

    @staticmethod
    def _section_heading(text: str) -> QLabel:
        heading = QLabel(text)
        heading.setObjectName("section_header")
        return heading

    def _setup_appearance_page(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        layout.addWidget(QLabel("Appearance"))

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Follow System", "system")
        self.theme_combo.addItem("Light", "light")
        self.theme_combo.addItem("Dark", "dark")

        current_theme = self.settings.config.theme_mode
        index = self.theme_combo.findData(current_theme)
        self.theme_combo.setCurrentIndex(index if index >= 0 else 0)
        self.theme_combo.currentIndexChanged.connect(self._on_theme_changed)
        layout.addWidget(self.theme_combo)

        info = QLabel("Theme applies immediately.")
        info.setObjectName("secondary_label")
        layout.addWidget(info)

        # Export / Import
        layout.addWidget(QLabel(""))
        layout.addWidget(QLabel("Configuration"))

        export_import_row = QHBoxLayout()
        export_btn = QPushButton("Export Settings")
        export_btn.clicked.connect(self._export_settings)
        export_import_row.addWidget(export_btn)

        import_btn = QPushButton("Import Settings")
        import_btn.clicked.connect(self._import_settings)
        export_import_row.addWidget(import_btn)
        layout.addLayout(export_import_row)

        info = QLabel("Export your config to share between machines.")
        info.setObjectName("secondary_label")
        layout.addWidget(info)

        layout.addStretch()
        self._add_settings_page("Appearance", tab)

    def _setup_destinations_page(self) -> None:
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(12)

        info = QLabel(
            "Save reusable connections, destination folders, duplicate handling, "
            "and Jellyfin scan behavior."
        )
        info.setObjectName("secondary_label")
        info.setWordWrap(True)
        layout.addWidget(info)

        if self.destination_profile_controller is not None:
            profile_editor = DestinationProfilesWidget(
                self.settings, self.destination_profile_controller
            )
            layout.addWidget(profile_editor, stretch=1)

        self._add_settings_page("Destinations", tab)

    def _on_theme_changed(self, index: int) -> None:
        """Apply theme immediately when user changes the dropdown."""
        from PySide6.QtWidgets import QApplication

        from src.utils.theme import apply_theme

        theme_mode = self.theme_combo.currentData()
        app = QApplication.instance()
        if app:
            apply_theme(app, theme_mode)

    def _browse_download_dir(self) -> None:
        """Open folder picker for download directory."""
        from PySide6.QtWidgets import QFileDialog

        current = self.download_dir_input.text() or os.path.expanduser("~/Downloads")
        folder = QFileDialog.getExistingDirectory(
            self, "Select Download Folder", current
        )
        if folder:
            self.download_dir_input.setText(folder)

    def _export_settings(self) -> None:
        """Export settings to a JSON file."""
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Export Settings",
            os.path.expanduser(f"~/{SOFTWARE_NAME}_settings.json"),
            "JSON Files (*.json)",
        )
        if not path:
            return

        try:
            self.settings.export_config(path)
            logger.success(f"Settings exported to: {path}")
            QMessageBox.information(
                self, "Export Complete", f"Settings exported to:\n{path}"
            )
        except Exception as e:
            QMessageBox.critical(
                self, "Export Failed", f"Failed to export settings:\n{e}"
            )

    def _import_settings(self) -> None:
        """Import settings from a JSON file."""
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(
            self,
            "Import Settings",
            os.path.expanduser("~"),
            "JSON Files (*.json)",
        )
        if not path:
            return

        try:
            config_data = self.settings.read_config_file(path)

            # Validate before applying
            SettingsConfig.from_json(config_data)
            self.settings.save_config(config_data)

            # Reload config in-place so all existing references stay valid
            self.settings.reload_config(config_data)

            logger.success(f"Settings imported from: {path}")
            QMessageBox.information(
                self,
                "Import Complete",
                "Settings imported successfully.\n\n"
                f"Please restart {SOFTWARE_NAME} for all changes to take effect.",
            )
            self.accept()
        except Exception as e:
            QMessageBox.critical(
                self, "Import Failed", f"Failed to import settings:\n{e}"
            )

    # ------------------------------------------------------------------
    # Footer
    # ------------------------------------------------------------------
    def _setup_footer(self, layout: QVBoxLayout) -> None:
        footer = QFrame()
        footer.setObjectName("settings_footer")
        footer_layout = QHBoxLayout(footer)
        footer_layout.setSpacing(8)
        footer_layout.setContentsMargins(16, 8, 16, 12)

        test_btn = QPushButton("Test Connection")
        test_btn.clicked.connect(self._test_connection)
        footer_layout.addWidget(test_btn)
        footer_layout.addWidget(self.connection_form.status_label, stretch=1)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)

        save_btn = QPushButton("Save")
        save_btn.setObjectName("primary_btn")
        save_btn.clicked.connect(self.save_settings)

        footer_layout.addWidget(cancel_btn)
        footer_layout.addWidget(save_btn)
        layout.addWidget(footer)

    def _test_connection(self) -> None:
        """Delegate test connection to the connection form widget."""
        if hasattr(self, "connection_form"):
            self.connection_form.test_connection()

    # ------------------------------------------------------------------
    # Save
    # ------------------------------------------------------------------
    def save_settings(self) -> None:
        if not self._save_server_config():
            return
        if not self._save_global_settings():
            return
        self.accept()

    def _save_server_config(self) -> bool:
        if not self.server_id:
            self.server_id = str(uuid.uuid4())[:8]

        server_name = (
            self.server_name_input.text().strip()
            if self.server_name_input
            else f"Server {self.server_id}"
        )
        if not server_name:
            QMessageBox.warning(self, "Missing Name", "Please enter a server name.")
            return False

        try:
            config = self.connection_form.get_config()
            config["name"] = server_name
            existing_config = self.settings.get_server(self.server_id) or {}
            config["bookmarks"] = existing_config.get("bookmarks", [])
            config["default_bookmark"] = existing_config.get("default_bookmark", "")

            if config.get(CONN_TYPE_KEY) == CONN_TYPE_SSH:
                config["password"] = self.connection_form.password_input.text()
                config["key_passphrase"] = self.connection_form.passphrase_input.text()
            else:
                config["password"] = ""
                config["key_passphrase"] = ""

            # Per-server settings
            if hasattr(self, "server_download_dir_input"):
                dl_dir = self.server_download_dir_input.text().strip()
                if dl_dir:
                    config["download_directory"] = dl_dir
            if hasattr(self, "server_filter_input"):
                ext_filter = self.server_filter_input.text().strip()
                if ext_filter:
                    config["extension_filter"] = ext_filter
            if hasattr(self, "server_delete_after_combo"):
                delete_override = self.server_delete_after_combo.currentData()
                if delete_override is None:
                    config.pop("delete_after_transfer", None)
                else:
                    config["delete_after_transfer"] = bool(delete_override)
            if hasattr(self, "server_activity_history_checkbox"):
                config["activity_history_enabled"] = (
                    self.server_activity_history_checkbox.isChecked()
                )
            if hasattr(self, "jellyfin_enabled_checkbox"):
                config["jellyfin_enabled"] = self.jellyfin_enabled_checkbox.isChecked()
                config["jellyfin_url"] = self.jellyfin_url_input.text().strip()
                config["jellyfin_api_key"] = self.jellyfin_api_key_input.text().strip()
                if config["jellyfin_enabled"] and not (
                    config["jellyfin_url"] and config["jellyfin_api_key"]
                ):
                    QMessageBox.warning(
                        self,
                        "Jellyfin Settings Incomplete",
                        "Enter the Jellyfin server URL and API key, or turn off library scans.",
                    )
                    return False

            if hasattr(self, "qbittorrent_port_input"):
                port_text = self.qbittorrent_port_input.text().strip()
                try:
                    webui_port = int(port_text)
                except ValueError:
                    QMessageBox.warning(
                        self,
                        "Invalid qBittorrent Port",
                        "Enter a Web UI port between 1 and 65535.",
                    )
                    return False
                if not 1 <= webui_port <= 65535:
                    QMessageBox.warning(
                        self,
                        "Invalid qBittorrent Port",
                        "Enter a Web UI port between 1 and 65535.",
                    )
                    return False
                config["qbittorrent_webui_port"] = webui_port
                config["qbittorrent_username"] = (
                    self.qbittorrent_username_input.text().strip()
                )
                config["qbittorrent_password"] = self.qbittorrent_password_input.text()
                config["qbittorrent_download_path"] = (
                    self.qbittorrent_path_input.text().strip()
                )
                config["qbittorrent_auto_remove_completed"] = (
                    self.qbittorrent_auto_remove_checkbox.isChecked()
                )
                if (
                    config["qbittorrent_password"]
                    and not config["qbittorrent_username"]
                ):
                    QMessageBox.warning(
                        self,
                        "qBittorrent Settings Incomplete",
                        "Enter the qBittorrent Web UI username when saving a password.",
                    )
                    return False

            # Validate SSH config
            if config.get(CONN_TYPE_KEY) == CONN_TYPE_SSH:
                SettingsConfig.from_json(
                    {
                        **config,
                        "skip_patterns": list(self.settings.skip_patterns),
                    }
                )
            elif config.get(CONN_TYPE_KEY) == CONN_TYPE_ADB and not config.get(
                "device_id"
            ):
                QMessageBox.warning(
                    self, "No Device", "Please connect and select a device."
                )
                return False

            self.settings.add_server(self.server_id, config)
            if self.server_id == self.settings.config.current_server_id:
                self.settings.load_server(self.server_id)
            logger.success(f"Server '{server_name}' saved")
            return True

        except (
            IPAddressValidationError,
            SSHKeyValidationError,
            PathValidationError,
        ) as e:
            QMessageBox.warning(self, "Validation Error", f"{e.message}")
            return False
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to save:\n{str(e)}")
            return False

    def _save_global_settings(self) -> bool:
        try:
            conn_config = self.connection_form.get_config()

            # Keep the legacy active-connection fields aligned with the server
            # currently being edited, without replacing them when editing a
            # different saved server.
            if (
                self.server_id
                and self.settings.config.current_server_id
                and self.server_id != self.settings.config.current_server_id
            ):
                conn_config = {
                    "username": self.settings.username,
                    "host": self.settings.host,
                    "ssh_key_path": self.settings.ssh_key_path,
                    "ssh_port": self.settings.ssh_port,
                    "remote_base_dir": self.settings.remote_base_dir,
                }

            self.settings.set_global_secret(
                "omdb_api_key", self.omdb_api_key_input.text().strip()
            )
            self.settings.set_global_secret(
                "tmdb_api_key", self.tmdb_api_key_input.text().strip()
            )

            config_data = {
                "servers": self.settings.config.servers,
                "current_server_id": self.settings.config.current_server_id,
                "default_server_id": self.settings.config.default_server_id,
                "destination_profiles": self.settings.config.destination_profiles,
                "active_destination_profile_id": (
                    self.settings.config.active_destination_profile_id
                ),
                "username": conn_config.get("username", ""),
                "host": conn_config.get("host", ""),
                "ssh_key_path": conn_config.get("ssh_key_path", ""),
                "ssh_port": conn_config.get("ssh_port", 22),
                "remote_base_dir": conn_config.get(
                    "remote_base_dir", DEFAULT_REMOTE_BASE_DIR
                ),
                "delete_after_transfer": self.delete_after_transfer_checkbox.isChecked(),
                "download_directory": self.download_dir_input.text().strip()
                or os.path.expanduser("~/Downloads"),
                "reveal_in_finder_after_download": self.reveal_in_finder_checkbox.isChecked(),
                "notify_on_transfer_complete": self.notify_checkbox.isChecked(),
                "notify_sound": self.notify_sound_checkbox.isChecked(),
                "hide_nfo_files": self.hide_nfo_checkbox.isChecked(),
                "show_detail_panel": self.detail_panel_checkbox.isChecked(),
                "prevent_sleep_during_transfer": self.prevent_sleep_checkbox.isChecked(),
                "bookmarks": self.settings.config.bookmarks,
                "skip_patterns": [
                    f.strip()
                    for f in self.skip_patterns_input.toPlainText().split(",")
                    if f.strip()
                ],
                "theme_mode": self.theme_combo.currentData(),
                "max_parallel_transfers": self.settings.config.max_parallel_transfers,
                "omdb_api_key": "",
                "tmdb_api_key": "",
                "last_modified": datetime.now().strftime("%Y-%m-%d %I:%M:%S %p"),
            }

            SettingsConfig.from_json(config_data)
            self.settings.save_config(config_data)

            # Reload config in-place so all existing references stay valid
            self.settings.reload_config(config_data)

            logger.success("Settings saved")
            return True

        except (
            IPAddressValidationError,
            SSHKeyValidationError,
            PathValidationError,
        ) as e:
            QMessageBox.warning(self, "Validation Error", f"{e.message}")
            return False
        except (InvalidConfigurationError, ConfigurationSaveError) as e:
            QMessageBox.critical(self, "Save Failed", f"{e.message}")
            return False
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to save:\n{str(e)}")
            return False
