# Fluxo de desenvolvimento da extensão

1. Reproduzir a falha com versão, hash do componente carregado, versão do Shell,
   resolução/escala, extensões habilitadas, captura de tela e intervalo do journal.
2. Comparar imagem estática nativa, imagem no aplicativo e vídeo. Repetir em
   desktop, overview, miniaturas e troca de workspace.
3. Alterar `app/live-core/live-core@vesper-studio/` em uma branch. Nunca usar a
   extensão instalada no perfil diário como única cópia do desenvolvimento.
4. Compilar schemas com `glib-compile-schemas --strict --dry-run` na pasta da
   extensão. Manter schema, D-Bus, metadata e backend coerentes.
5. Implementar composição sem contaminar a medição dos workspaces com a dimensão
   natural do renderer; não invalidar layout recursivamente em sinais de tamanho.
   Evitar overrides globais desnecessários e restaurá-los no disable.
6. Manter decoding em processo separado. Testar ausência de plugins,
   aceleração indisponível, mute, volume, EOF, seek e fallback.
7. Testar enable/disable, troca de mídia, crash do renderer, suspensão/retomada,
   bloqueio, múltiplos monitores e escala fracionada. Comparar com/sem extensões
   visuais. Não desabilitar extensões de terceiros silenciosamente.
8. Confirmar cleanup de atores, clones, sinais, fontes GLib e processos.
9. Gerar AppImage pela CI e comprovar a versão realmente carregada no Shell.
   Extensões recém-instaladas e mudanças de módulo podem exigir relogin no
   Wayland; recarregar não é garantia de atualização do código JavaScript.
10. Publicar release somente após validação funcional/visual e teste de rollback.

O snapshot herdado ainda precisa de auditoria completa de compatibilidade.
Não se trata de uma reimplementação validada do compositor GNOME.
