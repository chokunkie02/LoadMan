# PyInstaller: python -m PyInstaller LoadMan.spec --noconfirm
a = Analysis(
    ["app/main.py"],
    pathex=["."],
    datas=[("assets/loadman.ico", "assets"), ("assets/loadman-256.png", "assets")],
    hiddenimports=["libtorrent"],
    excludes=["tkinter", "PySide6.QtWebEngineCore", "PySide6.QtWebEngineWidgets", "PySide6.QtQml",
              "PySide6.QtQuick", "PySide6.Qt3DCore", "PySide6.QtMultimedia", "PySide6.QtPdf",
              "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtSql", "PySide6.QtTest"],
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="LoadMan", console=False,
          icon="assets/loadman.ico", version=None)
coll = COLLECT(exe, a.binaries, a.datas, name="LoadMan")
