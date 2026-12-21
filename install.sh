#!/usr/bin/env bash
# Instala o deezrPlayer para o usuário atual (sem sudo).
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${HOME}/.local"
DATA_DIR="${PREFIX}/share/deezrPlayer"
LEGACY_DATA_DIR="${PREFIX}/share/deezer-player"
VENV="${DATA_DIR}/venv"
BIN="${PREFIX}/bin"
APPS="${PREFIX}/share/applications"
ICONS="${PREFIX}/share/icons/hicolor/scalable/apps"

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -rf "${VENV}" "${LEGACY_DATA_DIR}/venv"
    rm -f "${BIN}/deezrPlayer" "${BIN}/deezer-player"
    rm -f "${APPS}/deezrPlayer.desktop" "${APPS}/deezer-player.desktop"
    rm -f "${ICONS}/deezrPlayer.svg" "${ICONS}/deezer-player.svg"
    echo "Removido. Os dados de login permanecem em ~/.local/share/deezrPlayer."
    exit 0
fi

command -v python3 >/dev/null || { echo "python3 não encontrado"; exit 1; }
if [[ -d "${LEGACY_DATA_DIR}" ]]; then
    if [[ ! -e "${DATA_DIR}" ]]; then
        mv "${LEGACY_DATA_DIR}" "${DATA_DIR}"
    elif [[ -d "${LEGACY_DATA_DIR}/venv" && ! -e "${VENV}" ]]; then
        mv "${LEGACY_DATA_DIR}/venv" "${VENV}"
    fi
fi
mkdir -p "${BIN}" "${APPS}" "${ICONS}"
rm -f "${BIN}/deezer-player" "${APPS}/deezer-player.desktop" "${ICONS}/deezer-player.svg"

echo "==> Criando ambiente virtual em ${VENV}"
python3 -m venv "${VENV}"
"${VENV}/bin/pip" show deezer-player >/dev/null 2>&1 && \
    "${VENV}/bin/pip" uninstall --yes deezer-player
"${VENV}/bin/pip" install --quiet --upgrade pip
echo "==> Instalando dependências (PyQt6 + QtWebEngine; ~150 MB)"
"${VENV}/bin/pip" install --quiet "${SRC}"

cat > "${BIN}/deezrPlayer" <<EOF
#!/usr/bin/env bash
exec "${VENV}/bin/python" -m deezr_player "\$@"
EOF
chmod +x "${BIN}/deezrPlayer"

install -m 644 "${SRC}/deezr_player/assets/deezrPlayer.svg" "${ICONS}/deezrPlayer.svg"
sed "s|^Exec=.*|Exec=${BIN}/deezrPlayer %U|" "${SRC}/deezrPlayer.desktop" > "${APPS}/deezrPlayer.desktop"

command -v update-desktop-database >/dev/null && update-desktop-database "${APPS}" || true
if command -v gtk-update-icon-cache >/dev/null; then
    gtk-update-icon-cache -q -f -t "${PREFIX}/share/icons/hicolor"
fi

echo "==> Pronto! Procure por 'deezrPlayer' no menu de aplicativos ou rode: deezrPlayer"
case ":${PATH}:" in *":${BIN}:"*) ;; *) echo "Aviso: ${BIN} não está no seu PATH." ;; esac
