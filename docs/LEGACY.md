# Vesper — Vesper Studio

Webapp local para gerenciar a aparência do GNOME no Bluefin/Dakota, a rotação
de papéis de parede pelo XML nativo do GNOME e o papel de parede vivo (vídeo)
com uma extensão própria embutida (**Live Core**, fork do Hanabi). Roda apenas
em `127.0.0.1`, sem nuvem e sem `sudo`.

## Recursos

### Temas

- Tema do Shell via extensão `user-theme` (inclui a opção **Padrão do sistema (Adwaita)**).
- **Verificação de compatibilidade do Shell:** o backend compara as classes CSS
  de `gnome-shell/gnome-shell.css` de cada tema com o tema padrão do GNOME Shell
  instalado (`/usr/share/gnome-shell/gnome-shell-theme.gresource`). Só entram na
  lista do Shell temas com cobertura ≥ 85% dos estilos atuais; os incompatíveis
  são ocultados da lista do Shell e bloqueados no servidor (HTTP 400).
  - No GNOME Shell 51.2 deste sistema: **Padrão (Adwaita)** e **Viparu-Brown**
    (100% de cobertura) são compatíveis. Os 34 temas Yaru de 2021 cobrem ~60%
    e são incompatíveis com o Shell 51 — continuam listados apenas em GTK.
- Tema GTK 3/4 (Adwaita, `adw-gtk3`/`adw-gtk3-dark`, temas Yaru instalados etc.).
  Afeta apps GTK 3 legados e alguns apps GTK 4; apps libadwaita (Configurações,
  Arquivos etc.) seguem o estilo claro/escuro e a cor de destaque, a menos que
  o tema tenha a camada libadwaita (ver abaixo).
- **Tema completo (Viparu-Brown):** ao escolher `Viparu-Brown` em **Tema do
  Shell**, a interface também seleciona `Viparu-Brown` em **Tema GTK 3/4** e,
  ao aplicar, executa o `install-gtk.sh --link` que acompanha o tema
  (`~/.themes/Viparu-Brown/`). Isso instala a camada GTK 4/libadwaita em
  `~/.config/gtk-4.0` (symlinks `gtk.css`, `gtk-dark.css` e `assets`, com
  backup em `~/.local/state/viparu/`), estilizando também Configurações,
  Arquivos e outros apps libadwaita. O servidor também aplica o GTK
  correspondente se receber apenas o tema do Shell pela API.
  - Ao trocar para um tema GTK sem essa camada, ou em **Restaurar padrão
    Bluefin**, o app executa `install-gtk.sh --uninstall` e restaura o backup.
  - O ponteiro da camada fica em
    `~/.local/state/vesper-studio/libadwaita-layer.json`. Se você
    desinstalar o webapp, a camada ativa é preservada (é parte do tema
    escolhido); reinstalar e trocar de tema volta a gerenciá-la.
  - Se o tema não for `Viparu-Brown` (sem `install-gtk.sh` + `gtk-4.0/libadwaita.css`),
    nada é executado.
- Conjunto de ícones e tema do cursor.
- Estilo claro/escuro (`color-scheme`) e cor de destaque (`accent-color`).
- Botão **Restaurar padrão Bluefin**: Shell padrão, GTK/ícones/cursor Adwaita,
  estilo padrão e destaque ardósia.
- Avisa sobre o `ublue-gtk3-theme-sync`, que sincroniza `adw-gtk3` ↔
  `adw-gtk3-dark` conforme o estilo. Os temas instalados nunca são apagados.

### Refine (Flatpak)

O Refine só enxerga temas do usuário se o sandbox permitir. Overrides
aplicados (somente leitura):

```bash
flatpak override --user --filesystem='~/.local/share/themes:ro' page.tesk.Refine
flatpak override --user --filesystem='~/.themes:ro' page.tesk.Refine
```

Depois de aplicar, **feche e reabra o Refine**. O Refine gerencia apenas tema
GTK 3/4, ícones e cursor (não tem opção de tema do Shell), e o mesmo aviso do
libadwaita vale para ele: apps modernos podem ignorar o tema GTK escolhido.
Subpastas que não são temas (ex.: `Wallpapers`, `Theme`) também aparecem na
lista GTK do Refine por limitação dele.

### Papéis de parede

