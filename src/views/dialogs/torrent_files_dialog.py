"""Choose which files qBittorrent should download from a torrent."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.models.torrent_file import TorrentFile
from src.utils.file_size import format_bytes


class TorrentFilesDialog(QDialog):
    """Display torrent contents and collect file download choices."""

    def __init__(
        self,
        parent: QWidget,
        torrent_name: str,
        files: list[TorrentFile],
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(f"Torrent Files: {torrent_name}")
        self.setMinimumSize(720, 440)
        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        hint = QLabel(
            "Uncheck files you do not want qBittorrent to download. "
            "Data already downloaded may remain on the server."
        )
        hint.setWordWrap(True)
        hint.setObjectName("secondary_label")
        layout.addWidget(hint)

        selection_row = QHBoxLayout()
        self.select_all_button = QPushButton("Select All")
        self.select_all_button.clicked.connect(lambda: self._set_all(True))
        self.select_none_button = QPushButton("Select None")
        self.select_none_button.clicked.connect(lambda: self._set_all(False))
        selection_row.addWidget(self.select_all_button)
        selection_row.addWidget(self.select_none_button)
        selection_row.addStretch()
        selection_row.addWidget(QLabel(f"{len(files)} file(s)"))
        layout.addLayout(selection_row)

        self.file_table = QTableWidget(len(files), 4)
        self.file_table.setHorizontalHeaderLabels(
            ["Download", "File", "Size", "Progress"]
        )
        self.file_table.setSelectionBehavior(
            QAbstractItemView.SelectionBehavior.SelectRows
        )
        self.file_table.setSelectionMode(
            QAbstractItemView.SelectionMode.SingleSelection
        )
        self.file_table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.file_table.verticalHeader().setVisible(False)
        self.file_table.setColumnWidth(0, 85)
        self.file_table.setColumnWidth(2, 110)
        self.file_table.setColumnWidth(3, 100)
        self.file_table.horizontalHeader().setStretchLastSection(False)
        self.file_table.horizontalHeader().setSectionResizeMode(
            1, QHeaderView.ResizeMode.Stretch
        )

        for row, torrent_file in enumerate(files):
            download_item = QTableWidgetItem()
            download_item.setFlags(
                Qt.ItemFlag.ItemIsEnabled
                | Qt.ItemFlag.ItemIsUserCheckable
                | Qt.ItemFlag.ItemIsSelectable
            )
            download_item.setCheckState(
                Qt.CheckState.Checked
                if torrent_file.priority > 0
                else Qt.CheckState.Unchecked
            )
            download_item.setData(Qt.ItemDataRole.UserRole, torrent_file.index)
            self.file_table.setItem(row, 0, download_item)

            name_item = QTableWidgetItem(torrent_file.name)
            name_item.setToolTip(torrent_file.name)
            self.file_table.setItem(row, 1, name_item)
            self.file_table.setItem(
                row, 2, QTableWidgetItem(format_bytes(torrent_file.size))
            )
            self.file_table.setItem(
                row,
                3,
                QTableWidgetItem(f"{torrent_file.progress * 100:.1f}%"),
            )
        layout.addWidget(self.file_table, stretch=1)

        button_box = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Apply
            | QDialogButtonBox.StandardButton.Cancel
        )
        apply_button = button_box.button(QDialogButtonBox.StandardButton.Apply)
        if apply_button is not None:
            apply_button.setText("Apply Selection")
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        layout.addWidget(button_box)

    def selected_file_indexes(self) -> list[int]:
        """Return the indexes checked for download."""
        selected: list[int] = []
        for row in range(self.file_table.rowCount()):
            item = self.file_table.item(row, 0)
            if item and item.checkState() == Qt.CheckState.Checked:
                selected.append(int(item.data(Qt.ItemDataRole.UserRole)))
        return selected

    def _set_all(self, selected: bool) -> None:
        check_state = Qt.CheckState.Checked if selected else Qt.CheckState.Unchecked
        for row in range(self.file_table.rowCount()):
            item = self.file_table.item(row, 0)
            if item is not None:
                item.setCheckState(check_state)
