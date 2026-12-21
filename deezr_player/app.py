"""Janela principal, bandeja, notificações e instância única."""

import json
import logging
import os
import shutil
import subprocess
import sys
from pathlib import Path

from PyQt6 import sip
from PyQt6.QtCore import QSettings, Qt, QTimer, QUrl
from PyQt6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence, QShortcut
from PyQt6.QtNetwork import QLocalServer, QLocalSocket
from PyQt6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineSettings
from PyQt6.QtWebEngineWidgets import QWebEngineView
from PyQt6.QtWidgets import QApplication, QMainWindow, QMenu, QSystemTrayIcon

from . import APP_ID, APP_NAME, __version__
from .bridge import STATE_JS, command_js
from .mpris import MprisService

log = logging.getLogger(__name__)

START_URL = "https://www.deezer.com/"
ALLOWED_SUFFIXES = ("deezer.com",)
ASSETS = Path(__file__).parent / "assets"
LEGACY_APP_ID = "deezer-player"
SOCKET_NAME = f"{APP_ID}-{os.getuid()}"

# Comandos aceitos pela instância já em execução (ver --play-pause etc.).
REMOTE_COMMANDS = {"raise": None, "playpause": "toggle", "play": "play",
                   "pause": "pause", "next": "next", "prev": "prev"}


def is_deezer_url(url: QUrl) -> bool:
    host = url.host().lower()
    return any(host == s or host.endswith("." + s) for s in ALLOWED_SUFFIXES)


def app_icon() -> QIcon:
    icon = QIcon.fromTheme(APP_ID)
    if icon.isNull():
        icon = QIcon(str(ASSETS / f"{APP_ID}.svg"))
    return icon


def migrate_legacy_data():
    legacy_data_dir = Path.home() / ".local" / "share" / LEGACY_APP_ID
    data_dir = Path.home() / ".local" / "share" / APP_ID
    if legacy_data_dir.exists():
        if not data_dir.exists():
            try:
                legacy_data_dir.rename(data_dir)
            except OSError as exc:
                log.error("Não foi possível migrar dados de %s: %s", legacy_data_dir, exc)
                raise
        else:
            for name in ("storage", "cache"):
                old_path = legacy_data_dir / name
                new_path = data_dir / name
                if old_path.exists():
                    if new_path.exists():
                        log.warning("Dados antigos permanecem em %s; destino já existe: %s",
                                    old_path, new_path)
                    else:
                        try:
                            old_path.rename(new_path)
                        except OSError as exc:
                            log.error("Não foi possível migrar dados de %s: %s", old_path, exc)
                            raise
            if not any(legacy_data_dir.iterdir()):
                legacy_data_dir.rmdir()

    old_settings = QSettings(LEGACY_APP_ID, LEGACY_APP_ID)
    settings = QSettings(APP_ID, APP_ID)
    for key in old_settings.allKeys():
        if not settings.contains(key):
            settings.setValue(key, old_settings.value(key))
    settings.sync()
    if settings.status() != QSettings.Status.NoError:
        log.warning("Não foi possível migrar todas as configurações antigas")
    else:
        old_settings_dir = Path(old_settings.fileName()).parent
        old_settings.clear()
        old_settings.sync()
        if old_settings.status() != QSettings.Status.NoError:
            log.warning("Não foi possível remover as configurações antigas")
        elif old_settings_dir.exists() and not any(old_settings_dir.iterdir()):
            old_settings_dir.rmdir()


class DeezerPage(QWebEnginePage):
    """Mantém a navegação dentro da Deezer; outros links vão para o navegador."""

    def acceptNavigationRequest(self, url, nav_type, is_main_frame):
        clicked = nav_type == QWebEnginePage.NavigationType.NavigationTypeLinkClicked
        if is_main_frame and clicked and not is_deezer_url(url):
            QDesktopServices.openUrl(url)
            return False
        return True

    def createWindow(self, window_type):
        # Pop-ups (login com Google/Facebook/Apple) abrem numa janela própria,
        # com o mesmo perfil, para o login conseguir voltar para a Deezer.
        view = QWebEngineView()
        view.setPage(QWebEnginePage(self.profile(), view))
        view.setWindowTitle(APP_NAME)
        view.resize(520, 700)
        view.page().windowCloseRequested.connect(view.close)
        view.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        view.show()
        return view.page()