- Pré-visualização do papel atual (rotação ativa, papel dinâmico do Bluefin ou imagem fixa).
- **Rotação automática pela pasta configurada:** usa todas as imagens da pasta
  estática escolhida (não há lista manual); define a duração por imagem
  (0,1 a 10080 minutos) e a transição (0 a 60 s), com gravação atômica de
  `~/.local/share/backgrounds/wallpaper-rotation.xml` (backup `.bak`) e
  ativação imediata pelo `gsettings`.
- Aplicar uma imagem fixa, alterar o enquadramento ou restaurar o papel
  dinâmico padrão do Bluefin (`/var/lib/bluefin/backgrounds/current-bluefin.xml`).
- **Biblioteca de imagens** logo abaixo da configuração estática: miniaturas
  geradas sob demanda, busca e filtro por pasta (31 imagens na pasta Aura,
  por exemplo), com **Mostrar mais**.
- Pastas configuradas pelo seletor de pastas do próprio app; os sublinhados
  refletem a pasta escolhida.

### Papel de parede vivo (Live Core)

- Vídeo no fundo da área de trabalho via extensão **Live Core**, embutida no
  pacote do webapp com nome próprio:
  - UUID `live-core@vesper-studio`
  - schema GSettings `io.github.rgnldo.vesper.live-core`
  - renderer D-Bus `io.github.rgnldo.VesperRenderer`
  - fork renomeado do Hanabi (GPL-3.0), sem dependência de atualização do
    upstream; a fonte do fork vai em `app/live-core/live-core@vesper-studio/`.
- O instalador copia a extensão para
  `~/.local/share/gnome-shell/extensions/live-core@vesper-studio/` e
  compila `io.github.rgnldo.vesper.live-core.gschema.xml` em
  `~/.local/share/glib-2.0/schemas/`.
- **Biblioteca de live wallpapers** logo abaixo do card do papel vivo:
  miniaturas via `ffmpeg` (cache em `~/.cache/vesper-studio/thumbs/`),
  busca, filtro por pasta e ativação com um clique.
- Ações da seção: **Salvar**, **Restaurar**, **Pausar/Retomar** e
  **Ativar/Desativar**. O enquadramento (`Preencher`, `Conter`, `Cobrir`,
  `Reduzir`) é aplicado imediatamente ao ser alterado.
- Ao ativar o vídeo, a extensão upstream do Hanabi (se instalada/habilitada) é
  desabilitada e o Live Core assume; o caminho é reversível.
- **Resiliência e suspensão:** um watchdog no servidor (a cada 5 s, mesmo sem
  página aberta) recria o renderer se houver processos duplicados, nenhum
  renderer com a extensão ativa ou se, depois de retomar de uma suspensão, o
  renderer continuar sendo o mesmo processo de antes (relógio do GStreamer
  defasado). Na retomada, a extensão reinicia o renderer via
  `PrepareForSleep` do logind; o watchdog espera uma carência de 12 s e não
  faz `disable/enable` em paralelo — evitando os 3 reinícios por retomada que
  ocorriam antes. O vídeo pausado pelo usuário não é reiniciado.
- **Histórico:** v1.0.11 corrigiu a corrida watchdog × extensão na suspensão.
- **Após instalar/atualizar o webapp:** o código novo da extensão só é
  carregado pelo GNOME Shell depois de sair e entrar da sessão (Wayland).
  Enquanto isso, o watchdog do servidor já protege o renderer.

### Aplicativos integrados — GNOME Tweaks

O GNOME Tweaks não existe no Flathub nem na imagem do Bluefin Dakota (GNOME OS),
e não há gerenciador de pacotes para instalar o `.deb`. O webapp o distribui
como **AppImage** montado a partir do pacote oficial `gnome-tweaks_*_all.deb` do
Debian (só Python + dados; usa GTK 4, libadwaita e PyGObject do próprio
Bluefin). A aba **Aplicativos** mostra a versão instalada, a última publicada no
Debian e permite **Verificar atualização**, **Atualizar** e **Reinstalar**:

1. consulta o pool do Debian e baixa o `.deb` mais novo;
2. confere no host as typelibs GI exigidas pelo Tweaks (Gtk 4, Adw 1,
   GnomeDesktop 4, GUdev 1, Notify, Pango) e aborta antes de trocar qualquer
   coisa se o GNOME OS tiver removido alguma;
