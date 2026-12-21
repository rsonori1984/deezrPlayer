"""Ponte JavaScript entre o app e o player web da Deezer.

Todo o código que depende do site da Deezer fica neste arquivo. Se o site mudar
e algum controle parar de funcionar, é aqui que se ajusta.

Estratégia (do mais ao menos confiável):
  1. objeto global ``window.dzPlayer`` do player web;
  2. ``navigator.mediaSession`` (metadados que o site publica para o navegador);
  3. cliques nos botões do player, por ``data-testid`` ou ``aria-label``.
"""

STATE_JS = r"""
(function () {
  var out = {ok: false, playing: false, title: '', artist: '', album: '',
             cover: '', length: 0, position: 0};
  function seconds(value) {
    var number = parseFloat(value);
    return isFinite(number) && number >= 0 ? number : 0;
  }
  try {
    var p = window.dzPlayer;
    if (p && typeof p.getCurrentSong === 'function') {
      var s = p.getCurrentSong() || {};
      out.ok = true;
      out.playing = !!(p.isPlaying && p.isPlaying());
      out.title = s.SNG_TITLE || '';
      out.artist = s.ART_NAME || '';
      out.album = s.ALB_TITLE || '';
      out.length = parseInt(s.DURATION || 0, 10) || 0;
      if (s.ALB_PICTURE) {
        out.cover = 'https://cdn-images.dzcdn.net/images/cover/' +
                    s.ALB_PICTURE + '/500x500-000000-80-0-0.jpg';
      }
      if (typeof p.getPosition === 'function') {
        out.position = seconds(p.getPosition());
      } else if (typeof p.getCurrentTime === 'function') {
        out.position = seconds(p.getCurrentTime());
      } else if (p.control && typeof p.control.getPosition === 'function') {
        out.position = seconds(p.control.getPosition());
      }
    }
  } catch (e) {}
  if (!out.position) {
    try {
      var media = document.querySelector('audio, video');
      if (media && isFinite(media.currentTime)) {
        out.position = seconds(media.currentTime);
      }
    } catch (e) {}
  }
  if (!out.position) {
    try {
      var state = navigator.mediaSession && navigator.mediaSession.positionState;
      if (state && isFinite(state.position)) {
        out.position = seconds(state.position);
      }
    } catch (e) {}
  }
  try {
    var ms = navigator.mediaSession;
    if (ms && ms.metadata && (!out.title || !out.artist)) {
      out.ok = true;
      out.title = out.title || ms.metadata.title || '';
      out.artist = out.artist || ms.metadata.artist || '';
      out.album = out.album || ms.metadata.album || '';
      if (!out.cover && ms.metadata.artwork && ms.metadata.artwork.length) {
        out.cover = ms.metadata.artwork[ms.metadata.artwork.length - 1].src;
      }
      out.playing = ms.playbackState === 'playing';
    }
  } catch (e) {}
  return JSON.stringify(out);
})()
"""

_COMMAND_TEMPLATE = r"""
(function (action) {
  var BUTTONS = {
    play:  ['[data-testid="play_button_play"]',
            'button[aria-label="Play"]', 'button[aria-label="Reproduzir"]'],
    pause: ['[data-testid="play_button_pause"]',
            'button[aria-label="Pause"]', 'button[aria-label="Pausar"]'],
    next:  ['[data-testid="next_track_button"]',
            'button[aria-label="Next"]', 'button[aria-label="Próxima"]',
            'button[aria-label="Seguinte"]'],
    prev:  ['[data-testid="previous_track_button"]',
            'button[aria-label="Previous"]', 'button[aria-label="Anterior"]']
  };
  function clickAny(list) {
    for (var i = 0; i < (list || []).length; i++) {
      var el = document.querySelector(list[i]);
      if (el) { el.click(); return true; }
    }
    return false;
  }
  function isPlaying() {
    try {
      if (window.dzPlayer && window.dzPlayer.isPlaying) {
        return !!window.dzPlayer.isPlaying();
      }
    } catch (e) {}
    try { return navigator.mediaSession.playbackState === 'playing'; }
    catch (e) { return false; }
  }
  if (action === 'toggle') { action = isPlaying() ? 'pause' : 'play'; }
  try {
    var c = window.dzPlayer && window.dzPlayer.control;
    if (c) {
      if (action === 'play'  && c.play)       { c.play();       return true; }
      if (action === 'pause' && c.pause)      { c.pause();      return true; }
      if (action === 'next'  && c.nextSong)   { c.nextSong();   return true; }
      if (action === 'prev'  && c.prevSong)   { c.prevSong();   return true; }
    }
  } catch (e) {}
  return clickAny(BUTTONS[action]);
})('__ACTION__')
"""

VALID_ACTIONS = {"play", "pause", "toggle", "next", "prev"}


def command_js(action: str) -> str:
    if action not in VALID_ACTIONS:
        raise ValueError(f"ação inválida: {action}")
    return _COMMAND_TEMPLATE.replace("__ACTION__", action)
