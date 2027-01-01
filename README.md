# Vesper — Desktop in Motion

Estúdio local de aparência para GNOME: imagens, rotação, live wallpapers,
temas GTK/Shell, ícones, cursor e ajustes do GNOME (botões da barra de título, escala de texto e indicadores da barra superior — funções do GNOME Tweaks assumidas pelo Vesper).

**Projeto independente em fase inicial (0.1.0).** Baseado no snapshot 1.0.11
do projeto anterior; créditos e licenças em [NOTICE.md](NOTICE.md).
Não é uma correção para o Aura.

## Baixar e executar

Os [releases](https://github.com/rgnldo/vesper-studio/releases) oferecem:

- `Vesper-VERSÃO-x86_64.AppImage`
- o respectivo `.sha256`
- código-fonte correspondente à tag

```bash
sha256sum -c Vesper-0.1.0-x86_64.AppImage.sha256
chmod +x Vesper-0.1.0-x86_64.AppImage
./Vesper-0.1.0-x86_64.AppImage
```

A interface abre no navegador padrão; o servidor escuta somente em loopback
e protege alterações com validação de origem e token CSRF.

### Rotação de imagens e vídeos

Em **Papéis de parede**, configure **Trocar imagem** e **Trocar vídeo**
separadamente. Salve cada seção. Para vídeos, marque a rotação, escolha
uma pasta com pelo menos dois vídeos e ative o Live Core.

- **Por intervalo:** a duração é em minutos. O GNOME soma a transição
  à duração de cada imagem; use transição zero para um ciclo exato.
  Um vídeo pausado troca após retomar se o prazo já tiver vencido.
- **Somente a cada login:** a lista avança uma vez por nova sessão GNOME.
  Fechar o Vesper, desbloquear a tela e acordar da suspensão não avançam a lista.
  O auxiliar `~/.config/vesper-studio/login.js` é executado pelo autostart
  `vesper-studio-rotation.desktop` e termina logo após a escolha. Voltar ao
  intervalo nas duas seções remove essa entrada.

O vídeo ativo cobre o fundo estático. Desative o Live Core para ver as imagens.
Após atualizar o AppImage, abra-o e entre novamente na sessão para carregar
os scripts atualizados. Cópias anteriores ficam em
`~/.local/state/vesper-studio/backups/` por hash, nos caminhos XDG padrão.

### Tela de login (GDM)

O Vesper prepara uma imagem estática do wallpaper atual, de uma imagem da
biblioteca ou de um quadro do vídeo ativo. A tela de login não reproduz vídeo.
Escolha uma imagem que possa ser vista por qualquer pessoa antes do login.
Clique em **Preparar imagem do GDM** e depois em **Instalar no GDM (pedir senha)**.
O polkit solicita autorização. Salve o trabalho e reinicie o computador para
iniciar uma nova sessão do greeter.

No GNOME OS/Bluefin com `org.gnome.Shell@gdm.service` e `gresource`, o Vesper
instala o JPEG e o script de preparação em `/etc/vesper-gdm/`. Um drop-in
exclusivo do greeter usa [G_RESOURCE_OVERLAYS](https://docs.gtk.org/gio/struct.Resource.html)
para personalizar `#lockDialogGroup`. A cada início, o usuário do greeter
extrai o CSS claro e escuro do Shell instalado. O tema de alto contraste e
os recursos em `/usr` ficam intactos. Se o seletor estiver ausente, o tema
original é usado. Em outras configurações, o método legado via dconf depende
de suporte do tema; a instalação do snippet não confirma a exibição.

Para desativar a sobreposição, renomeie como administrador
`/etc/systemd/user/org.gnome.Shell@gdm.service.d/80-vesper.conf` para
`80-vesper.conf.disabled` e reinicie o computador. Não reinicie o GDM durante
uma sessão ativa.

```bash
./Vesper-0.1.0-x86_64.AppImage --version
./Vesper-0.1.0-x86_64.AppImage --serve   # imprime a URL sem abrir o navegador
./Vesper-0.1.0-x86_64.AppImage --status
./Vesper-0.1.0-x86_64.AppImage --stop
```

Sem FUSE, use `APPIMAGE_EXTRACT_AND_RUN=1 ./Vesper-...AppImage`.
O modo `--appimage-extract` é outra opção. Fechar a aba não encerra o servidor;
use `--stop`. O AppRun mantém uma cópia versionada do runtime no diretório de
dados para o servidor não depender da montagem temporária do AppImage.

### Temas autorais Vesper e Blur my Shell

Em **Aparência → Tema do Shell**, clique em uma miniatura e confirme em
**Aplicar alterações**. As prévias são ilustrativas. Temas externos sem
paleta no catálogo usam uma ilustração genérica. Para voltar ao Shell padrão,
selecione **Adwaita (padrão)** e aplique. **Restaurar padrão Bluefin** também
redefine o GTK, os ícones, o cursor e as cores.

Na aba **Catálogo**, a seção **Temas autorais Vesper** gera e aplica paletas
próprias (Nord, Catppuccin Mocha, Catppuccin Latte e Liquid Glass): o CSS do
GNOME Shell é recolorido a partir do tema padrão instalado (cobertura total
das classes) e a camada GTK 4/libadwaita usa `@define-color` e variáveis do
libadwaita. Os temas gerados ficam em `~/.local/share/themes/`; temas próprios
podem ser adicionados em `~/.config/vesper-studio/themes/<família>/<variante>.json`.

A seção **Blur my Shell (embutido)** instala um clone da extensão do sistema
com um preset da configuração atual (`dconf`); a cópia do usuário em
`~/.local/share/gnome-shell/extensions/` tem prioridade sobre a do sistema e é
carregada no próximo login.

## Requisitos e limites

- Linux x86_64. O pipeline preparado usa Ubuntu 22.04 (glibc 2.35 ou superior).
  A prévia 0.1.0 foi compilada localmente com glibc 2.44 e exige essa versão
  ou superior; não deve ser tratada como build portátil para distribuições antigas.
- Python e Pillow são empacotados; não é preciso instalar Python para o Vesper.
- GNOME, navegador, `gsettings`, `dconf`, `glib-compile-schemas`, `gjs`, GTK 4,
  typelibs e GStreamer/codecs são **do host**. Não empacotamos outro Shell ou
  drivers de GPU. `ffmpeg` no host habilita miniaturas de vídeo.
- A extensão declara GNOME 50/51, herdado do snapshot. Isso não equivale a uma
  matriz visual inteiramente validada. Primeira instalação pode exigir sair e
  entrar na sessão Wayland para o Shell descobrir a extensão.
- Não habilite dois motores de live wallpaper simultaneamente.
- Imagens e temas estáticos usam as preferências reais do GNOME. IDs separados
  evitam compartilhar o estado da aplicação, mas não isolam a aparência global.
- Os ajustes do GNOME (botões da barra de título, escala de texto, relógio e
  bateria na barra superior, fontes do sistema e aplicativos de inicialização)
  usam gsettings e `~/.config/autostart` diretamente; não é preciso instalar o
  GNOME Tweaks.
- O desinstalador antigo da interface atende a instalação por código-fonte;
  para AppImage, use `--stop` e remova o arquivo pelo seu gerenciador.

## Atualizações por releases

Não há atualização automática silenciosa nem updater dentro do app nesta versão.
Para atualizar, baixe o novo release e confira seu checksum. Pare a versão
anterior com `--stop`, substitua o arquivo e execute o novo AppImage. As
preferências persistem nos diretórios XDG. Para voltar, pare o servidor e abra
o AppImage anterior. Mudanças futuras de schema exigem migração compatível.

**Ativação pendente:** o token usado na publicação inicial não tem escopo
`workflow`. O workflow está em `packaging/github-actions-appimage.yml`, ainda
inativo. Copie-o para `.github/workflows/appimage.yml` pelo GitHub ou com uma
credencial autorizada para workflows, e envie o commit.

Depois dessa ativação, cada commit/PR gera um artefato de teste pelo GitHub Actions.
Uma tag `vX.Y.Z`,
igual a `VERSION` em `app/server.py`, gera um release com AppImage e checksum,
após os testes. A publicação precisa de Actions habilitado no repositório.

## Desenvolvimento

O projeto segue o fluxo do ArrumAI: interface **React 19 + TypeScript + Vite +
Tailwind 4** (`src/`), janela nativa **Tauri 2 / Rust** (`src-tauri/`) e backend
local em Python (`app/`), embutido como sidecar nesta fase. O build de produção
é `build.sh` → `dist/Vesper-<versão>-x86_64.AppImage` (+ `.sha256` e `.zsync`).

```bash
npm ci                 # dependências da interface
npm run build          # tsc --noEmit + vite build -> app/static
npx vitest run         # testes da interface
python3 -m venv .venv && . .venv/bin/activate
pip install -r packaging/requirements-build.txt
python -m unittest discover -s tests -v
python -m unittest discover -s tools -p 'test_*.py' -v
python packaging/launcher.py --serve      # dev: backend + React em /static (abra a URL)
bash build.sh          # AppImage: PyInstaller (sidecar) + cargo build + mksquashfs zstd
```

Desenvolvimento com recarga ao vivo: `npm run dev` (Vite em `http://localhost:1420`,
proxy de `/api` para `VESPER_API`, padrão `http://127.0.0.1:8765`) e, em outro
terminal, `python packaging/launcher.py --serve`; ou `cargo run --manifest-path
src-tauri/Cargo.toml` (o binário Tauri sobe o backend e abre a janela nativa).

O build exige `curl`, `sha256sum`, `desktop-file-validate`, `mksquashfs` com zstd,
Node 22+, Rust estável com `cargo`, PyInstaller/Pillow e, para o Tauri,
`libwebkit2gtk-4.1-dev`, `libgtk-3-dev` e `librsvg2-dev`. O runtime AppImage
(type2) tem checksum fixado em `build.sh`; se o upstream substituir o arquivo
`continuous`, o build falha até revisão do novo hash.

Fluxo de manutenção:

1. Criar branch e modificar código/recursos.
2. Executar testes isolados e build.
3. Validar visualmente desktop, overview, monitores, bloqueio e suspensão.
4. Atualizar versão e changelog.
5. Mesclar e criar tag: `git tag v0.1.1 && git push origin v0.1.1`.
6. Conferir Actions e testar o AppImage publicado antes de recomendar atualização.

Não declare correções visuais apenas por ausência de erros no log.
Para ativar o workflow por CLI, após autorizar a permissão no GitHub:

```bash
gh auth refresh -h github.com -s workflow
mkdir -p .github/workflows
git mv packaging/github-actions-appimage.yml .github/workflows/appimage.yml
git commit -m "ci: enable AppImage builds"
git push origin main
```

Veja [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

## Dados

`~/.config/vesper-studio`, `~/.local/state/vesper-studio`,
`~/.cache/vesper-studio` e `~/.local/share/vesper-studio/runtime`.
Respeitam as variáveis XDG. Runtimes antigos são conservados para rollback;
não apague um runtime enquanto seu servidor estiver ativo.

Extensão: `live-core@vesper-studio`.
Schema: `io.github.rgnldo.vesper.live-core`.
Renderer: `io.github.rgnldo.VesperRenderer`.

O instalador por código-fonte (`install.sh`) está preservado como alternativa
legada, não é necessário para usar o AppImage.