3. extrai o pacote, reescreve `gtweak/defs.py` para caminhos relativos ao
   `APPDIR`, cria o `AppRun`, compila o schema e gera o AppImage com o
   `appimagetool` (baixado uma vez para `~/.cache/vesper-studio/gnome-tweaks`);
4. testa o AppImage novo: `--version` precisa bater com a versão upstream e o
   app precisa permanecer aberto por alguns segundos em um barramento D-Bus
   privado (teste de abertura real);
5. só então substitui `~/Applications/GnomeTweaks` (gravação atômica), atualiza
   ícones, atalho, symlink `~/.local/bin/gnome-tweaks` e a entrada
   **GNOME Tweaks** no `installations.json` do AppManager. A versão anterior
   fica em `~/Applications/.GnomeTweaks.previous`; se qualquer etapa após a
   troca falhar, o binário anterior é restaurado automaticamente.

A verificação de versão consulta o Debian em segundo plano (cache de 10 min no
estado local); o uso do Tweaks não precisa de internet. A atualização só é
executada quando você clica e confirma, usa apenas diretórios do usuário e não
chama `sudo`. Se o Tweaks estiver aberto, feche e reabra depois de atualizar;
se o AppManager estiver aberto, reinicie-o para recarregar os dados do app.
O estado do gerenciador fica em `~/.local/state/vesper-studio/gnome-tweaks.json`.

### Webapp

- Servidor Python (stdlib) em `127.0.0.1`, porta dinâmica, com token CSRF,
  validação de `Host`/`Origin` e validação de caminhos de imagem.
- Interface servida em pt-BR; pode ser instalada como PWA no navegador
  (ícones 192/512 e service worker para os arquivos estáticos).
- Janela própria pelo Brave Flatpak (`--app=URL`), com fallback para o
  navegador padrão via `xdg-open`. A saída do Brave é gravada em
  `~/.local/state/vesper-studio/browser.log` (não mais em `/dev/null`):
  se o `flatpak run` sair com erro nos primeiros instantes, o launcher registra
  o motivo e tenta abrir pelo navegador padrão; se nada abrir, mostra uma
  notificação com a URL e o caminho do log.
- Desinstalação pela própria interface (aba **Sobre** → **Desinstalar webapp**)
  ou pelo comando `vesper-studio-uninstall`. O AppImage do GNOME Tweaks e
  seu registro no AppManager são preservados (são um app separado).
- Aba **Aplicativos**: status do GNOME Tweaks, verificação de atualização no
  Debian, atualização/reinstalação com teste de fumaça e rollback.

### GNOME OS

O Bluefin Dakota é baseado no GNOME OS (`ID_LIKE="org.gnome.os"`: `/usr` somente
leitura, sem gerenciador de pacotes, atualizações pela imagem). O app foi
revisado para esse ambiente:

- **Tudo é gravado em diretórios do usuário** (`~/.local`, `~/.config`,
  `~/.cache`, `~/.themes`, `~/.icons`, `~/.config/gtk-4.0`); nada em `/usr` ou
  `/etc`. A extensão Live Core e o schema GSettings ficam em
  `~/.local/share/...` e funcionam no GNOME OS.
- **User Themes não vem por padrão no GNOME OS.** Sem a extensão
  `user-theme@gnome-shell-extensions.gcampax.github.com` (e o schema
  `org.gnome.shell.extensions.user-theme`), o seletor **Tema do Shell** fica
  desativado com aviso e o servidor recusa a operação com mensagem clara, sem
  aplicar nada parcialmente. Instale-a pelo app Extensões (extensions.gnome.org)
  para habilitar; GTK, ícones, cursor, estilo e destaque funcionam sem ela.
- **Sem `/var/lib/bluefin/backgrounds/current-bluefin.xml`** (GNOME OS puro), o
  botão **Restaurar** volta ao papel de parede padrão do GNOME
  (`gsettings reset`) em vez de dar erro.
