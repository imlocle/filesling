"""
Unit tests for ConnectionController.

Tests connection lifecycle, health monitoring, and auto-reconnect logic.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication, QMessageBox, QWidget

from src.controllers.connection_controller import ConnectionController

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture(scope="session")
def qapp():
    """Ensure a QApplication exists for QObject-based tests."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class MockExplorer(QObject):
    remote_load_finished = Signal(bool)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.sftp = MagicMock()
        self._loader_thread = None
        self.set_sftp = MagicMock()
        self.set_sftp_metadata = MagicMock()
        self.set_sftp_background = MagicMock()
        self.refresh = MagicMock()


@pytest.fixture
def mock_view(qapp):
    """Create a mock MainWindow (real QWidget for QObject parenting)."""
    widget = QWidget()
    widget.remote_explorer = MockExplorer(widget)
    widget.connect_btn = MagicMock()
    widget.connection_status_label = MagicMock()
    widget.connection_status_label.objectName.return_value = "connection_connected"
    widget.controller = MagicMock()
    widget.controller.manual_transfer.is_busy.return_value = False
    widget.controller.download_ctrl.is_active = False
    widget.connection_attempts = 0
    widget.handle_connection_failure = MagicMock()
    return widget


@pytest.fixture
def mock_settings():
    """Create a mock Settings."""
    settings = MagicMock()
    settings.host = "192.168.1.100"
    settings.username = "pi"
    settings.ssh_key_path = "/Users/test/.ssh/id_rsa"
    settings.ssh_port = 22
    settings.remote_base_dir = "/mnt/external"
    settings.config.current_server_id = "test-server"
    settings.get_server.return_value = {
        "connection_type": "ssh",
        "name": "Test Pi",
    }
    settings.get_default_bookmark.return_value = None
    return settings


@pytest.fixture
def mock_connection_manager():
    """Create a mock ConnectionManagerService."""
    cm = MagicMock()
    cm.is_connected.return_value = True
    cm.check_alive.return_value = True
    cm.measure_latency.return_value = 45.0
    cm.sftp_client = MagicMock()
    cm.sftp_metadata = MagicMock()
    cm.sftp_background = MagicMock()
    return cm


@pytest.fixture
def controller(mock_view, mock_settings, mock_connection_manager):
    """Create a ConnectionController with mocked dependencies."""
    ctrl = ConnectionController(
        view=mock_view,
        settings=mock_settings,
        connection_manager=mock_connection_manager,
        parent=None,
    )
    ctrl.bind_remote_explorer(mock_view.remote_explorer)
    return ctrl


# ---------------------------------------------------------------------------
# Health check
# ---------------------------------------------------------------------------


