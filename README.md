# deezrPlayer para Linux

Player **não oficial** de Deezer para Linux, em Python. Embute o player web oficial
(deezer.com) numa janela nativa — você entra com a sua conta e toca as músicas
completas, conforme o seu plano — e adiciona a integração com o desktop:

- **Teclas de mídia e controles do desktop** (play/pause, próxima, anterior) via MPRIS —
  funciona com KDE, GNOME, playerctl, `Super+...` etc.
- **Ícone na bandeja**: fechar a janela mantém a música tocando; clique no ícone para
  mostrar/ocultar, botão do meio para tocar/pausar.
- **Notificações** com artista e música ao trocar de faixa (quando a janela está em segundo plano).
- **Arquivo `.desktop` e ícone**: aparece no menu de aplicativos.
- **Instância única**, login e cookies persistentes, posição/tamanho da janela lembrados.

> Projeto independente, sem vínculo com a Deezer. "Deezer" é marca de seus titulares.
> O app não baixa nem extrai áudio: apenas exibe o player oficial.

## Instalação

Requer Python 3.9+ (com `venv`). Sem sudo:

```bash
./install.sh
```

Depois abra **deezrPlayer** no menu de aplicativos, ou rode `deezrPlayer`.
Para remover: `./install.sh --uninstall`.
Antes de atualizar, feche qualquer instância antiga; a primeira execução migra
automaticamente os dados de `~/.local/share/deezer-player`.

Para testar sem instalar:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e .
python -m deezr_player
```

## Uso

| Ação | Como |
|---|---|
| Tocar/Pausar, próxima, anterior | teclas de mídia, menu da bandeja, ou `deezrPlayer --play-pause / --next / --prev` |
| Mostrar/ocultar janela | clique no ícone da bandeja |
| Iniciar na bandeja | `deezrPlayer --hidden` |
| Recarregar / zoom | `F5` / `Ctrl +`, `Ctrl -`, `Ctrl 0` |
| Voltar / avançar | `Alt+←` / `Alt+→` |
| Sair de verdade | `Ctrl+Q` ou "Sair" na bandeja |

Os comandos `--play-pause` etc. são úteis para atalhos personalizados do seu ambiente.

Os dados de login ficam em `~/.local/share/deezrPlayer`.

### Remover referências antigas no Linux

Ao atualizar com `./install.sh`, o instalador remove o atalho antigo e migra o
ambiente virtual. Na primeira abertura, o app migra o perfil e as configurações.
Feche a versão antiga antes de instalar e abra `deezrPlayer` uma vez antes de
limpar qualquer sobra. Para localizar referências antigas:

```bash
find ~/.local/share ~/.local/bin ~/.config -iname '*deezer-player*' -print 2>/dev/null
```

Se `~/.local/share/deezer-player` ainda existir depois de confirmar que o login
e a reprodução funcionam na nova versão, confira o conteúdo e remova somente o
diretório antigo:

```bash
ls -la ~/.local/share/deezer-player
rm -rf ~/.local/share/deezer-player
```

## Observações

- **Bandeja no GNOME**: o GNOME não mostra ícones de bandeja por padrão. Instale a extensão
  *AppIndicator and KStatusNotifierItem Support*. Sem bandeja, fechar a janela encerra o app.
- **Codecs**: o QtWebEngine do PyPI toca MP3 e FLAC (o que a Deezer usa). Se algum dia
  faltar áudio, use o Qt do sistema (`python3-pyqt6.qtwebengine`) com `--system-site-packages`.
- **Sincronização com o site**: o app lê o estado do player pelo objeto `dzPlayer`, pelo
  `navigator.mediaSession` e pelos botões da página. Se a Deezer mudar o site e algum controle
  parar, ajuste só o arquivo `deezr_player/bridge.py`.
- **Login com Google/Facebook/Apple** abre um pop-up com o mesmo perfil. Se o provedor
  recusar navegadores embutidos, use e-mail e senha.
- Limitações atuais: sem seek no MPRIS (`CanSeek = false`) e sem controle de volume pelo desktop.
- Debug: `deezrPlayer --debug`.

## Estrutura

```
deezr_player/
  app.py      janela, bandeja, notificações, instância única, CLI
  bridge.py   JavaScript que lê/controla o player web
  mpris.py    serviço D-Bus MPRIS (dbus-fast, em thread própria)
  assets/     ícone
```