- **XML padrão do Bluefin no GNOME Shell 51:** os `NN-bluefin.xml` da imagem não
  têm declaração `<?xml ...?>`; o Shell 51 detecta o arquivo como `text/plain` e
  falha (`Gly.LoaderError: Unknown image format: text/plain`). O botão
  **Restaurar** grava uma cópia normalizada com a declaração em
  `~/.local/share/backgrounds/bluefin-default.xml` e aponta o `picture-uri` para
  ela. O utilitário `bluefin-wallpaper-fixed` (instalado em `~/.local/bin`) e o
  timer de usuário `bluefin-wallpaper-fixed.timer` atualizam essa cópia
  diariamente com o mesmo mês/hemisfério do serviço do Bluefin
  (`bluefin-dynamic-wallpaper`), sem nunca sobrescrever um papel pessoal (imagem
  fixa, rotação ou live wallpaper). A rotação do app já gera o XML com
  declaração e carrega normalmente. O bug do sistema foi reportado em
  projectbluefin/dakota#2258.
- **Miniaturas:** `ffmpeg` (vídeos) e Pillow (imagens) são usados quando
  presentes; sem eles as bibliotecas continuam funcionando, com fallback de
  texto no lugar da miniatura. `tgz` de tema curado usa Python 3.12+ para
  extração segura (`tarfile` com `filter="data"`).
- **Extensão Live Core:** declara `shell-version: ["50", "51"]`. No Dakota a
  validação de versão de extensão está desligada
  (`org.gnome.shell disable-extension-version-validation = true`); em GNOME OS
  com validação ativa, uma versão maior do Shell (ex.: 52) bloqueará a extensão
  até o fork ser atualizado. O watchdog do servidor e o runtime Python
  continuam funcionando.

## Instalação

Requisitos: Python 3 no host, `gsettings`/`dconf` (GNOME) e, para as
miniaturas, `ffmpeg` (vídeos) e Pillow (imagens; opcional, sem ele as imagens
ficam sem miniatura). O sistema atual já atende a esses requisitos.

```bash
cd ~/Projetos/vesper-studio
./install.sh
```

O instalador não usa `sudo` e instala somente para o usuário atual:

| Item | Caminho |
| --- | --- |
| Aplicativo | `~/.local/share/vesper-studio/` |
| Launcher | `~/.local/bin/vesper-studio` |
| Desinstalador | `~/.local/bin/vesper-studio-uninstall` |
| Atalho no menu | `~/.local/share/applications/vesper-studio.desktop` |
| Ícone | `~/.local/share/icons/hicolor/scalable/apps/vesper-studio.svg` |
| Estado do servidor | `~/.local/state/vesper-studio/` |
| Cache de miniaturas | `~/.cache/vesper-studio/thumbs/` |
| Ponteiro da camada GTK 4 | `~/.local/state/vesper-studio/libadwaita-layer.json` |
| Camada GTK 4 ativa (libadwaita) | `~/.config/gtk-4.0/{gtk.css,gtk-dark.css,assets}` (backup `*.layer-backup`; o tema Viparu usa backup próprio em `~/.local/state/viparu/`) |
| Extensão Live Core | `~/.local/share/gnome-shell/extensions/live-core@vesper-studio/` |
| Schema da extensão | `~/.local/share/glib-2.0/schemas/io.github.rgnldo.vesper.live-core.gschema.xml` |

Ele respeita `XDG_DATA_HOME`, `XDG_STATE_HOME` e `XDG_CACHE_HOME` quando definidos.

## Instalar em outra máquina

Gere os artefatos distribuíveis no projeto:

```bash
./release.sh          # cria dist/ (ou: ./release.sh <diretório>)
```

Isso produz em `dist/`:

- `vesper-studio-v<versão>.tar.gz` + `.sha256` — pacote do projeto;
- `instalador-vesper-studio.sh` — **instalador único** com o pacote
  embutido (base64), que funciona **sem internet**: basta Python 3 e `tar`.

Na outra máquina (Bluefin ou qualquer GNOME), escolha uma opção:

```bash
# Opção 1: instalador único, sem internet
./instalador-vesper-studio.sh

# Opção 2: só o install.sh, instalando de um tarball
./install.sh --download ~/Downloads/vesper-studio-v1.2.0.tar.gz
./install.sh --download https://exemplo.org/vesper-studio-v1.2.0.tar.gz
./install.sh --download --sha256 <hash> https://exemplo.org/pacote.tar.gz

# Opção 3: último release publicado no GitHub
./install.sh --download --repo dono/vesper-studio
# ou: VESPER_STUDIO_REPO=dono/vesper-studio ./install.sh --download
```

Notas do modo `--download`:

- A FONTE pode ser uma URL http(s) do `.tar.gz`, um caminho de tarball local
  ou uma pasta do projeto já extraída.