class TestHealthCheck:
    def test_health_check_updates_latency(self, controller, mock_connection_manager):
        """Health check should measure and store latency."""
        mock_connection_manager.measure_latency.return_value = 32.5
        controller.check_health()
        assert controller.last_latency == 32.5

    def test_health_check_skips_when_not_connected(
        self, controller, mock_connection_manager
    ):
        """Health check should skip if not connected."""
        mock_connection_manager.is_connected.return_value = False
        controller.check_health()
        mock_connection_manager.measure_latency.assert_not_called()

    def test_health_check_skips_during_transfer(self, controller, mock_view):
        """Health check should skip if a transfer is in progress."""
        mock_view.controller.manual_transfer.is_busy.return_value = True
        controller.check_health()
        # measure_latency shouldn't be called during active transfers
        controller.connection_manager.measure_latency.assert_not_called()

    def test_health_check_skips_during_download(self, controller, mock_view):
        """Health check should skip if a download is in progress."""
        mock_view.controller.download_ctrl.is_active = True
        controller.check_health()
        controller.connection_manager.measure_latency.assert_not_called()

    def test_health_check_skips_during_directory_load(self, controller, mock_view):
        """Health check should skip if DirectoryLoader is running."""
        loader = MagicMock()
        loader.isRunning.return_value = True
        mock_view.remote_explorer._loader_thread = loader
        controller.check_health()
        controller.connection_manager.measure_latency.assert_not_called()

    def test_health_check_triggers_reconnect_on_failure(
        self, controller, mock_connection_manager, mock_view
    ):
        """Health check should start an async reconnect when connection is dead."""
        mock_connection_manager.check_alive.return_value = False

        with patch.object(
            controller, "_start_async_connect", return_value=True
        ) as mock_start:
            controller.check_health()

        # Dead session is dropped locally, then reconnect runs off the UI thread
        mock_connection_manager.disconnect.assert_called_once()
        mock_start.assert_called_once()
        assert controller._reconnecting is True

    def test_health_check_emits_disconnected_on_reconnect_failure(
        self, controller, mock_connection_manager
    ):
        """A failed async reconnect (below cap) emits disconnected."""
        mock_connection_manager.check_alive.return_value = False

        with patch.object(controller, "_start_async_connect", return_value=True):
            controller.check_health()

        # Simulate the worker reporting failure back on the main thread
        with patch.object(controller, "disconnected") as mock_signal:
            controller._on_reconnect_failed("SSHConnectionError", "boom", "")
            mock_signal.emit.assert_called_once()
        assert controller._reconnecting is False

    def test_health_check_skips_adb_connections(self, controller, mock_view):
        """Health check should skip ADB connections (stateless USB)."""
        from src.clients.adb_client import ADBClient

        # Patch get_adb_path so we can instantiate ADBClient
        with patch("src.clients.adb_client.get_adb_path", return_value="/usr/bin/adb"):
            adb_client = ADBClient(device_id="test")
            mock_view.remote_explorer.sftp = adb_client
            controller.check_health()
            controller.connection_manager.measure_latency.assert_not_called()


# ---------------------------------------------------------------------------
# Connection status
# ---------------------------------------------------------------------------


class TestConnectionStatus:
    def test_set_status_updates_label(self, controller, mock_view):
        """_set_status should update the label text and objectName."""
        controller._set_status("● Connecting...", "connection_warning")
        mock_view.connection_status_label.setText.assert_called_with("● Connecting...")
        mock_view.connection_status_label.setObjectName.assert_called_with(
            "connection_warning"
        )

    def test_latency_color_green(self, controller, mock_view):
        """Latency under 100ms should show green."""
        controller._update_status_with_latency(45.0)
        mock_view.connection_status_label.setText.assert_called_with("45ms")
        mock_view.connection_status_label.setObjectName.assert_called_with(
            "connection_connected"
        )

    def test_latency_color_yellow(self, controller, mock_view):
        """Latency 100-300ms should show warning color."""
        controller._update_status_with_latency(180.0)
        mock_view.connection_status_label.setText.assert_called_with("180ms")
        mock_view.connection_status_label.setObjectName.assert_called_with(
            "connection_warning"
        )

    def test_latency_color_red(self, controller, mock_view):
        """Latency over 300ms should show slow/red color."""
        controller._update_status_with_latency(450.0)
        mock_view.connection_status_label.setText.assert_called_with("450ms")
        mock_view.connection_status_label.setObjectName.assert_called_with(
            "connection_slow"
        )

    def test_connect_btn_green_when_connected(self, controller, mock_view):
        """Power button should turn green when status is connected."""
        mock_view.connection_status_label.objectName.return_value = (
            "connection_connected"
        )
        controller._update_connect_btn()
        mock_view.connect_btn.setStyleSheet.assert_called()
        call_arg = mock_view.connect_btn.setStyleSheet.call_args[0][0]
        assert "#30d158" in call_arg  # green color


# ---------------------------------------------------------------------------
# SSH connection callbacks
# ---------------------------------------------------------------------------


