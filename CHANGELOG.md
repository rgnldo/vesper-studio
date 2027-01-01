# Changelog

## 0.2.17

- Segurança e dados: Live Core, Blur my Shell e temas do feed são instalados
  por troca atômica de pasta, com a versão anterior guardada em
  ~/.local/state/vesper-studio/backups. O clone do Blur my Shell não é mais
  instalado por cima da cópia da distro, e temas autorais só substituem pastas
  geradas pelo Vesper.
- Feed curado: mesmos limites do catálogo (128 MB, entradas, caminhos e links);
  o download não bloqueia mais as outras ações.
- Live Core: “não mostrar na tela de bloqueio” passa a valer com o desfoque do
  Blur my Shell ativo. Após atualizar, saia e entre novamente na sessão.
- Vídeo: uma ativação que falha volta ao estado anterior; o reparo automático
  não concorre com ações do usuário; extensões em ERROR não contam como
  carregadas. O tema avisa quando a User Themes não pôde ser ativada.
- Desempenho: o estado é lido com 12 processos em vez de 58.
- Servidor local: tempo limite de conexão e bloqueio de carregamento por
  páginas de outros sites.
- Papéis de parede: painel “Agora na tela” com prévia grande e ações rápidas,
  sub-abas Imagens, Vídeos e Tela de login, galerias com selo do item em uso e
  confirmação antes de trocar o vídeo por uma imagem.
- Edição consistente: controles imediatos têm o selo “Aplica na hora”; os
  demais usam a barra “Alterações pendentes · Descartar/Salvar”, que envia só
  o que mudou. O estado é atualizado ao focar a janela e a cada 20 s, e o
  relogin aparece num aviso fixo com “Verificar novamente”.
- Blur my Shell passou do Catálogo para Aparência.
- Acessibilidade: mais contraste, anel de foco visível, erros anunciados como
  alerta, seletor de pastas modal e campos numéricos validados.

## 0.2.16

- Live Core: quando o JavaScript da extensão é atualizado depois que a sessão
  do GNOME iniciou, o Vesper passa a indicar “Relogin necessário” e bloqueia
  novas ativações até sair e entrar novamente, em vez de mostrar a extensão
  antiga como atual. A integração do vídeo com o Blur my Shell foi validada em
  sessão GNOME 51 isolada (v78 e v81) na área de trabalho, no painel e na
  visão geral.
- Catálogo: busca no GNOME-Look por temas do Shell, GTK 4, ícones e cursores,
  com prévias, autor, escolha do arquivo e download de pacotes gratuitos.
- Catálogo: importação local de ZIP/TAR (até 128 MB) e remoção pela lixeira de
  conjuntos do usuário que não estejam em uso. Instalações nunca substituem
  conjuntos existentes; instaladores de terceiros não são executados.
- Todo o Vesper: os controles de ativar e desativar usam a mesma chave
  deslizante no estilo GNOME, azul quando ligada.
- Compatibilidade GTK 4: temas com CSS inválido para o GTK instalado são
  ocultados em Aparência e recusados na importação, no catálogo e na ativação
  da camada GTK 4. O parser da versão instalada do GTK valida o CSS antes;
  o tema em uso é preservado quando outro é recusado.

## 0.2.15

- Live Core: atualiza o fundo compartilhado do GNOME ao ativar, desativar e
  retomar o vídeo, mantendo o Blur my Shell sincronizado com a área de trabalho.
  Após abrir a atualização, saia e entre na sessão para carregar a extensão.
- Aparência: os temas do Shell, ícones e cursores usam o mesmo cartão de
  seleção. As prévias mostram até três amostras de cada conjunto instalado.

## 0.2.14

- Papéis de parede: a prévia acompanha o vídeo ativo. Aplicar uma imagem,
  rotação ou fundo do Bluefin desliga o Live Core sem apagar o vídeo escolhido.
- Rotação de imagens: lista recolhida, com contagem e indicação de arquivos ausentes.
- Catálogo: ative ou desative o Blur my Shell e ajuste seis áreas individualmente
  sem reinstalar a extensão ou reaplicar o preset.

## 0.2.13

- Abrir o Vesper novamente traz a janela existente para frente e mantém o
  servidor local ativo. Removido o botão “Restaurar padrão Bluefin”.