- Quando existe um arquivo `<pacote>.sha256` junto à URL, o checksum é
  verificado automaticamente; `--sha256 HASH` exige um hash específico.
- Sem FONTE, usa `VESPER_STUDIO_DOWNLOAD_URL` ou o asset `.tar.gz` do último
  release do repositório indicado por `--repo`/`VESPER_STUDIO_REPO`.
- Os arquivos baixados são temporários; após instalar, o webapp fica em
  `~/.local/share/vesper-studio` (independente do pacote).
- Para publicar: crie um release no GitHub e envie o tarball e o `.sha256`
  gerados em `dist/`.

Remoção em qualquer máquina:

```bash
vesper-studio-uninstall
# ou
./instalador-vesper-studio.sh --uninstall
```

## Uso

- Abra **Vesper** no menu de aplicativos ou execute:

```bash
vesper-studio
```

O servidor local é iniciado sob demanda e reutilizado nas próximas aberturas.
A janela é aberta em modo aplicativo pelo Brave Flatpak; se ele não estiver
disponível, o navegador padrão é usado.

Outros comandos úteis:

```bash
vesper-studio --serve        # inicia/reutiliza o servidor e mostra a URL
vesper-studio --url          # imprime apenas a URL do servidor
vesper-studio --status       # verifica se o servidor está ativo
vesper-studio --stop         # encerra apenas o servidor local
vesper-studio --foreground   # executa em primeiro plano (depuração)
vesper-studio --help
```

Variáveis opcionais do launcher:

- `VESPER_STUDIO_NO_BROWSER=1`: não abre o navegador, apenas inicia o servidor.
- `VESPER_STUDIO_BROWSER=/caminho/do/navegador`: usa outro navegador Chromium
  (chamado como `Navegador --app=URL`).
- `VESPER_STUDIO_PORT=8765`: porta apenas para `--foreground`.

### Se a janela não abrir

1. Confira se o servidor está de pé: `vesper-studio --status`. Se não
   estiver, `vesper-studio --no-browser` inicia e mostra a URL.
2. Veja o erro do navegador em `~/.local/state/vesper-studio/browser.log`.
3. Se aparecer `bwrap: Can't find source path /run/user/<uid>/doc/by-app/com.brave.Browser`,
   o portal de documentos do usuário perdeu a montagem FUSE (costuma acontecer
   depois de uma sessão D-Bus privada encerrar o `xdg-desktop-portal`
   particular). Restaure com:
   `systemctl --user restart xdg-document-portal.service`
   e tente abrir de novo — o diretório `/run/user/<uid>/doc/by-app` deve voltar
   a existir e o `flatpak run` volta a funcionar. O teste de abertura do GNOME
   Tweaks no Bluefin Studio usa o D-Bus real justamente para não provocar esse
   conflito.

### Dicas de uso da interface

- Em **Temas**, escolha as opções e clique em **Aplicar alterações**. O botão
  **Descartar** volta aos valores atuais do sistema. A lista **Tema do Shell**
  mostra somente temas compatíveis com a versão atual do GNOME Shell; a nota
  abaixo informa quantos temas antigos foram ocultados e continuam disponíveis
  apenas para GTK 3 legado. Ao selecionar `Viparu-Brown` no Shell, o GTK muda
  junto para o tema completo e a nota de camada libadwaita aparece no card
  **Tema GTK 3/4**. O botão **Aplicar alterações** mostra `Aplicando…` apenas
  enquanto a requisição está em andamento e volta ao normal ao concluir
  (inclusive em erro).
- Em **Papéis de parede**, a biblioteca de imagens fica logo abaixo da
  configuração estática e a biblioteca de live wallpapers logo abaixo do card
  **Papel de parede vivo**. Clique em uma imagem para ampliar ou no ícone de
  tela para defini-la como papel fixo; clique em um vídeo para ativá-lo como
  papel de parede vivo. A rotação usa automaticamente todas as imagens da
  pasta estática — basta clicar em **Salvar** no card de rotação.
- O enquadramento (`zoom`, `scaled`, `stretched`, `centered`, `spanned`,
  `wallpapered`) pode ser alterado no topo da aba; no papel vivo, o
  **Enquadramento** é aplicado na hora.
- **Restaurar** no card de rotação restaura o papel dinâmico padrão do
  Bluefin, mas não apaga o XML da sua rotação.