class TestSSHCallbacks:
    def test_on_ssh_connected_sets_sftp(
        self, controller, mock_view, mock_connection_manager
    ):
        """Successful SSH connection should set SFTP on the explorer."""
        controller._on_ssh_connected()

        mock_view.remote_explorer.set_sftp.assert_called_once_with(
            mock_connection_manager.sftp_client
        )
        mock_view.remote_explorer.set_sftp_metadata.assert_called_once_with(
            mock_connection_manager.sftp_metadata
        )
        mock_view.remote_explorer.set_sftp_background.assert_called_once_with(
            mock_connection_manager.sftp_background
        )

    def test_on_ssh_connected_emits_signal(self, controller):
        """Successful connection should emit the connected signal."""
        with patch.object(controller, "connected") as mock_signal:
            controller._on_ssh_connected()
            mock_signal.emit.assert_called_once()

    def test_on_ssh_connected_enables_button(self, controller, mock_view):
        """Successful connection should re-enable the connect button."""
        controller._on_ssh_connected()
        mock_view.connect_btn.setEnabled.assert_called_with(True)

    def test_on_ssh_failed_auth_error(self, controller, mock_view):
        """Auth failure should show critical dialog."""
        with patch("src.controllers.connection_controller.QMessageBox") as MockMB:
            MockMB.StandardButton.Ok = QMessageBox.StandardButton.Ok
            controller._on_ssh_failed("AuthenticationError", "Auth failed", "bad key")
            MockMB.critical.assert_called_once()
        mock_view.handle_connection_failure.assert_called_once()

    def test_on_ssh_failed_connection_error(self, controller, mock_view):
        """Connection failure should show warning dialog."""
        with patch("src.controllers.connection_controller.QMessageBox") as MockMB:
            MockMB.StandardButton.Ok = QMessageBox.StandardButton.Ok
            controller._on_ssh_failed("SSHConnectionError", "Timeout", "3 retries")
            MockMB.warning.assert_called_once()
        mock_view.handle_connection_failure.assert_called_once()


# ---------------------------------------------------------------------------
# Shutdown
# ---------------------------------------------------------------------------


class TestShutdown:
    def test_shutdown_stops_timer(self, controller):
        """Shutdown should stop the health timer."""
        with patch.object(controller._health_timer, "stop") as mock_stop:
            controller.shutdown()
            mock_stop.assert_called_once()

    def test_shutdown_disconnects(self, controller, mock_connection_manager):
        """Shutdown should disconnect the connection manager."""
        controller.shutdown()
        mock_connection_manager.disconnect.assert_called_once()

    def test_shutdown_stops_connect_thread(self, controller):
        """Shutdown should interrupt and stop the connection thread if running."""
        thread = MagicMock()
        thread.isRunning.return_value = True
        thread.wait.return_value = True  # thread stops cleanly within timeout
        controller._connect_thread = thread

        controller.shutdown()

        # Interruption is requested so the worker's retry loop bails promptly,
        # then the thread is asked to quit and waited on.
        thread.requestInterruption.assert_called_once()
        thread.quit.assert_called_once()
        thread.wait.assert_called_once_with(5000)
        # Clean stop → no forced terminate
        thread.terminate.assert_not_called()

    def test_shutdown_terminates_stuck_connect_thread(self, controller):
        """If the thread won't stop within the timeout, it is force-terminated."""
        thread = MagicMock()
        thread.isRunning.return_value = True
        thread.wait.return_value = False  # never stops in time
        controller._connect_thread = thread

        controller.shutdown()

        thread.requestInterruption.assert_called_once()
        thread.terminate.assert_called_once()

    def test_shutdown_disables_auto_reconnect(self, controller):
        """Shutdown must disable auto-reconnect so nothing reconnects mid-teardown."""
        controller.shutdown()
        assert controller._reconnect_disabled is True


# ---------------------------------------------------------------------------
# Initial path logic
# ---------------------------------------------------------------------------


class TestInitialPath:
    def test_uses_default_bookmark_if_set(self, controller, mock_settings):
        """Should use default bookmark as initial path."""
        mock_settings.get_default_bookmark.return_value = "/mnt/external/Movies"
        result = controller._get_initial_path("/mnt/external")
        assert result == "/mnt/external/Movies"

    def test_falls_back_to_root_path(self, controller, mock_settings):
        """Should use root_path if no default bookmark."""
        mock_settings.get_default_bookmark.return_value = None
        result = controller._get_initial_path("/mnt/external")
        assert result == "/mnt/external"


