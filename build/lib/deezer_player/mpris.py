# NOTA: este arquivo NÃO usa "from __future__ import annotations" de propósito:
# o dbus-fast lê as anotações como strings de assinatura D-Bus ('s', 'b', 'a{sv}').
"""Serviço MPRIS (org.mpris.MediaPlayer2) para teclas de mídia e controles do desktop.

Roda o dbus-fast numa thread própria, com seu event loop asyncio, e conversa com
o Qt por sinais (thread-safe).
"""

import asyncio
import logging
import threading

from PyQt6.QtCore import QObject, pyqtSignal

try:
    from dbus_fast import Variant
    from dbus_fast.aio import MessageBus
    from dbus_fast.service import PropertyAccess, ServiceInterface, dbus_property, method

    HAVE_DBUS = True
except ImportError:  # pragma: no cover
    HAVE_DBUS = False

log = logging.getLogger(__name__)

BUS_NAME = "org.mpris.MediaPlayer2.deezer_player"
OBJECT_PATH = "/org/mpris/MediaPlayer2"
TRACK_PATH = "/org/deezer_player/track/current"
NO_TRACK = "/org/mpris/MediaPlayer2/TrackList/NoTrack"


def build_metadata(state):
    """Converte o estado lido do player em dicionário de metadados MPRIS."""
    if not state or not state.get("title"):
        return {"mpris:trackid": Variant("o", NO_TRACK)}
    meta = {
        "mpris:trackid": Variant("o", TRACK_PATH),
        "xesam:title": Variant("s", state.get("title", "")),
        "xesam:artist": Variant("as", [state.get("artist", "")]),
        "xesam:album": Variant("s", state.get("album", "")),
    }
    if state.get("length"):
        meta["mpris:length"] = Variant("x", int(state["length"]) * 1_000_000)
    if state.get("cover"):
        meta["mpris:artUrl"] = Variant("s", state["cover"])
    return meta


if HAVE_DBUS:

    class _Root(ServiceInterface):
        def __init__(self, svc):
            super().__init__("org.mpris.MediaPlayer2")
            self._svc = svc

        @method()
        def Raise(self):
            self._svc.raise_requested.emit()

        @method()
        def Quit(self):
            self._svc.quit_requested.emit()

        @dbus_property(access=PropertyAccess.READ)
        def CanQuit(self) -> "b":
            return True

        @dbus_property(access=PropertyAccess.READ)
        def CanRaise(self) -> "b":
            return True

        @dbus_property(access=PropertyAccess.READ)
        def HasTrackList(self) -> "b":
            return False

        @dbus_property(access=PropertyAccess.READ)
        def Identity(self) -> "s":
            return "Deezer Player"

        @dbus_property(access=PropertyAccess.READ)
        def DesktopEntry(self) -> "s":
            return "deezer-player"

        @dbus_property(access=PropertyAccess.READ)
        def SupportedUriSchemes(self) -> "as":
            return []

        @dbus_property(access=PropertyAccess.READ)
        def SupportedMimeTypes(self) -> "as":
            return []

    class _Player(ServiceInterface):
        def __init__(self, svc):
            super().__init__("org.mpris.MediaPlayer2.Player")
            self._svc = svc
            self.status = "Stopped"
            self.metadata = build_metadata(None)
            self.position = 0

        @method()
        def Next(self):
            self._svc.next_requested.emit()

        @method()
        def Previous(self):
            self._svc.previous_requested.emit()

        @method()
        def Pause(self):
            self._svc.pause_requested.emit()

        @method()
        def PlayPause(self):
            self._svc.playpause_requested.emit()

        @method()
        def Stop(self):
            self._svc.pause_requested.emit()

        @method()
        def Play(self):
            self._svc.play_requested.emit()

        @method()
        def Seek(self, offset: "x"):
            pass

        @method()
        def SetPosition(self, track_id: "o", position: "x"):
            pass

        @method()
        def OpenUri(self, uri: "s"):
            pass

        @dbus_property(access=PropertyAccess.READ)
        def PlaybackStatus(self) -> "s":
            return self.status

        @dbus_property(access=PropertyAccess.READ)
        def Metadata(self) -> "a{sv}":
            return self.metadata

        @dbus_property(access=PropertyAccess.READ)
        def Rate(self) -> "d":
            return 1.0

        @dbus_property(access=PropertyAccess.READ)
        def MinimumRate(self) -> "d":
            return 1.0

        @dbus_property(access=PropertyAccess.READ)
        def MaximumRate(self) -> "d":
            return 1.0

        @dbus_property(access=PropertyAccess.READ)
        def Volume(self) -> "d":
            return 1.0

        @dbus_property(access=PropertyAccess.READ)
        def Position(self) -> "x":
            return self.position

        @dbus_property(access=PropertyAccess.READ)
        def CanGoNext(self) -> "b":
            return True

        @dbus_property(access=PropertyAccess.READ)
        def CanGoPrevious(self) -> "b":
            return True

        @dbus_property(access=PropertyAccess.READ)
        def CanPlay(self) -> "b":
            return True

        @dbus_property(access=PropertyAccess.READ)
        def CanPause(self) -> "b":
            return True

        @dbus_property(access=PropertyAccess.READ)
        def CanSeek(self) -> "b":
            return False

        @dbus_property(access=PropertyAccess.READ)
        def CanControl(self) -> "b":
            return True


class MprisService(QObject):
    play_requested = pyqtSignal()
    pause_requested = pyqtSignal()
    playpause_requested = pyqtSignal()
    next_requested = pyqtSignal()
    previous_requested = pyqtSignal()
    raise_requested = pyqtSignal()
    quit_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._loop = None
        self._player = None
        self._ready = threading.Event()
        self.active = False

    # -- ciclo de vida ---------------------------------------------------
    def start(self):
        if not HAVE_DBUS:
            log.warning("dbus-fast não instalado: MPRIS desativado")
            return
        threading.Thread(target=self._run, name="mpris", daemon=True).start()
        self._ready.wait(timeout=3)

    def _run(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        try:
            self._loop.run_until_complete(self._main())
        except Exception as exc:  # sem barramento de sessão, nome já em uso etc.
            log.warning("MPRIS indisponível: %s", exc)
        finally:
            self._ready.set()

    async def _main(self):
        bus = await MessageBus().connect()
        self._player = _Player(self)
        bus.export(OBJECT_PATH, _Root(self))
        bus.export(OBJECT_PATH, self._player)
        await bus.request_name(BUS_NAME)
        self.active = True
        self._ready.set()
        await bus.wait_for_disconnect()

    # -- atualização de estado (chamado da thread do Qt) -----------------
    def update(self, state):
        if not self.active or self._loop is None:
            return
        self._loop.call_soon_threadsafe(self._apply, state)

    def _apply(self, state):
        player = self._player
        if player is None:
            return
        has_track = bool(state and state.get("title"))
        status = "Stopped"
        if has_track:
            status = "Playing" if state.get("playing") else "Paused"
        try:
            position = max(0, int(float(state.get("position", 0)) * 1_000_000))
        except (AttributeError, TypeError, ValueError):
            position = 0
        player.position = position
        metadata = build_metadata(state)
        changed = {}
        if status != player.status:
            player.status = status
            changed["PlaybackStatus"] = status
        if _meta_key(metadata) != _meta_key(player.metadata):
            player.metadata = metadata
            changed["Metadata"] = metadata
        if changed:
            player.emit_properties_changed(changed)


def _meta_key(meta):
    return {k: v.value for k, v in meta.items()}