- Em **Aplicativos**, o card **GNOME Tweaks** mostra a versão do app, o pacote
  instalado, a última versão no Debian, a data da última verificação e o
  registro no AppManager. **Verificar atualização** consulta o Debian na hora;
  **Atualizar** só habilita quando há versão mais nova; **Reinstalar** refaz o
  AppImage mesmo sem versão nova (útil para testar ou recuperar uma instalação).
  O progresso e eventuais erros aparecem no próprio card.
- Para instalar como PWA, use o botão **Instalar como app no navegador** (quando
  o navegador oferecer a instalação) na aba **Sobre**.

## Desinstalação

Pela interface: aba **Sobre** → **Desinstalar webapp** e confirme.

Ou pelo terminal:

```bash
vesper-studio-uninstall
# ou, na raiz do projeto:
./uninstall.sh
```

O que é removido: aplicativo instalado, launcher, desinstalador, atalho no menu,
ícone, servidor local (processo e arquivos de estado), cache de miniaturas e a
extensão embutida **Live Core** (pasta em `~/.local/share/gnome-shell/extensions/`
e schema em `~/.local/share/glib-2.0/schemas/`).

O que é preservado: seus temas, papéis de parede, o XML de rotação
(`~/.local/share/backgrounds/wallpaper-rotation.xml` e `.bak`), pastas
configuradas em `~/.config/vesper-studio/`, demais configurações do
GNOME e o código-fonte em `~/Projetos/vesper-studio`.
Uma instalação PWA feita manualmente no navegador é gerenciada pelo próprio
navegador.

## Estrutura do projeto

```text
vesper-studio/
├── app/
│   ├── server.py                 # servidor HTTP local + integração GNOME/XML + watchdog
│   ├── tweaks.py                 # GNOME Tweaks em AppImage: consulta, rebuild, teste e rollback
│   ├── live-core/                # extensão Live Core embutida (fork do Hanabi, GPL-3.0)
│   │   └── live-core@vesper-studio/
│   │       ├── extension.js
│   │       ├── metadata.json
│   │       ├── io.github.rgnldo.vesper.live-core.gschema.xml
│   │       └── renderer/{renderer.js,stylesheet.css}
│   └── static/
│       ├── index.html            # interface (pt-BR)
│       ├── style.css
│       ├── app.js
│       ├── icon.svg              # ícone do app
│       ├── icons/icon-{48,64,128,192,256,512}.png
│       ├── theme-thumbs/          # miniaturas dos temas curados
│       ├── manifest.webmanifest
│       └── sw.js                 # service worker (cache só de /static)
├── bin/
│   ├── vesper-studio      # launcher
│   └── vesper-studio-uninstall
├── tools/
│   └── instalador-standalone.sh  # cabeçalho do instalador único
├── install.sh                    # instala local ou com --download (outra máquina)
├── uninstall.sh
├── release.sh                    # gera dist/ (tarball, .sha256, instalador único)
└── README.md
```

## Segurança e preservação de dados

- O servidor escuta apenas em endereço local e recusa requisições com `Host`
  externo, `Origin` de outra origem/porta ou token CSRF ausente/errado.
- Imagens só podem ser lidas de `~`, `/usr/share/backgrounds` e
  `/var/lib/bluefin/backgrounds`; a rotação aceita imagens existentes e com
  extensão suportada.
- A atualização do GNOME Tweaks só baixa do pool oficial do Debian
  (`deb.debian.org`) e o `appimagetool` do repositório oficial do AppImageKit no
  GitHub; o `.deb` é validado (pacote `gnome-tweaks`, arquitetura `all`) e
  extraído com `tarfile` e `filter="data"`. O AppImage novo é testado antes de
  substituir o atual, e a versão anterior fica disponível para rollback.
- O XML é gravado em arquivo temporário e movido atomicamente; antes disso, a
  versão anterior é copiada para `wallpaper-rotation.xml.bak`.
- A desinstalação remove apenas caminhos conhecidos do webapp; nunca apaga
  temas, wallpapers, XML de rotação ou o código-fonte.
- Modo de teste do backend: `VESPER_STUDIO_DRY_RUN=1` bloqueia escritas em
  `gsettings`/`dconf`/extensões, e `VESPER_STUDIO_ROTATION_XML=/caminho/xml`
  redireciona a leitura/gravação do XML para testes sem tocar no arquivo real.
