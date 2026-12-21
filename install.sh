#!/usr/bin/env bash
# Instala o Deezer Player para o usuário atual (sem sudo).
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PREFIX="${HOME}/.local"
VENV="${PREFIX}/share/deezer-player/venv"
BIN="${PREFIX}/bin"
APPS="${PREFIX}/share/applications"
ICONS="${PREFIX}/share/icons/hicolor/scalable/apps"

if [[ "${1:-}" == "--uninstall" ]]; then
    rm -rf "${PREFIX}/share/deezer-player/venv"
    rm -f "${BIN}/deezer-player" "${APPS}/deezer-player.desktop" "${ICONS}/deezer-player.svg"
    echo "Removido. Seus dados de login ficam em ~/.local/share/deezer-player (apague se quiser)."
    exit 0
fi

command -v python3 >/dev/null || { echo "python3 não encontrado"; exit 1; }
mkdir -p "${BIN}" "${APPS}" "${ICONS}"

echo "==> Criando ambiente virtual em ${VENV}"
python3 -m venv "${VENV}"
"${VENV}/bin/pip" install --quiet --upgrade pip
echo "==> Instalando dependências (PyQt6 + QtWebEngine; ~150 MB)"
"${VENV}/bin/pip" install --quiet "${SRC}"

cat > "${BIN}/deezer-player" <<EOF
#!/usr/bin/env bash
exec "${VENV}/bin/python" -m deezer_player "\$@"
EOF
chmod +x "${BIN}/deezer-player"

install -m 644 "${SRC}/deezer_player/assets/deezer-player.svg" "${ICONS}/deezer-player.svg"
sed "s|^Exec=.*|Exec=${BIN}/deezer-player %U|" "${SRC}/deezer-player.desktop" > "${APPS}/deezer-player.desktop"

command -v update-desktop-database >/dev/null && update-desktop-database "${APPS}" || true
command -v gtk-update-icon-cache >/dev/null && gtk-update-icon-cache -q "${PREFIX}/share/icons/hicolor" || true

echo "==> Pronto! Procure por 'Deezer Player' no menu de aplicativos ou rode: deezer-player"
case ":${PATH}:" in *":${BIN}:"*) ;; *) echo "Aviso: ${BIN} não está no seu PATH." ;; esac