class MainWindow(QMainWindow):
    def __init__(self, app: QApplication, start_hidden: bool = False):
        super().__init__()
        self._quitting = False
        self._last_track = None
        migrate_legacy_data()
        self._settings = QSettings(APP_ID, APP_ID)
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(app_icon())
        self.resize(1200, 800)
        geometry = self._settings.value("geometry")
        if geometry:
            self.restoreGeometry(geometry)

        self._setup_web()
        self._setup_tray()
        self._setup_shortcuts()

        self.mpris = MprisService(self)
        self.mpris.play_requested.connect(lambda: self.send("play"))
        self.mpris.pause_requested.connect(lambda: self.send("pause"))
        self.mpris.playpause_requested.connect(lambda: self.send("toggle"))
        self.mpris.next_requested.connect(lambda: self.send("next"))
        self.mpris.previous_requested.connect(lambda: self.send("prev"))
        self.mpris.raise_requested.connect(self.show_window)
        self.mpris.quit_requested.connect(self.quit_app)
        self.mpris.start()

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._poll)
        self._timer.start()

        if not start_hidden or not self.tray.isVisible():
            self.show()

    # -- web ---------------------------------------------------------------
    def _setup_web(self):
        data_dir = Path.home() / ".local" / "share" / APP_ID
        self.profile = QWebEngineProfile(APP_ID, self)
        self.profile.setPersistentStoragePath(str(data_dir / "storage"))
        self.profile.setCachePath(str(data_dir / "cache"))
        self.profile.setPersistentCookiesPolicy(
            QWebEngineProfile.PersistentCookiesPolicy.ForcePersistentCookies)
        settings = self.profile.settings()
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.PlaybackRequiresUserGesture, False)
        settings.setAttribute(
            QWebEngineSettings.WebAttribute.FullScreenSupportEnabled, True)

        self.view = QWebEngineView(self)
        self.page = DeezerPage(self.profile, self.view)
        self.view.setPage(self.page)
        self.page.fullScreenRequested.connect(lambda r: r.accept())
        self.page.titleChanged.connect(self._on_title)
        self.setCentralWidget(self.view)
        self.view.load(QUrl(START_URL))

    def _on_title(self, title: str):
        self.setWindowTitle(title or APP_NAME)

    def send(self, action: str):
        self.page.runJavaScript(command_js(action))

    # -- bandeja -------------------------------------------------------------
    def _setup_tray(self):
        self.tray = QSystemTrayIcon(app_icon(), self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu(self)
        self.act_toggle = QAction(" ▶️ Tocar / ⏸️ Pausar", self, triggered=lambda: self.send("toggle"))
        menu.addAction(self.act_toggle)
        menu.addAction(QAction("⏭️ Próxima", self, triggered=lambda: self.send("next")))
        menu.addAction(QAction("⏮️ Anterior", self, triggered=lambda: self.send("prev")))
        menu.addSeparator()
        menu.addAction(QAction("👁️ Mostrar janela", self, triggered=self.show_window))
        menu.addAction(QAction("❌ Sair", self, triggered=self.quit_app))
        self.tray.setContextMenu(menu)
        self._tray_menu = menu
        self.tray.activated.connect(self._on_tray_activated)
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray.show()

    def _on_tray_activated(self, reason):
        if reason == QSystemTrayIcon.ActivationReason.Trigger:
            if self.isVisible() and self.isActiveWindow():
                self.hide()
            else:
                self.show_window()
        elif reason == QSystemTrayIcon.ActivationReason.MiddleClick:
            self.send("toggle")

    def _setup_shortcuts(self):
        for seq, fn in [
            ("Ctrl+Q", self.quit_app),
            ("F5", lambda: self.view.reload()),
            ("Ctrl++", lambda: self.view.setZoomFactor(min(self.view.zoomFactor() + 0.1, 3.0))),
            ("Ctrl+=", lambda: self.view.setZoomFactor(min(self.view.zoomFactor() + 0.1, 3.0))),
            ("Ctrl+-", lambda: self.view.setZoomFactor(max(self.view.zoomFactor() - 0.1, 0.3))),
            ("Ctrl+0", lambda: self.view.setZoomFactor(1.0)),
            ("Alt+Left", lambda: self.view.back()),
            ("Alt+Right", lambda: self.view.forward()),
        ]:
            QShortcut(QKeySequence(seq), self, activated=fn)

    # -- estado do player ----------------------------------------------------
    def _poll(self):
        self.page.runJavaScript(STATE_JS, self._on_state)

    def _on_state(self, raw):
        try:
            state = json.loads(raw) if raw else {}
        except (TypeError, ValueError):
            return
        self.mpris.update(state)

        title, artist = state.get("title", ""), state.get("artist", "")
        if title:
            self.tray.setToolTip(f"{artist} — {title}" if artist else title)
        else:
            self.tray.setToolTip(APP_NAME)

        track = (title, artist)
        if title and track != self._last_track:
            self._last_track = track
            if state.get("playing") and not self.isActiveWindow():
                self.notify(title, artist)

    def notify(self, title: str, body: str):
        if self.tray.isVisible() and QSystemTrayIcon.supportsMessages():
            self.tray.showMessage(title, body, app_icon(), 4000)
        elif shutil.which("notify-send"):
            subprocess.Popen(["notify-send", "-a", APP_NAME, "-i", APP_ID, title, body])

    # -- janela --------------------------------------------------------------
    def show_window(self):
        self.show()
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.raise_()
        self.activateWindow()

    def closeEvent(self, event):
        self._settings.setValue("geometry", self.saveGeometry())
        if not self._quitting and self.tray.isVisible():
            event.ignore()
            self.hide()  # continua tocando na bandeja
            return
        super().closeEvent(event)

    def quit_app(self):
        self._quitting = True
        self._settings.setValue("geometry", self.saveGeometry())
        self.tray.hide()
        QApplication.quit()


# -- instância única ---------------------------------------------------------
def send_to_running_instance(command: str) -> bool:
    sock = QLocalSocket()
    sock.connectToServer(SOCKET_NAME)
    if not sock.waitForConnected(300):
        return False
    sock.write(command.encode())
    sock.waitForBytesWritten(500)
    sock.disconnectFromServer()
    return True


def start_server(window: MainWindow) -> QLocalServer:
    QLocalServer.removeServer(SOCKET_NAME)
    server = QLocalServer(window)
    server.listen(SOCKET_NAME)

    def on_connection():
        conn = server.nextPendingConnection()

        def on_ready():
            cmd = bytes(conn.readAll()).decode(errors="ignore").strip()
            if cmd == "raise":
                window.show_window()
            elif cmd in REMOTE_COMMANDS and REMOTE_COMMANDS[cmd]:
                window.send(REMOTE_COMMANDS[cmd])
            conn.disconnectFromServer()

        conn.readyRead.connect(on_ready)

    server.newConnection.connect(on_connection)
    return server


def main(argv=None) -> int:
    argv = list(sys.argv if argv is None else argv)
    args = argv[1:]

    if "--version" in args:
        print(f"{APP_NAME} {__version__}")
        return 0
    if "--help" in args or "-h" in args:
        print(f"uso: {APP_ID} [--hidden] [--play-pause|--play|--pause|--next|--prev]\n"
              "  --hidden      inicia minimizado na bandeja\n"
              "  --play-pause  etc.: envia o comando à instância em execução\n"
              "  --debug       log detalhado")
        return 0

    logging.basicConfig(level=logging.DEBUG if "--debug" in args else logging.WARNING)

    for flag, cmd in [("--play-pause", "playpause"), ("--play", "play"),
                      ("--pause", "pause"), ("--next", "next"), ("--prev", "prev")]:
        if flag in args:
            return 0 if send_to_running_instance(cmd) else 1

    # Chromium registraria o próprio MPRIS e brigaria com o nosso pelas teclas de mídia.
    flags = ["--disable-features=MediaSessionService,HardwareMediaKeyHandling"]
    if os.geteuid() == 0:  # o sandbox do Chromium não roda como root
        flags.append("--no-sandbox")
    existing = os.environ.get("QTWEBENGINE_CHROMIUM_FLAGS", "")
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = (existing + " " + " ".join(flags)).strip()

    if send_to_running_instance("raise"):
        return 0

    app = QApplication([argv[0]])
    app.setApplicationName(APP_ID)
    app.setApplicationDisplayName(APP_NAME)
    app.setDesktopFileName(APP_ID)
    app.setQuitOnLastWindowClosed(False)

    window = MainWindow(app, start_hidden="--hidden" in args)
    server = start_server(window)  # noqa: F841 (mantém a referência viva)

    def cleanup():
        # A página precisa ser destruída antes do perfil, senão o Qt reclama.
        window._timer.stop()
        window.view.setPage(QWebEnginePage(window))
        sip.delete(window.page)

    app.aboutToQuit.connect(cleanup)
    return app.exec()