# ---------------------------------------------------------------------------
# Auto-reconnect loop guard (regression: endless socket-lost loop)
# ---------------------------------------------------------------------------


class TestReconnectGuard:
    def test_connection_lost_starts_async_reconnect(
        self, controller, mock_connection_manager
    ):
        """Connection loss drops the dead session and starts an async reconnect."""
        with patch.object(
            controller, "_start_async_connect", return_value=True
        ) as mock_start:
            controller._handle_connection_lost()

        mock_connection_manager.disconnect.assert_called_once()
        mock_start.assert_called_once()
        assert controller._reconnecting is True
        assert controller._reconnect_attempts == 1

    @pytest.mark.parametrize(
        "load_succeeded, expected_attempts", [(True, 0), (False, 2)]
    )
    def test_reconnect_waits_for_explorer_load(
        self,
        controller,
        mock_view,
        mock_connection_manager,
        load_succeeded,
        expected_attempts,
    ):
        """Only a successful directory load clears the SSH retry counter."""
        controller._reconnecting = True
        controller._reconnect_attempts = 2

        controller._on_reconnect_succeeded()

        assert controller._reconnect_attempts == 2
        assert controller._reconnecting is False
        mock_view.remote_explorer.set_sftp.assert_called_once_with(
            mock_connection_manager.sftp_client
        )
        mock_view.remote_explorer.refresh.assert_called_once_with()

        mock_view.remote_explorer.remote_load_finished.emit(load_succeeded)
        assert controller._reconnect_attempts == expected_attempts

    def test_connection_lost_gives_up_after_max_attempts(
        self, controller, mock_connection_manager
    ):
        """After MAX failed async reconnects, auto-reconnect disables itself."""
        from src.utils.constants import MAX_AUTO_RECONNECT_ATTEMPTS

        with patch.object(controller, "_start_async_connect", return_value=True):
            for _ in range(MAX_AUTO_RECONNECT_ATTEMPTS + 2):
                controller._handle_connection_lost()
                # Simulate the worker failing each time
                controller._on_reconnect_failed("SSHConnectionError", "boom", "")

        assert controller._reconnect_disabled is True
        assert controller._reconnect_attempts == MAX_AUTO_RECONNECT_ATTEMPTS

    def test_disabled_reconnect_skips_further_attempts(
        self, controller, mock_connection_manager
    ):
        """Once disabled, _handle_connection_lost starts no reconnect."""
        controller._reconnect_disabled = True
        with patch.object(controller, "_start_async_connect") as mock_start:
            controller._handle_connection_lost()
        mock_start.assert_not_called()

    def test_reentrancy_guard_blocks_nested_reconnect(
        self, controller, mock_connection_manager
    ):
        """A reconnect already in progress is not re-entered."""
        controller._reconnecting = True
        with patch.object(controller, "_start_async_connect") as mock_start:
            controller._handle_connection_lost()
        mock_start.assert_not_called()

    def test_check_health_skips_reconnect_when_disabled(
        self, controller, mock_connection_manager
    ):
        """Health check must not trigger reconnect once auto-reconnect gave up."""
        controller._reconnect_disabled = True
        mock_connection_manager.check_alive.return_value = False
        with patch.object(controller, "_start_async_connect") as mock_start:
            controller.check_health()
        mock_start.assert_not_called()

    def test_healthy_check_resets_attempts(
        self, controller, mock_connection_manager
    ):
        """A healthy check clears any accumulated reconnect attempts."""
        controller._reconnect_attempts = 2
        mock_connection_manager.check_alive.return_value = True
        controller.check_health()
        assert controller._reconnect_attempts == 0

    def test_explorer_failure_gives_up_after_max_attempts(
        self, controller, mock_connection_manager
    ):
        """handle_explorer_failure (SSH) is bounded and disables after MAX failures."""
        from src.utils.constants import MAX_AUTO_RECONNECT_ATTEMPTS

        with patch.object(controller, "_start_async_connect", return_value=True):
            for _ in range(MAX_AUTO_RECONNECT_ATTEMPTS + 2):
                controller.handle_explorer_failure("Socket is closed")
                controller._on_reconnect_failed("SSHConnectionError", "boom", "")

        assert controller._reconnect_disabled is True
        assert controller._reconnect_attempts == MAX_AUTO_RECONNECT_ATTEMPTS

    def test_explorer_failure_ssh_uses_async_path(
        self, controller, mock_connection_manager
    ):
        """SSH explorer failure reconnects off the UI thread (no blocking connect)."""
        with patch.object(
            controller, "_start_async_connect", return_value=True
        ) as mock_start:
            controller.handle_explorer_failure("Socket is closed")

        # Must not block the UI thread with a synchronous connect()
        mock_connection_manager.connect.assert_not_called()
        mock_start.assert_called_once()

    def test_manual_connect_resets_guard(self, controller, mock_connection_manager):
        """A user-initiated connect() re-enables auto-reconnect."""
        controller._reconnect_disabled = True
        controller._reconnect_attempts = 5
        # SSH path spins a thread; patch it out so we only test the guard reset.
        with patch.object(controller, "_connect_ssh"):
            controller.connect()
        assert controller._reconnect_disabled is False
        assert controller._reconnect_attempts == 0


