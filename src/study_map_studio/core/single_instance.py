"""Single-Instance manager via QLocalServer + QLocalSocket."""

from __future__ import annotations

import os

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from study_map_studio.core.constants import DEFAULT_INSTANCE_KEY


class SingleInstanceManager(QObject):
    """Prevents opening duplicate desktop instances; activates existing window."""

    activate_requested = Signal()

    def __init__(self, server_name: str | None = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.server_name = server_name or os.environ.get(
            "STUDYMAP_INSTANCE_KEY", DEFAULT_INSTANCE_KEY
        )
        self._server: QLocalServer | None = None

    def try_notify_existing(self, timeout_ms: int = 450) -> bool:
        """If another instance is listening, send ACTIVATE and return True."""
        socket = QLocalSocket()
        socket.connectToServer(self.server_name)
        if not socket.waitForConnected(timeout_ms):
            return False
        socket.write(b"ACTIVATE\n")
        socket.flush()
        socket.waitForBytesWritten(timeout_ms)
        socket.disconnectFromServer()
        return True

    def start_listening(self) -> bool:
        """Start local IPC server (removing stale socket if dead)."""
        if self._server is not None:
            return True
        server = QLocalServer(self)
        if not server.listen(self.server_name):
            QLocalServer.removeServer(self.server_name)
            if not server.listen(self.server_name):
                return False
        server.newConnection.connect(self._on_new_connection)
        self._server = server
        return True

    def _on_new_connection(self) -> None:
        if self._server is None:
            return
        while self._server.hasPendingConnections():
            client = self._server.nextPendingConnection()
            if client is None:
                continue
            client.waitForReadyRead(250)
            payload = bytes(client.readAll()).decode("utf-8", errors="ignore").strip()
            client.disconnectFromServer()
            client.deleteLater()
            if "ACTIVATE" in payload or not payload:
                self.activate_requested.emit()

    def close(self) -> None:
        if self._server is not None:
            self._server.close()
            self._server.deleteLater()
            self._server = None
        QLocalServer.removeServer(self.server_name)
