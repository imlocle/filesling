"""Coordinate FileSling UI actions with qBittorrent running over SSH."""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Optional

from PySide6.QtCore import QObject, QThread, QTimer
from PySide6.QtWidgets import QDialog, QMessageBox

from src.config.settings import Settings
from src.models.server_config import ServerConfig
from src.models.torrent import TorrentInfo
from src.models.torrent_file import TorrentFile
from src.services.connection_manager_service import ConnectionManagerService
from src.utils.constants import CONN_TYPE_SSH
from src.utils.logging_signal import logger
from src.utils.qt_worker_lifecycle import retain_qobject_until_destroyed
from src.views.dialogs.torrent_downloads_dialog import TorrentDownloadsDialog
from src.views.dialogs.torrent_files_dialog import TorrentFilesDialog
from src.workers.torrent_operation_worker import TorrentOperationWorker

if TYPE_CHECKING:
    from src.views.main_window import MainWindow


class TorrentDownloadController(QObject):
    """Manage the torrent dialog and background qBittorrent operations."""

    def __init__(
        self,
        view: "MainWindow",
        settings: Settings,
        connection_manager: ConnectionManagerService,
        request_jellyfin_refresh: Callable[[str, Optional[bool]], None],
    ) -> None:
        super().__init__(view)
        self._view = view
        self._settings = settings
        self._connection_manager = connection_manager
        self._request_jellyfin_refresh = request_jellyfin_refresh
        self._dialog: Optional[TorrentDownloadsDialog] = None
        self._thread: Optional[QThread] = None
        self._worker: Optional[TorrentOperationWorker] = None
        self._server_id = ""
        self._jellyfin_override: Optional[bool] = None
        self._webui_port = 8080
        self._webui_username = ""
        self._webui_password = ""
        self._operation = ""
        self._operation_failed = False
        self._refresh_after_operation = False
        self._operation_value = ""
        self._pending_operations: list[tuple[str, str, str, Optional[list[int]]]] = []
        self._has_snapshot = False
        self._previous_progress: dict[str, float] = {}
        self._current_torrents: dict[str, TorrentInfo] = {}
        self._auto_remove_completed = False
        self._auto_remove_pending: set[str] = set()
        self._background_monitor_timer = QTimer(self)
        self._background_monitor_timer.setInterval(10000)
        self._background_monitor_timer.timeout.connect(self._refresh_for_auto_remove)

    def on_connected(self) -> None:
        """Start completion monitoring for the active SSH server, if enabled."""
        server_id = self._settings.config.current_server_id
        if self._dialog is not None and self._server_id != server_id:
            self._dialog.stop_auto_refresh()
            self._dialog.hide()
            self._dialog.deleteLater()
            self._dialog = None
        if self._server_id != server_id:
            self._previous_progress.clear()
            self._current_torrents.clear()
            self._auto_remove_pending.clear()
            self._pending_operations.clear()
            self._has_snapshot = False

        self._server_id = server_id
        config = self._settings.get_server_config(server_id)
        self._auto_remove_completed = bool(
            config and config.is_ssh and config.qbittorrent_auto_remove_completed
        )
        self._webui_username = ""
        self._webui_password = ""
        if config is not None:
            self._webui_port = config.qbittorrent_webui_port
            self._webui_username = config.qbittorrent_username
            self._webui_password = (
                self._settings.get_server_secret(server_id, "qbittorrent_password")
                or ""
            )
        self._jellyfin_override = None
        profile_controller = getattr(self._view, "destination_profile_controller", None)
        profile = (
            profile_controller.get_active_profile() if profile_controller else None
        )
        if profile and profile.server_id == server_id:
            self._jellyfin_override = profile.refresh_jellyfin

        self._sync_refresh_timers()
        if (
            self._auto_remove_completed
            and self._webui_username.strip()
            and self._webui_password
        ) or (self._dialog is not None and self._dialog.isVisible()):
            self.refresh()

    def on_disconnected(self) -> None:
        """Pause qBittorrent polling until the SSH connection returns."""
        self._background_monitor_timer.stop()
        self._pending_operations.clear()
        self._auto_remove_pending.clear()
        if self._dialog is not None:
            self._dialog.stop_auto_refresh()

    def open_dialog(self, explorer_path: str = "") -> None:
        """Open remote torrent controls for the active SSH server."""
        server_id = self._settings.config.current_server_id
        if self._dialog is not None:
            if self._server_id == server_id:
                config = self._settings.get_server_config(server_id)
                password = (
                    self._settings.get_server_secret(server_id, "qbittorrent_password")
                    or ""
                )
                if (
                    config is None
                    or not password
                    or not config.qbittorrent_username.strip()
                ):
                    self._dialog.set_status(
                        "Configure qBittorrent credentials in this SSH server's "
                        "settings."
                    )
                    self._dialog.show()
                    self._dialog.raise_()
                    self._dialog.activateWindow()
                    return
                self._webui_port = config.qbittorrent_webui_port
                self._webui_username = config.qbittorrent_username
                self._webui_password = password
                self._auto_remove_completed = config.qbittorrent_auto_remove_completed
                self._dialog.set_save_path(
                    self._preferred_download_path(server_id, explorer_path, config)
                )
                self._dialog.show()
                self._dialog.raise_()
                self._dialog.activateWindow()
                self._sync_refresh_timers()
                self.refresh()
                return
            if self._thread is not None and self._thread.isRunning():
                QMessageBox.information(
                    self._view,
                    "Torrent Request In Progress",
                    "Wait for the current server's qBittorrent request to finish "
                    "first.",
                )
                return
            self._dialog.stop_auto_refresh()
            self._dialog.deleteLater()
            self._dialog = None

        server = self._settings.get_server(server_id) or {}
        if server.get("connection_type", CONN_TYPE_SSH) != CONN_TYPE_SSH:
            QMessageBox.information(
                self._view,
                "SSH Connection Required",
                "Remote torrent downloads are available for SSH server connections.",
            )
            return
        if (
            not self._connection_manager.is_connected()
            or not self._connection_manager.ssh_client
        ):
            QMessageBox.information(
                self._view,
                "Connect to the Server",
                "Connect to the SSH server before opening remote torrent downloads.",
            )
            return

        config = self._settings.get_server_config(server_id)
        if config is None:
            QMessageBox.warning(
                self._view,
                "Server Not Found",
                "Select a saved SSH server first.",
            )
            return
        password = (
            self._settings.get_server_secret(server_id, "qbittorrent_password") or ""
        )
        if not password or not config.qbittorrent_username.strip():
            from src.views.settings_window import SettingsWindow

            QMessageBox.information(
                self._view,
                "Configure qBittorrent",
                "Enter the qBittorrent Web UI username and password in this "
                "server's settings.",
            )
            settings_dialog = SettingsWindow(
                self._settings,
                server_id=server_id,
                initial_tab="Server",
                initial_server_tab="qBittorrent",
                destination_profile_controller=getattr(
                    self._view, "destination_profile_controller", None
                ),
            )
            result = settings_dialog.exec()
            self._view._populate_destination_combo()
            if result != QDialog.DialogCode.Accepted:
                return
            config = self._settings.get_server_config(server_id)
            password = (
                self._settings.get_server_secret(server_id, "qbittorrent_password")
                or ""
            )
            if (
                config is None
                or not password
                or not config.qbittorrent_username.strip()
            ):
                return

        transport = self._connection_manager.ssh_client.get_transport()
        if transport is None or not transport.is_active():
            QMessageBox.warning(
                self._view,
                "SSH Tunnel Unavailable",
                "Reconnect to the SSH server before opening torrent downloads.",
            )
            return

        if self._server_id != server_id:
            self._previous_progress.clear()
            self._current_torrents.clear()
            self._auto_remove_pending.clear()
            self._has_snapshot = False
        self._server_id = server_id
        self._jellyfin_override = None
        self._webui_port = config.qbittorrent_webui_port
        self._webui_username = config.qbittorrent_username
        self._webui_password = password
        self._auto_remove_completed = config.qbittorrent_auto_remove_completed

        default_path = config.qbittorrent_download_path
        profile_controller = getattr(self._view, "destination_profile_controller", None)
        profile = (
            profile_controller.get_active_profile() if profile_controller else None
        )
        if profile and profile.server_id == server_id:
            default_path = profile.remote_path
            self._jellyfin_override = profile.refresh_jellyfin
        if explorer_path.startswith("/"):
            default_path = explorer_path

        server_name = str(server.get("name") or config.host or server_id)
        dialog = TorrentDownloadsDialog(self._view, server_name, default_path)
        self._dialog = dialog
        dialog.refresh_requested.connect(self.refresh)
        dialog.add_magnet_requested.connect(self.add_magnet)
        dialog.add_file_requested.connect(self.add_torrent_file)
        dialog.files_requested.connect(self.open_files)
        dialog.pause_requested.connect(
            lambda torrent_hash: self._run("pause", torrent_hash)
        )
        dialog.resume_requested.connect(
            lambda torrent_hash: self._run("resume", torrent_hash)
        )
        dialog.remove_requested.connect(
            lambda torrent_hash: self._run("remove", torrent_hash)
        )
        dialog.delete_data_requested.connect(
            lambda torrent_hash: self._run("remove_data", torrent_hash)
        )
        dialog.move_requested.connect(
            lambda torrent_hash, save_path: self._run(
                "set_location", torrent_hash, save_path
            )
        )
        dialog.settings_requested.connect(self.open_server_settings)
        dialog.show()
        self._sync_refresh_timers()
        self.refresh()

    def open_files(self, torrent_hash: str) -> None:
        """Load the selected torrent's file list for editing."""
        self._run("list_files", torrent_hash)

    def _preferred_download_path(
        self, server_id: str, explorer_path: str, config: ServerConfig
    ) -> str:
        if explorer_path.startswith("/"):
            return explorer_path
        profile_controller = getattr(self._view, "destination_profile_controller", None)
        profile = (
            profile_controller.get_active_profile() if profile_controller else None
        )
        if profile and profile.server_id == server_id:
            return profile.remote_path
        return config.qbittorrent_download_path

    def open_server_settings(self) -> None:
        """Open settings for the SSH server used by the torrent dialog."""
        dialog = self._dialog
        if dialog is None or (self._thread is not None and self._thread.isRunning()):
            return

        dialog.stop_auto_refresh()
        self._background_monitor_timer.stop()
        from src.views.settings_window import SettingsWindow

        settings_dialog = SettingsWindow(
            self._settings,
            server_id=self._server_id,
            initial_tab="Server",
            initial_server_tab="qBittorrent",
            destination_profile_controller=getattr(
                self._view, "destination_profile_controller", None
            ),
        )
        result = settings_dialog.exec()
        self._view._populate_destination_combo()
        if result != QDialog.DialogCode.Accepted:
            self._sync_refresh_timers()
            return

        config = self._settings.get_server_config(self._server_id)
        password = (
            self._settings.get_server_secret(self._server_id, "qbittorrent_password")
            or ""
        )
        if config is None:
            dialog.set_status("Could not reload this server's settings.")
            self._sync_refresh_timers()
            return

        self._webui_port = config.qbittorrent_webui_port
        self._webui_username = config.qbittorrent_username
        self._webui_password = password
        self._auto_remove_completed = config.qbittorrent_auto_remove_completed
        self._sync_refresh_timers()
        if not self._webui_username.strip() or not password:
            dialog.set_status(
                "Settings saved. Enter the qBittorrent Web UI username and "
                "password to use remote downloads."
            )
            return

        self.refresh()

    def refresh(self) -> None:
        self._run("list")

    def add_magnet(self, magnet_link: str, save_path: str) -> None:
        self._run("add_magnet", magnet_link, save_path)

    def add_torrent_file(self, torrent_path: str, save_path: str) -> None:
        self._run("add_file", torrent_path, save_path)

    def _sync_refresh_timers(self) -> None:
        dialog = self._dialog
        if self._auto_remove_completed:
            if dialog is not None:
                dialog.stop_auto_refresh()
            if (
                self._connection_manager.is_connected()
                and self._webui_username.strip()
                and self._webui_password
            ):
                self._background_monitor_timer.start()
            else:
                self._background_monitor_timer.stop()
            return

        self._background_monitor_timer.stop()
        if dialog is not None:
            if dialog.isVisible():
                dialog.start_auto_refresh()
            else:
                dialog.stop_auto_refresh()

    def _refresh_for_auto_remove(self) -> None:
        if self._auto_remove_completed and self._connection_manager.is_connected():
            self.refresh()

    def shutdown(self) -> None:
        """Wait for bounded API work before the SSH transport is closed."""
        self._background_monitor_timer.stop()
        if self._dialog is not None:
            self._dialog.stop_auto_refresh()
        if self._thread is not None and self._thread.isRunning():
            if not self._thread.wait(17000):
                logger.warn("Torrent: Stopping a qBittorrent request during shutdown")
                self._thread.terminate()
                self._thread.wait(500)

    def _run(
        self,
        operation: str,
        value: str = "",
        save_path: str = "",
        file_indexes: Optional[list[int]] = None,
    ) -> None:
        dialog = self._dialog
        background_operation = self._auto_remove_completed and operation in (
            "list",
            "auto_remove",
        )
        if dialog is None and not background_operation:
            return
        if self._thread is not None and self._thread.isRunning():
            if operation == "list":
                if self._operation != "list":
                    self._refresh_after_operation = True
            elif (
                self._operation in ("list", "list_files") or operation == "auto_remove"
            ):
                self._pending_operations.append(
                    (operation, value, save_path, file_indexes)
                )
                if dialog is not None:
                    dialog.set_busy(
                        True,
                        "Finishing status refresh. Your request is queued.",
                    )
            return
        ssh_client = self._connection_manager.ssh_client
        transport = ssh_client.get_transport() if ssh_client else None
        if (
            not self._connection_manager.is_connected()
            or transport is None
            or not transport.is_active()
        ):
            if dialog is not None:
                dialog.stop_auto_refresh()
                dialog.set_busy(False)
                dialog.set_status(
                    "SSH connection was lost. Reconnect, then refresh the torrent list."
                )
            return

        self._operation = operation
        self._operation_value = value
        self._operation_failed = False
        self._refresh_after_operation = operation != "list"
        if dialog is not None:
            dialog.set_busy(
                True,
                self._operation_message(operation),
                allow_add=operation == "list",
            )
        self._thread = QThread(self._view)
        self._thread.setObjectName("FileSlingTorrentOperation")
        retain_qobject_until_destroyed(self._thread)
        self._worker = TorrentOperationWorker(
            transport=transport,
            webui_port=self._webui_port,
            username=self._webui_username,
            password=self._webui_password,
            operation=operation,
            value=value,
            save_path=save_path,
            file_indexes=file_indexes,
        )
        retain_qobject_until_destroyed(self._worker)
        self._worker.moveToThread(self._thread)
        self._thread.started.connect(self._worker.run)
        self._worker.result.connect(self._on_result)
        self._worker.error.connect(self._on_error)
        self._worker.done.connect(self._thread.quit)
        self._thread.finished.connect(self._worker.deleteLater)
        self._thread.finished.connect(self._on_thread_finished)
        self._thread.start()

    def _on_result(self, result: object) -> None:
        dialog = self._dialog
        if self._operation == "list" and isinstance(result, list):
            torrents = [item for item in result if isinstance(item, TorrentInfo)]
            self._current_torrents = {torrent.hash: torrent for torrent in torrents}
            self._handle_torrent_snapshot(torrents)
            if dialog is not None:
                dialog.set_torrents(torrents)
                dialog.set_status(
                    f"{len(torrents)} torrent job(s). Auto-refreshes every 10 seconds."
                )
            self._sync_refresh_timers()
            return

        if self._operation == "list_files" and isinstance(result, list):
            if dialog is None:
                return
            torrent_hash = self._operation_value
            files = [item for item in result if isinstance(item, TorrentFile)]
            torrent = self._current_torrents.get(torrent_hash)
            files_dialog = TorrentFilesDialog(
                dialog,
                torrent.name if torrent else "Selected Torrent",
                files,
            )
            if files_dialog.exec() == QDialog.DialogCode.Accepted:
                selected_indexes = files_dialog.selected_file_indexes()
                if selected_indexes:
                    self._run(
                        "set_file_priorities",
                        torrent_hash,
                        file_indexes=selected_indexes,
                    )
                else:
                    dialog.set_status("Select at least one file to download.")
            return

        if self._operation == "auto_remove":
            self._auto_remove_pending.discard(self._operation_value)
            if dialog is not None:
                dialog.set_status(
                    "Completed FileSling torrent removed. Downloaded files were kept."
                )
            return

        if dialog is None:
            return

        messages = {
            "add_magnet": "Magnet link sent to qBittorrent.",
            "add_file": "Torrent file sent to qBittorrent.",
            "pause": "Torrent paused.",
            "resume": "Torrent resumed.",
            "remove": "Torrent job removed. Downloaded data was kept.",
            "remove_data": "Torrent job and downloaded data deleted.",
            "set_location": "qBittorrent is moving the torrent data.",
            "set_file_priorities": "Torrent file selection updated.",
        }
        dialog.set_status(messages.get(self._operation, "qBittorrent updated."))
        if self._operation in ("add_magnet", "add_file"):
            dialog.magnet_input.clear()

    def _on_error(self, message: str) -> None:
        self._operation_failed = True
        self._refresh_after_operation = False
        if self._operation == "auto_remove":
            self._auto_remove_pending.discard(self._operation_value)
        dialog = self._dialog
        if dialog is not None:
            dialog.stop_auto_refresh()
            dialog.set_status(message)
        logger.warn(f"Torrent: {message}")

    def _on_thread_finished(self) -> None:
        thread = self._thread
        if thread is not None:
            thread.deleteLater()
        self._worker = None
        self._thread = None
        dialog = self._dialog

        if self._pending_operations:
            operation, value, save_path, file_indexes = self._pending_operations.pop(0)
            QTimer.singleShot(
                0,
                lambda: self._run(operation, value, save_path, file_indexes),
            )
            return

        if dialog is not None:
            dialog.set_busy(False)
        should_refresh = self._refresh_after_operation
        self._refresh_after_operation = False
        if not self._operation_failed and should_refresh:
            QTimer.singleShot(0, self.refresh)

    def _handle_torrent_snapshot(self, torrents: list[TorrentInfo]) -> None:
        current_progress = {torrent.hash: torrent.progress for torrent in torrents}
        if self._has_snapshot:
            for torrent in torrents:
                was_complete = self._previous_progress.get(torrent.hash, 0.0) >= 0.999
                is_complete = torrent.progress >= 0.999
                if is_complete and not was_complete:
                    self._request_jellyfin_refresh(
                        self._server_id, self._jellyfin_override
                    )
        self._previous_progress = current_progress
        self._has_snapshot = True
        if self._auto_remove_completed:
            for torrent in torrents:
                if (
                    torrent.is_download_complete
                    and torrent.is_filesling_managed
                    and torrent.hash not in self._auto_remove_pending
                ):
                    self._auto_remove_pending.add(torrent.hash)
                    self._run("auto_remove", torrent.hash)

    @staticmethod
    def _operation_message(operation: str) -> str:
        messages = {
            "list": "Refreshing torrent status...",
            "add_magnet": "Sending magnet link to qBittorrent...",
            "add_file": "Sending torrent file to qBittorrent...",
            "pause": "Pausing torrent...",
            "resume": "Resuming torrent...",
            "remove": "Removing torrent job...",
            "remove_data": "Deleting torrent job and downloaded data...",
            "set_location": "Moving torrent data to the selected folder...",
            "list_files": "Loading torrent files...",
            "set_file_priorities": "Saving torrent file selection...",
            "auto_remove": "Removing completed FileSling torrent...",
        }
        return messages.get(operation, "Contacting qBittorrent...")
