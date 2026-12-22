"""หน้าต่างหลัก: แถบเครื่องมือ หมวดด้านซ้าย รายการไฟล์"""
import time

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QGuiApplication, QKeySequence, QShortcut
from PySide6.QtWidgets import (QHBoxLayout, QHeaderView, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QMessageBox, QToolBar, QTreeWidget,
                               QTreeWidgetItem, QWidget)

from ..store import CATEGORIES
from . import style
from .dialogs import open_path, show_in_folder
from .style import fmt_eta, fmt_size, fmt_speed, glyph

COLS = ["ชื่อไฟล์", "ขนาด", "สถานะ", "ความเร็ว", "เหลือเวลา", "วันที่"]


class MainWindow(QMainWindow):
    def __init__(self, ctl):
        super().__init__()
        self.ctl = ctl
        self.m = ctl.manager
        self.setWindowTitle("LoadMan")
        self.setWindowIcon(QGuiApplication.windowIcon())
        self.resize(1040, 600)

        tb = QToolBar()
        tb.setMovable(False)
        tb.setIconSize(QSize(18, 18))
        tb.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.addToolBar(tb)

        def act(icon, text, fn, color=style.TEXT):
            a = QAction(glyph(icon, color, 18), text, self)
            a.triggered.connect(fn)
            tb.addAction(a)
            return a

        act("add", "เพิ่มลิงก์", lambda: ctl.add_link(), style.ACCENT)
        tb.addSeparator()
        act("play", "เริ่ม", lambda: self._each(self.m.start))
        act("pause", "หยุด", lambda: self._each(self.m.pause))
        act("delete", "ลบ", self.delete_selected)
        tb.addSeparator()
        act("play", "เริ่มคิวทั้งหมด", self.m.start_all)
        act("pause", "หยุดทั้งหมด", self.m.pause_all)
        tb.addSeparator()
        act("clock", "ตั้งเวลา", ctl.open_schedule)
        act("settings", "ตั้งค่า", ctl.open_settings)

        body = QWidget()
        h = QHBoxLayout(body)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.side = QListWidget()
        self.side.setObjectName("side")
        self.side.setFixedWidth(190)
        self.side.setIconSize(QSize(16, 16))
        for key, th, g in [("all", "ทั้งหมด", "all"), ("active", "กำลังโหลด", "download"),
                           ("done", "เสร็จแล้ว", "done")]:
            self._side_item(key, th, g)
        sep = QListWidgetItem("")
        sep.setFlags(Qt.NoItemFlags)
        sep.setSizeHint(QSize(10, 10))
        self.side.addItem(sep)
        for folder, th, _ in CATEGORIES:
            self._side_item(folder, th, style.CAT_GLYPH[folder])
        self.side.setCurrentRow(0)
        self.side.currentRowChanged.connect(lambda _: self.apply_filter())
        h.addWidget(self.side)

        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(COLS)
        self.tree.setRootIsDecorated(False)
        self.tree.setUniformRowHeights(True)
        self.tree.setSelectionMode(QTreeWidget.ExtendedSelection)
        self.tree.setIconSize(QSize(16, 16))
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.itemDoubleClicked.connect(lambda it, _c: self._double(it))
        hd = self.tree.header()
        hd.setSectionResizeMode(0, QHeaderView.Stretch)
        for i, w in enumerate([0, 90, 150, 100, 110, 120]):
            if i:
                hd.resizeSection(i, w)
        hd.setStretchLastSection(False)
        h.addWidget(self.tree, 1)
        self.setCentralWidget(body)
        self.rows = {}

        QShortcut(QKeySequence.Paste, self.tree, activated=lambda: ctl.add_link(from_clipboard=True))
        QShortcut(QKeySequence.Delete, self.tree, activated=self.delete_selected)
        QShortcut(QKeySequence(Qt.Key_Space), self.tree, activated=self.toggle_selected)

        for i in sorted(self.m.items):
            self._add_row(i)
        self.m.added.connect(self._add_row)
        self.m.changed.connect(self._update_row)
        self.m.removed.connect(self._remove_row)
        self.statusBar().showMessage("พร้อม")
        self.apply_filter()

    def _side_item(self, key, th, g):
        it = QListWidgetItem(glyph(g, style.TEXT, 16), th)
        it.setData(Qt.UserRole, key)
        self.side.addItem(it)

    # ---------- แถว ----------
    def _add_row(self, item_id):
        row = QTreeWidgetItem()
        row.setData(0, Qt.UserRole, item_id)
        for c in (1, 3, 4):
            row.setTextAlignment(c, Qt.AlignRight | Qt.AlignVCenter)
        self.tree.addTopLevelItem(row)
        self.rows[item_id] = row
        self._update_row(item_id)
        self.apply_filter()

    def _update_row(self, item_id):
        row, it = self.rows.get(item_id), self.m.items.get(item_id)
        if row is None or it is None:
            return
        row.setIcon(0, glyph(style.CAT_GLYPH.get(it.category, "other"), style.MUTED, 16))
        row.setText(0, it.name)
        row.setToolTip(0, it.path or it.url)
        row.setText(1, fmt_size(it.size))
        if it.status == "downloading" and it.size > 0:
            st = f"{it.done / it.size * 100:.1f}%"
        else:
            st = style.STATUS_TH.get(it.status, it.status)
        if it.status == "error":
            row.setToolTip(2, it.error)
        row.setText(2, st)
        row.setText(3, fmt_speed(it.speed) if it.status == "downloading" else "")
        row.setText(4, fmt_eta(it.eta) if it.status == "downloading" else "")
        row.setText(5, time.strftime("%d/%m/%Y %H:%M", time.localtime(it.added)))
        self._refresh_status()

    def _remove_row(self, item_id):
        row = self.rows.pop(item_id, None)
        if row is not None:
            self.tree.takeTopLevelItem(self.tree.indexOfTopLevelItem(row))
        self._refresh_status()

    def _refresh_status(self):
        act = [it for it in self.m.items.values() if it.status == "downloading"]
        if act:
            sp = sum(it.speed for it in act)
            self.statusBar().showMessage(f"กำลังโหลด {len(act)} ไฟล์  ·  {fmt_speed(sp) or '0 B/s'}")
        else:
            self.statusBar().showMessage(f"ทั้งหมด {len(self.m.items)} รายการ")

    def apply_filter(self):
        cur = self.side.currentItem()
        key = cur.data(Qt.UserRole) if cur else "all"
        for item_id, row in self.rows.items():
            it = self.m.items[item_id]
            show = (key == "all" or (key == "active" and it.status != "done")
                    or (key == "done" and it.status == "done") or key == it.category)
            row.setHidden(not show)

    # ---------- การกระทำ ----------
    def selected_ids(self):
        return [r.data(0, Qt.UserRole) for r in self.tree.selectedItems()]

    def _each(self, fn):
        for i in self.selected_ids():
            fn(i)

    def toggle_selected(self):
        for i in self.selected_ids():
            it = self.m.items.get(i)
            if it and it.status in ("downloading", "queued"):
                self.m.pause(i)
            else:
                self.m.start(i)

    def delete_selected(self, with_file=None):
        ids = self.selected_ids()
        if not ids:
            return
        if with_file is None:
            box = QMessageBox(self)
            box.setWindowTitle("ลบรายการ")
            box.setText(f"ลบ {len(ids)} รายการออกจากรายการ?")
            only = box.addButton("ลบจากรายการ", QMessageBox.AcceptRole)
            also = box.addButton("ลบพร้อมไฟล์", QMessageBox.DestructiveRole)
            box.addButton("ยกเลิก", QMessageBox.RejectRole)
            box.exec()
            if box.clickedButton() not in (only, also):
                return
            with_file = box.clickedButton() is also
        for i in ids:
            self.m.remove(i, with_file)

    def _double(self, row):
        i = row.data(0, Qt.UserRole)
        it = self.m.items.get(i)
        if it and it.status == "done":
            open_path(it.path)
        else:
            self.ctl.show_progress(i)

    def _menu(self, pos):
        ids = self.selected_ids()
        if not ids:
            return
        it = self.m.items[ids[0]]
        menu = QMenu(self)
        style.round_corners(menu)
        if it.status == "done":
            menu.addAction(glyph("openfile"), "เปิดไฟล์", lambda: open_path(it.path))
            menu.addAction(glyph("folder"), "เปิดโฟลเดอร์", lambda: show_in_folder(it.path))
        else:
            menu.addAction(glyph("play"), "เริ่ม", lambda: self._each(self.m.start))
            menu.addAction(glyph("pause"), "หยุด", lambda: self._each(self.m.pause))
            menu.addAction(glyph("window"), "ดูความคืบหน้า", lambda: self.ctl.show_progress(it.id))
            if it.kind == "http":
                menu.addAction(glyph("link"), "ต่ออายุลิงก์…", lambda: self.ctl.start_refresh(it.id))
        menu.addSeparator()
        menu.addAction(glyph("copy"), "คัดลอกลิงก์",
                       lambda: QGuiApplication.clipboard().setText(it.url or ""))
        menu.addAction(glyph("delete"), "ลบจากรายการ", lambda: self.delete_selected(False))
        menu.addAction(glyph("delete", "#C0392B"), "ลบพร้อมไฟล์", lambda: self.delete_selected(True))
        menu.exec(self.tree.viewport().mapToGlobal(pos))

    def closeEvent(self, e):
        """ปิดหน้าต่าง = ย่อไป tray"""
        e.ignore()
        self.hide()