- Live Core: mantém os filtros de janelas após bloquear e desbloquear o GNOME
  com outras extensões de papel de parede. Após a atualização, saia e entre
  novamente na sessão para carregar o código novo.
- Aparência: miniaturas selecionáveis de ícones e cursores instalados.
- Temas autorais: variante Adwaita clara ou escura para aplicativos e
  decorações GTK 3. Preserva a pasta GTK 3 existente durante a migração.

## 0.2.12

- Autostart da rotação por login: removido o `sh -c` com aspas aninhadas que
  o gnome-session-service rejeitava (`couldn't be parsed`). O desktop volta a
  `Exec=gjs "<login.js>"` e o próprio `login.js` segura o processo por 1,2 s
  (`GLib.usleep`) para o escopo do systemd do GNOME anexar sem erro.
- O autostart/auxiliar existente é regravado ao abrir o Vesper, mantendo as
  preferências de rotação salvas.

## 0.2.11

- Live Core: normaliza `MetaWindowActor`/`MetaWindow` ao filtrar a janela do
  renderer (`isRendererWindow`), corrigindo o vídeo aparecendo como janela na
  visão geral do GNOME 51.2. O gerenciador também passa a reconhecer a janela
  pelo título mesmo se a consulta ao cliente Wayland falhar.
- Atualização da extensão Live Core é recarregada automaticamente ao abrir o
  Vesper (sem exigir logout), incluindo a versão instalada anterior.

## 0.2.10

- Layout de Papéis de parede: a lista “Imagens na rotação” agora exibe
  miniaturas (86×56), índice, caminho e botão Remover em cada item, incluindo
  o marcador visual de imagem ausente — retomando o padrão funcional da 0.1.16.
  As bibliotecas de imagens e vídeos continuam com miniaturas em 16:9.

## 0.2.9

- Correções a partir dos logs reais:
  - Rotação automática: a lista de imagens voltou a ser exibida, com marcação
    “Ausente” e botão Remover; salvar não falha mais por imagens apagadas do
    XML. Também permite substituir a lista pelas imagens da biblioteca atual.
  - Papel de parede vivo: vídeo atual apagado/renomeado deixa de manter o
    estado ativo, não gera requisições 404 de miniatura no GDM nem reinícios
    do renderer pelo watchdog; a interface avisa e permite escolher outro.
  - GDM: prévia de vídeo não envia mais `v=` vazio.
  - Autostart da rotação: o `Exec` mantém o processo vivo por 2 s para o
    escopo do systemd do GNOME registrar sem erro; o arquivo é atualizado ao
    abrir o Vesper sem alterar as preferências salvas.

## 0.2.8

- Revisão geral de fluxos, UX e layout:
  - Fontes: aceita descrições Pango com sufixo de peso (`@wght=700`) e
    respeita `titlebar-uses-system-font` com opção explícita na interface.
  - Ajustes do GNOME: todos os campos são validados antes de qualquer
    gravação (sem aplicação parcial quando outro campo é inválido).
  - Camada GTK 4: detecção não considera mais registros antigos quando o
    `gtk.css` do usuário é outro arquivo; links simbólicos próprios são
    preservados como backup e restaurados.
  - Prévia do papel de parede, miniaturas e GDM em proporção 16:9 fixa no
    WebKitGTK (contêiner com `aspect-video`, sem altura variável pela imagem).
  - Texto da aba Sobre atualizado para as fontes de GDM disponíveis.

## 0.2.7

- Papéis de parede: restaurada a escolha das pastas das bibliotecas de
  imagens e de live wallpapers, filtros por pasta e busca.
- Papel de parede vivo: restaurados pausa automática, rotação de vídeos
  (por intervalo ou login, diretório, ordem, duração), raio do canto,
  modo economia e seleção visual do vídeo ativo.
- Tela de login (GDM): restaurada a escolha da fonte (vídeo atual, wallpaper,
  biblioteca ou último JPEG) e o envio corrigido para gerar o quadro.

## 0.2.6

- A miniatura **Adwaita (padrão)** substitui o botão de restauração do Shell.
  Restaurar apenas o Shell preserva a camada GTK 4 dos aplicativos.
- Confirmações de restauração, aplicação de tema com edições pendentes e
  desinstalação aparecem na própria interface, com opção de cancelar.
