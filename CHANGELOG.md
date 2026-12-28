## Changelog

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