# ---------------------------------------------------------------------------
# Local (ADB/iOS) bounded reconnect + async-success re-entrancy guard
# ---------------------------------------------------------------------------


class TestLocalReconnect:
    def _make_adb_server(self, mock_settings):
        mock_settings.get_server.return_value = {
            "connection_type": "adb",
            "name": "Test Phone",
            "device_id": "ABC123",
        }

    @pytest.mark.parametrize(
        "load_succeeded, expected_attempts", [(True, 0), (False, 1)]
    )
    def test_adb_reconnect_waits_for_explorer_load(
        self, controller, mock_settings, mock_view, load_succeeded, expected_attempts
    ):
        """Only a successful directory load clears the ADB retry counter."""
        self._make_adb_server(mock_settings)
        with patch.object(controller, "_connect_adb") as connect_adb:
            controller.handle_explorer_failure("Socket is closed")

        connect_adb.assert_called_once_with(mock_settings.get_server.return_value)
        assert controller._reconnect_attempts == 1
        assert controller._reconnecting is False

        mock_view.remote_explorer.remote_load_finished.emit(load_succeeded)
        assert controller._reconnect_attempts == expected_attempts

    def test_adb_reconnect_gives_up_after_max(
        self, controller, mock_settings, mock_view
    ):
        """A flapping ADB device disables auto-reconnect after MAX attempts."""
        from src.utils.constants import MAX_AUTO_RECONNECT_ATTEMPTS

        self._make_adb_server(mock_settings)
        # Reconnect never establishes a client → each attempt "fails"
        mock_view.remote_explorer.sftp = None
        with patch.object(controller, "_connect_adb"):
            for _ in range(MAX_AUTO_RECONNECT_ATTEMPTS + 2):
                controller.handle_explorer_failure("Socket is closed")

        assert controller._reconnect_disabled is True
        # Bounded: never exceeds the cap
        assert controller._reconnect_attempts == MAX_AUTO_RECONNECT_ATTEMPTS

    def test_reconnect_success_refresh_reentrancy_is_guarded(
        self, controller, mock_connection_manager
    ):
        """
        If refresh() inside the success slot re-enters handle_explorer_failure,
        the guard must suppress a fresh reconnect (no renewed loop).
        """
        mock_connection_manager.sftp_client = MagicMock()
        controller._reconnecting = True

        started = []

        def _refresh_reenters(*args, **kwargs):
            # Simulate a failing listing re-triggering the failure handler
            with patch.object(
                controller, "_start_async_connect", return_value=True
            ) as m:
                controller.handle_explorer_failure("Socket is closed")
                started.append(m.called)

        controller.view.remote_explorer.refresh.side_effect = _refresh_reenters

        controller._on_reconnect_succeeded()

        # The re-entrant call happened while _reconnecting was still True,
        # so no new async reconnect was started.
        assert started == [False]
        assert controller._reconnecting is False