- **Restaurar padrão Bluefin** só avisa sobre descarte quando há edições pendentes.

## 0.2.5

- Nova navegação: Aparência, Catálogo, Papéis de parede, Ajustes e Sobre.
- Galeria de miniaturas ilustrativas para escolher o tema do Shell, com
  indicação do tema em uso e da seleção pendente.
- Rascunhos preservados ao mudar de seção, avisos com botão de fechar e
  confirmação antes de descartar edições ao aplicar um tema autoral.
- Layout responsivo em Inicialização automática e no catálogo de temas.

## 0.2.4

- Correção do tema autoral (Liquid Glass e demais): ao aplicar um tema autoral,
  o rascunho da aba ficava desatualizado e marcava "alterações pendentes";
  clicar em **Aplicar alterações** reaplicava o rascunho antigo e revertia o
  tema. O rascunho agora acompanha mudanças externas quando não há edição
  pendente, e reset/aplicação autoral o sincronizam explicitamente.
- Cartão de tema autoral mostra **Em uso** / botão **Aplicado** quando o tema
  está ativo no Shell e no GTK 4, em vez de continuar exibindo "Aplicar".
- Compatibilidade no feed reorganizada: o selo longo sobre a miniatura saiu e
  virou uma linha de status compacta no corpo do cartão ("Compatível com GNOME
  X.Y · N%"), sem sobrepor a imagem; "Instalado" fica como pill discreta.
- GNOME Tweaks assumido de forma mais completa na aba Temas:
  - **Fontes**: fonte da interface, de documentos, monoespaçada e títulos de
    janela (legado), suavização (antialiasing) e hinting, com validação
    "Família tamanho" e aplicação via gsettings (`POST /api/desktop-tweaks`).
  - **Inicialização automática**: lista os apps de `~/.config/autostart`,
    ativa/desativa cada um, remove entradas, adiciona aplicativos instalados
    ou comandos próprios (`POST /api/startup-apps/add|toggle|remove`),
    incluído em `state.startup`.
  - Cartões extraídos para `src/views/GnomeTweaks.tsx`.

## 0.2.3

- UX alinhada (2ª passada, a partir das capturas):
  - `Card`: o cabeçalho não quebra mais a pill para baixo em cartões de meia
    largura (`min-w-0 flex-1` no título).
  - Temas: "Ícones" e "Cursor" agora são um único cartão ("Ícones e cursor"),
    eliminando o buraco no grid; a barra de ações deixou de ser sticky e não
    cobre mais o conteúdo.
  - Papéis de parede: o cartão "Rotação de papéis de parede" virou wide (sem
    coluna vazia), com os campos em 3 colunas.
  - Selects e checkboxes próprios na paleta da interface (`appearance-none` +
    seta, caixa customizada) — o `<select>`/checkbox nativos do WebKitGTK
    usavam o cinza do tema GTK e destoavam; novo `TextInput` compartilhado e
    spinners nativos dos campos numéricos removidos.
  - Miniaturas dos cartões (feed e temas autorais) no mesmo quadro
    (`h-36`, `object-contain`, pill no canto superior direito).

## 0.2.2

- Removida a aba **Aplicativos** e o gerenciador externo do GNOME Tweaks
  (`app/tweaks.py`, rotas `/api/tweaks/*`, `--hidden-import tweaks` no build):
  o Vesper assume as funções do Tweaks.
- A aba Temas ganhou o cartão **Ajustes do GNOME**: botões da barra de título
  (minimizar/maximizar/fechar), escala de texto (0,80×–2,00×), segundos/dia da
  semana/data no relógio e porcentagem da bateria na barra superior, gravados
  direto em `org.gnome.desktop.wm.preferences` e `org.gnome.desktop.interface`
  (`POST /api/desktop-tweaks`, também em `state.desktop_tweaks`).
- UX alinhada entre as seções: cabeçalho de página (título + descrição) igual em
  Temas, Papéis de parede e Sobre; cartões com o mesmo padding/raio/tipografia;
  grid e espaçamentos padronizados (`gap-5`); componentes `PageHeader` e
  `Check` compartilhados em `src/components/ui.tsx`.

## 0.2.1

- Janela Tauri: a barra de título/botões de cima (chrome GTK 3) agora é sempre
  escura (`GTK_THEME=Adwaita:dark` no binário), acompanhando o aplicativo —
  os temas autorais são GTK 4/libadwaita e antes o chrome caía no Adwaita claro.
- Cabeçalho e Sobre: logo do Vesper ao lado do nome e versão em destaque
  (pill `v0.2.1`); o título da janela nativa também informa a versão.

## 0.2.0

- Interface reescrita em **React 19 + TypeScript + Vite + Tailwind 4**
  (`src/`) no fluxo do ArrumAI: componentes por aba (Temas, Papéis de parede,
  Aplicativos, Sobre), toasts, rascunho de tema com "Aplicar alterações" e
  prévias dos temas autorais. O bundle antigo (`app.js`, `index.html`,
  `style.css`) foi removido; o build vai para `app/static`.
- Janela nativa **Tauri 2 (Rust)** em `src-tauri/`: o AppImage tem como AppRun
  o binário `vesper`, que sobe o backend local como sidecar, abre a janela
  apontando para ele (sem navegador externo) e o encerra ao fechar.
- Novo `build.sh`: `npm ci && npm run build`, backend PyInstaller como sidecar,
  `cargo build --release`, AppImage com runtime type2 + `mksquashfs` zstd e
  `dist/Vesper-<versão>-x86_64.AppImage` + `.sha256` + `.zsync` com updateinformation (`gh-releases-zsync`) embutida — os assets saem no mesmo padrão das versões anteriores, e o AppManager continua atualizando pelo zsync da release.
- Testes: `vitest` para a interface (`src/lib/format.test.ts`), smoke test do
  AppImage extrai o pacote e exercita o runtime embutido sem display; o CI
  instala Node/Rust/WebKitGTK e valida a versão em `server.py`, `package.json`,
  `src-tauri/Cargo.toml` e `src-tauri/tauri.conf.json`.
- O backend Python (`app/*.py`) permanece como sidecar nesta fase; portar as
  rotas `/api/*` para comandos Tauri em Rust é a próxima fase.

## 0.1.19

- AppImage: processos do sistema (`gnome-shell`, `gsettings`, `dconf`,
  `gresource`, `gnome-extensions`, `ffmpeg`, `pkexec`) rodam com o
  `LD_LIBRARY_PATH` original. O PyInstaller injetava a pasta `_internal` e a
  versão do Shell era lida como "GNOME 3", marcando temas compatíveis como
  incompatíveis e impedindo aplicar os temas autorais.
- Temas autorais: cartões exibem apenas a ilustração de prévia (thumbnail
  SVG gerado da paleta, `GET /api/authorial-themes/preview`), como no Sonora.
- Feed curado: removido o card Viparu-Brown (tema externo descontinuado no
  projeto); os temas Shell + GTK 4 passam a ser os autorais Vesper.
- Botão **Restaurar shell padrão** no cartão Tema do Shell
  (`POST /api/theme/reset-shell`): volta o Shell ao Adwaita mantendo tema GTK,
  ícones, cursor, esquema claro/escuro e cor de destaque.

## 0.1.18

- Temas autorais Vesper: catálogo em JSON (Nord, Catppuccin Mocha, Catppuccin
  Latte e Liquid Glass) na aba Temas, com botões para gerar e aplicar. O CSS
  do GNOME Shell é recolorido a partir do tema padrão do sistema (cobertura
  total das classes) e a camada GTK 4/libadwaita usa `@define-color` e as
  variáveis do libadwaita. Temas do usuário podem ser adicionados em
  `~/.config/vesper-studio/themes/<família>/<variante>.json`.
- Blur my Shell embutido: clone da extensão do sistema (GPL-3.0) com preset
  capturado da configuração atual, instalado em
  `~/.local/share/gnome-shell/extensions` com botão para reinstalar e ativar.
  A cópia do usuário substitui a extensão do sistema no próximo login.
- A lista de temas GTK ignora temas somente GTK 3 (legado), como Default e
  Emacs do sistema; só entram temas com camada GTK 4.

## 0.1.17

- Live Core: corrige o aborto do renderer (`gst-plugin-gtk4`/GstPlay, SIGABRT
  "Value accessed from different thread than where it was created") ao sair da
  sessão ou após retomar da suspensão. O pipeline do GStreamer é parado na
  thread principal antes do encerramento e o `gtk4paintablesink` passa a ser
  usado sem o `glsinkbin`.

## 0.1.16

- Escolha **Por intervalo** ou **Somente a cada login** separadamente para
  imagens e vídeos. O login usa a inicialização automática do GNOME, sem
  manter o Vesper aberto. Desbloquear a tela não avança a lista.
- O Live Core preserva o prazo da próxima troca após reiniciar o renderer.
  Se o prazo vencer com o vídeo pausado, a troca ocorre ao retomar.
- A rotação de imagens recupera a duração do XML, respeita transição zero
  e reaplica o slideshow quando a configuração muda no mesmo arquivo.
- GDM: seleção visual paginada, prévia da fonte escolhida, suporte a JPEG XL
  via FFmpeg e conferência do JPEG preparado antes da instalação.
- Menos verificações em ociosidade, processamento limitado de miniaturas
  e espera progressiva quando o renderer falha repetidamente.
- Abra a nova versão e faça logout/login para carregar o Live Core atualizado.
  Scripts de versões conhecidas recebem backup; alterações locais são preservadas.

## 0.1.15

- Fundo estático do GDM no GNOME OS e Bluefin: o Vesper personaliza o tema
  do serviço de login compatível sem alterar `/usr` ou o alto contraste.
- Prepare e instale a imagem novamente e reinicie o computador para aplicar.
  O carregamento dos temas claro e escuro foi testado em ambiente isolado;
  a exibição na tela de login real ainda precisa de confirmação.

## 0.1.14

- Corrige o ícone ausente no GNOME: o AppImage agora inclui os ícones em
  `usr/share/icons/hicolor` (SVG e PNGs 48–512), que o AppManager exporta
  para o tema do usuário ao instalar/atualizar. Antes só havia o ícone na
  raiz do AppDir, que não é pesquisado pelo tema de ícones.
- O instalador local grava `Icon=vesper-studio` (nome do tema, em vez de
  caminho absoluto), atualiza o cache com `gtk4-update-icon-cache` (GNOME 51)
  e o desinstalador remove também os PNGs 48–512.

## 0.1.13

- Botão "Modo economia" no papel de parede vivo: pausa o vídeo em toda
  ociosidade — na bateria, com janelas maximizadas ou em tela cheia, com
  qualquer janela em foco, na tela de bloqueio e com a tela apagada (0.1.12).
  O vídeo só é reproduzido quando alguém pode estar vendo o fundo.

## 0.1.12

- Economia de bateria: o renderer do papel de parede vivo é encerrado quando
  a tela apaga sem lock (antes o GStreamer continuava decodificando vídeo às
  cegas) e volta ao religar a tela.
- A tela de bloqueio continua respeitando "Mostrar na tela de bloqueio".
- Recomendado junto: Live Core com "Pausar com bateria" ativo e suspensão
  automática do GNOME em 10 min.

## 0.1.11

- Isola os testes do GDM dos utilitários do GNOME para permitir a compilação
  portátil no pipeline de publicação.

## 0.1.10

- Botão "Instalar no GDM (pedir senha)" solicita autorização de administrador
  pelo polkit e instala a imagem, o snippet dconf e atualiza o banco do GDM.
  Se não houver agente de autenticação, os comandos manuais continuam visíveis.

## 0.1.9

- A tela de login permite preparar uma imagem da biblioteca, o wallpaper atual
  ou um quadro estático do vídeo ativo. A imagem destinada ao GDM fica em
  `/usr/local/share/backgrounds`, legível fora da sessão do usuário.
- A instalação no GDM exige comandos explícitos com `sudo`; o Vesper não eleva
  privilégios. O snippet dconf é uma tentativa compatível com alguns sistemas,
  não uma garantia de que o tema do greeter exibirá a imagem.

## 0.1.8

- Corrige a verificação TLS nas consultas ao Debian e demais downloads do
  AppImage usando o repositório de certificados do sistema, sem desativar a
  validação de certificados.

## 0.1.7

- Nova seção "Tela de login (GDM)": explica que o GNOME não reproduz vídeo na
  tela de login (sessão separada, sem extensões) e aponta a tela de bloqueio
  como alternativa animada.
- "Gerar quadro do GDM" extrai um quadro do vídeo atual do papel de parede
  vivo (ou copia a imagem de fundo) em resolução plena e escreve o snippet
  dconf pronto para /etc/dconf/db/gdm.d, com os comandos sudo exibidos na
  interface (o Vesper não tem acesso de administrador).

## 0.1.6

- A versão nova assume automaticamente quando um servidor de versão anterior
  do Vesper ainda está ativo; antes, a abertura era bloqueada com "Outra
  versão está ativa" e o navegador não abria.
- --update agora verifica TLS com o bundle de CAs embutido (certifi), com
  fallback para os caminhos de Debian e Fedora/Bluefin.
- O cache de ícones hicolor é atualizado na instalação para o ícone aparecer
  imediatamente no menu.

## 0.1.5

- Corrige a rotação de live wallpapers para ignorar arquivos temporários
  `.tmp.*` deixados por downloads interrompidos.
- Suspende o renderer antes de `PrepareForSleep` e o recria após a retomada,
  reduzindo consumo durante suspensão e evitando relógio GStreamer inválido.
- Valida o cabeçalho, a URL e o tamanho do `.zsync` durante o build do AppImage.

## 0.1.4

- Wallpaper ao vivo recupera sozinho ao desligar/religar a tela e ao suspender
  e retomar; antes, só um novo login resolvia.
- O renderer acompanha a geometria dos monitores e reconstrói janelas que
  nasceram com tamanho zero durante a transição (vídeo tocando sem aparecer).
- A extensão assina `org.gnome.ScreenSaver.ActiveChanged` e reenquadra o
  wallpaper quando a tela acorda, além do caso de suspensão real.

## 0.1.3

- Wallpaper ao vivo volta após suspender/resumir: o reinício do renderer agora
  é adiado e os atores de fundo são reconstruídos, corrigindo a falha em que o
  wallpaper estático permanecia visível (atores com tamanho zero após a
  suspensão). Antes, só um novo login resolvia.
- `--stop` só encerra o servidor quando o PID registrado ainda corresponde ao
  dono, horário de início e comando; reinício de PID não encerra processo alheio.
- Servidor vivo sem estado válido (formato antigo ou arquivo corrompido) é
  adotado em vez de iniciar um segundo em paralelo; `--stop` também encerra
  servidores residuais verificados.
- Diretório de estado reforçado para 0700 mesmo se preexistente.
- Runtimes extraídos de versões antigas (~43 MB cada) são removidos ao iniciar
  uma nova sessão; qualquer processo executando de dentro de um runtime o
  protege, inclusive uso em primeiro plano.

## 0.1.2

- Salvar a pasta de vídeos não revalida nem sobrescreve a biblioteca de imagens.
- Padrões incluem apenas pastas existentes e específicas de wallpapers,
  sem varrer toda a biblioteca pessoal de imagens/vídeos.
- Configuração vazia ou pasta removida não volta silenciosamente à busca ampla.
- Caminhos duplicados são normalizados e eliminados da configuração.
- Corrigida a persistência da pasta escolhida quando `~/Pictures` não existe.

## 0.1.1

- Health do live wallpaper distingue relogin pendente, schema ausente e renderer
  indisponível; nenhuma tentativa de encerrar a sessão do usuário.
- Pasta vazia permitida ao salvar ajustes com rotação desligada; pasta válida
  obrigatória ao habilitar rotação.
- Falha de renderer após recuperação retorna 503, não falso sucesso.
- Log registra o motivo das respostas de erro, sem corpo da requisição/token.
- Biblioteca respeita o bloqueio de ativação antes do primeiro relogin.
- Launcher aceita porta explícita para manter a URL ao reiniciar/atualizar.
- Cache estático versionado para evitar JavaScript antigo após atualização.

## 0.1.0

- Publicação inicial como Vesper, preservando o código e o fluxo do snapshot 1.0.11.
- Identidade própria para aplicação, estado XDG, extensão, schema e renderer.
- Runtime Python/Pillow empacotado via PyInstaller em AppImage x86_64.
- Launcher com lock de instância, health check, logs, start/stop e runtime persistente.
- Modelo GitHub Actions: testes, smoke test, artefatos por commit e releases por
  tag; ativação depende de permissão `workflow` na credencial de publicação.
- Documentação de atualização manual, rollback e validação da extensão.
- Sem reivindicação de correção de bugs visuais herdados.
