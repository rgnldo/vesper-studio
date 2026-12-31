"use strict";

/* ------------------------------------------------------------------ utils */

const CSRF = document.querySelector('meta[name="csrf-token"]').content;

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

const ICONS = {
  plus: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><path d="M12 5v14M5 12h14"/></svg>',
  screen: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="13" rx="2"/><path d="M8 21h8M12 17v4"/></svg>',
  play: '<svg viewBox="0 0 24 24" width="16" height="16" fill="currentColor" aria-hidden="true"><path d="M8 5v14l11-7z"/></svg>',
  trash: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 7h16M9 7V5a1 1 0 0 1 1-1h4a1 1 0 0 1 1 1v2M6 7l1 13h10l1-13M10 11v6M14 11v6"/></svg>',
  up: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 15 6-6 6 6"/></svg>',
  down: '<svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m6 9 6 6 6-6"/></svg>',
  image: '<svg viewBox="0 0 24 24" width="20" height="20" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="8.5" cy="9.5" r="1.5"/><path d="m21 15-5-5L5 20"/></svg>',
};

const PICTURE_OPTION_LABELS = {
  zoom: "Ajustar (zoom)",
  scaled: "Escalonar",
  stretched: "Esticar",
  centered: "Centralizar",
  spanned: "Abranger telas",
  wallpapered: "Lado a lado",
};

const THEME_FIELDS = [
  "gtk_theme",
  "shell_theme",
  "icon_theme",
  "cursor_theme",
  "color_scheme",
  "accent_color",
];

let state = null;
let draftTheme = null;
let draftThemeDirty = false;
let rotationDraft = { items: [], transition: 5 };
let rotationBaseline = "";
let rotationDirty = false;
let libraryFilter = { query: "", folder: "__all__" };
let liveLibraryFilter = { query: "", folder: "__all__" };
let previewItem = null;
let deferredInstallPrompt = null;
let defaultDurationMinutes = 30;
let applyingTheme = false;
let libraryLimit = 60;
let liveLibraryLimit = 24;
let tweaksStatus = null;
let tweaksBusy = false; // false | "check" | "update" | "reinstall"
let tweaksFeedback = null; // { type: "info" | "success" | "error", text }
const LIBRARY_PAGE = 60;
const LIVE_LIBRARY_PAGE = 24;
const TWEAKS_CHECK_TTL_MS = 10 * 60 * 1000;

/* --------------------------------------------------------------------- api */

function updateConnection(online) {
  const pill = $("#conn-status");
  if (!pill) return;
  pill.classList.toggle("is-offline", !online);
  pill.innerHTML = `<span class="dot"></span> ${online ? "Local" : "Offline"}`;
}

async function api(path, options = {}) {
  const method = options.method || "GET";
  const headers = {};
  let body;
  if (method !== "GET") {
    headers["Content-Type"] = "application/json";
    headers["X-CSRF-Token"] = CSRF;
    body = JSON.stringify(options.body ?? {});
  }
  let response;
  try {
    response = await fetch(path, { method, headers, body, cache: "no-store" });
  } catch (error) {
    updateConnection(false);
    throw new Error("Não foi possível falar com o servidor local do webapp.");
  }
  updateConnection(true);
  let data = null;
  try {
    data = await response.json();
  } catch (error) {
    data = null;
  }
  if (!response.ok || (data && data.ok === false)) {
    const message = (data && data.error) || `Falha na requisição (HTTP ${response.status}).`;
    throw new Error(message);
  }
  return data;
}

/* ------------------------------------------------------------------ toasts */

function showToast(message, type = "success", duration = 4500) {
  const container = $("#toast-container");
  if (!container) return;
  while (container.children.length >= 5) {
    container.firstElementChild.remove();
  }
  const toast = document.createElement("div");
  toast.className = `toast ${type}`;
  toast.textContent = message;
  container.appendChild(toast);
  window.setTimeout(() => {
    toast.classList.add("is-leaving");
    window.setTimeout(() => toast.remove(), 240);
  }, duration);
}

function confirmDialog({ title, message, okLabel = "Confirmar", danger = true }) {
  return new Promise((resolve) => {
    const dialog = $("#confirm-dialog");
    $("#confirm-title").textContent = title;
    $("#confirm-message").textContent = message;
    const okButton = $("#confirm-ok");
    const cancelButton = $("#confirm-cancel");
    okButton.textContent = okLabel;
    okButton.className = `btn ${danger ? "danger-solid" : "primary"}`;

    let settled = false;
    const finish = (value) => {
      if (settled) return;
      settled = true;
      okButton.onclick = null;
      cancelButton.onclick = null;
      dialog.onclick = null;
      dialog.oncancel = null;
      if (dialog.open) dialog.close();
      resolve(value);
    };
    okButton.onclick = () => finish(true);
    cancelButton.onclick = () => finish(false);
    dialog.oncancel = (event) => {
      event.preventDefault();
      finish(false);
    };
    dialog.onclick = (event) => {
      if (event.target === dialog) finish(false);
    };
    if (dialog.open) dialog.close();
    dialog.showModal();
  });
}

/* ------------------------------------------------------------- formatação */

function humanDuration(totalSeconds) {
  let seconds = Math.max(0, Math.round(Number(totalSeconds) || 0));
  const days = Math.floor(seconds / 86400);
  seconds %= 86400;
  const hours = Math.floor(seconds / 3600);
  seconds %= 3600;
  const minutes = Math.floor(seconds / 60);
  seconds %= 60;
  const parts = [];
  if (days) parts.push(`${days} d`);
  if (hours) parts.push(`${hours} h`);
  if (minutes) parts.push(`${minutes} min`);
  if (!days && !hours && (seconds || parts.length === 0)) parts.push(`${seconds} s`);
  return parts.slice(0, 2).join(" ");
}

function minutesFromSeconds(seconds) {
  return String(Math.round((Number(seconds) / 60) * 100) / 100);
}

function basename(path) {
  const normalized = String(path || "").replace(/\/+$/, "");
  const index = normalized.lastIndexOf("/");
  return index >= 0 ? normalized.slice(index + 1) : normalized;
}

function dirname(path) {
  const normalized = String(path || "").replace(/\/+$/, "");
  const index = normalized.lastIndexOf("/");
  return index > 0 ? normalized.slice(0, index) : "/";
}

function abbreviateHome(path) {
  const value = String(path || "");
  const home = state && state.app && state.app.home;
  if (home && value.startsWith(home)) return `~${value.slice(home.length)}`;
  return value;
}

function normalizeText(value) {
  return String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

/* ------------------------------------------------------------------- tema */

function setDraftThemeFromState() {
  draftTheme = { ...state.theme.current };
  draftThemeDirty = false;
}

function isThemeDirty() {
  if (!state || !draftTheme) return false;
  return THEME_FIELDS.some((field) => {
    const draft = draftTheme[field] ?? "";
    const current = state.theme.current[field] ?? "";
    return draft !== current;
  });
}

function updateThemeDirtyUI() {
  draftThemeDirty = isThemeDirty();
  const apply = $("#btn-apply-theme");
  const discard = $("#btn-discard-theme");
  apply.disabled = applyingTheme || !draftThemeDirty;
  apply.textContent = applyingTheme ? "Aplicando…" : "Aplicar alterações";
  discard.disabled = applyingTheme || !draftThemeDirty;
  $("#theme-dirty-dot").hidden = !draftThemeDirty;
  $("#theme-dirty-text").textContent = applyingTheme
    ? "Aplicando tema ao sistema…"
    : draftThemeDirty
      ? "Há alterações pendentes — clique em Aplicar alterações."
      : "Tudo sincronizado com o sistema.";
}

function fillThemeSelect(select, entries, selectedValue, leadingOption = null, missingLabel = "não encontrado") {
  select.innerHTML = "";
  if (leadingOption) {
    const option = document.createElement("option");
    option.value = leadingOption.value;
    option.textContent = leadingOption.label;
    select.appendChild(option);
  }
  for (const entry of entries) {
    const option = document.createElement("option");
    option.value = entry.name;
    option.textContent = entry.name === "Adwaita" && entry.source === "Integrado" ? "Adwaita (padrão)" : entry.name;
    if (entry.source) option.title = entry.source;
    select.appendChild(option);
  }
  const values = new Set(Array.from(select.options).map((option) => option.value));
  if (selectedValue && !values.has(selectedValue)) {
    const option = document.createElement("option");
    option.value = selectedValue;
    option.textContent = `${selectedValue} (${missingLabel})`;
    select.appendChild(option);
  }
  select.value = selectedValue;
}

function renderShellCompatNote(options) {
  const note = $("#shell-compat-note");
  if (!note) return;
  if (options.user_theme_available === false) {
    note.textContent =
      "A extensão User Themes (org.gnome.shell.extensions.user-theme) não está instalada neste sistema — " +
      "isso é comum no GNOME OS. O tema do Shell fica no padrão até instalá-la pelo app Extensões " +
      "(extensions.gnome.org). As demais opções (GTK, ícones, cursor, estilo e destaque) continuam funcionando.";
    return;
  }
  const version = options.shell_version || "atual";
  const entries = options.shell || [];
  const names = [
    "Padrão (Adwaita)",
    ...entries.map((entry) =>
      entry.libadwaita_layer ? `${entry.name} (tema completo)` : entry.name,
    ),
  ];
  const hidden = options.shell_incompatible || [];
  const complete = entries.filter((entry) => entry.libadwaita_layer).map((entry) => entry.name);
  let text = `Compatíveis com GNOME Shell ${version}: ${names.join(", ")}.`;
  if (complete.length) {
    text +=
      ` O tema ${complete.join(", ")} é completo: aplica Shell, GTK 3/4 e a camada libadwaita ` +
      "dos apps modernos (Configurações, Arquivos etc.) de uma só vez.";
  }
  if (hidden.length) {
    text +=
      ` ${hidden.length} tema(s) antigo(s) foram ocultados desta lista por serem incompatíveis ` +
      `com o Shell ${version} — eles continuam disponíveis apenas para GTK 3 legado.`;
  } else {
    text += " Somente temas compatíveis são listados.";
  }
  note.textContent = text;
}

function renderThemeSummary() {
  const current = state.theme.current;
  const schemeLabel = (state.theme.options.color_schemes.find((item) => item.value === current.color_scheme) || {}).label
    || current.color_scheme;
  const accent = (state.theme.options.accent_colors.find((item) => item.value === current.accent_color) || {});
  const chips = [
    `Estilo: ${escapeHtml(schemeLabel)}`,
    `Shell: ${escapeHtml(current.shell_theme || "Padrão (Adwaita)")}`,
    `GTK: ${escapeHtml(current.gtk_theme || "—")}`,
    `Ícones: ${escapeHtml(current.icon_theme || "—")}`,
    `Destaque: ${escapeHtml(accent.label || current.accent_color || "—")}`,
  ];
  $("#theme-summary").innerHTML = chips.map((text) => `<span class="chip">${text}</span>`).join("");
}

function renderThemes() {
  if (!state || !draftTheme) return;
  renderThemeSummary();

  const options = state.theme.options;

  for (const button of $$("#color-scheme-control .seg-btn")) {
    const active = button.dataset.value === draftTheme.color_scheme;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-pressed", active ? "true" : "false");
  }

  const swatches = $("#accent-swatches");
  swatches.innerHTML = "";
  for (const accent of options.accent_colors) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "accent-swatch" + (accent.value === draftTheme.accent_color ? " is-active" : "");
    button.dataset.value = accent.value;
    button.style.background = accent.hex;
    button.title = accent.label;
    button.setAttribute("aria-label", `Cor de destaque: ${accent.label}`);
    button.setAttribute("aria-pressed", accent.value === draftTheme.accent_color ? "true" : "false");
    swatches.appendChild(button);
  }
  const currentAccent = options.accent_colors.find((item) => item.value === draftTheme.accent_color);
  $("#accent-current-label").textContent = currentAccent
    ? `Selecionada: ${currentAccent.label}`
    : `Selecionada: ${draftTheme.accent_color || "—"}`;

  const shellIncompatible = options.shell_incompatible || [];
  const shellMissingLabel = shellIncompatible.some((entry) => entry.name === draftTheme.shell_theme)
    ? "incompatível com o Shell — não aplicar"
    : "não encontrado";
  fillThemeSelect($("#shell-theme"), options.shell, draftTheme.shell_theme || "", {
    value: "",
    label: "Padrão do sistema (Adwaita)",
  }, shellMissingLabel);
  const shellSelect = $("#shell-theme");
  if (shellSelect) shellSelect.disabled = options.user_theme_available === false;
  renderShellCompatNote(options);
  fillThemeSelect($("#gtk-theme"), options.gtk, draftTheme.gtk_theme || "");
  fillThemeSelect($("#icon-theme"), options.icons, draftTheme.icon_theme || "");
  fillThemeSelect($("#cursor-theme"), options.cursors, draftTheme.cursor_theme || "");

  const syncNote = $("#gtk-sync-note");
  const usingAdw = (draftTheme.gtk_theme || "").startsWith("adw-gtk3");
  syncNote.innerHTML = usingAdw
    ? "Os temas <code>adw-gtk3</code> / <code>adw-gtk3-dark</code> são sincronizados automaticamente pelo Bluefin conforme o estilo claro/escuro. Para usar um par diferente, escolha outro tema."
    : "O <code>ublue-gtk3-theme-sync</code> do Bluefin só atua sobre <code>adw-gtk3</code> / <code>adw-gtk3-dark</code>; o tema escolhido é respeitado em apps GTK 3 legados e não altera o GNOME Shell nem apps libadwaita (que seguem Estilo e Cor de destaque).";

  const layerNote = $("#gtk-layer-note");
  if (layerNote) {
    const gtkEntry = (options.gtk || []).find((entry) => entry.name === draftTheme.gtk_theme);
    const activeLayer = options.libadwaita_layer || {};
    let layerText = "";
    if (gtkEntry && gtkEntry.libadwaita_layer) {
      layerText =
        `Tema completo: ao aplicar, o <code>install-gtk.sh</code> de ${escapeHtml(gtkEntry.name)} também é executado ` +
        "para estilizar apps libadwaita (GTK 4), como Configurações e Arquivos, além do GTK 3 legado. " +
        "Trocar para outro tema GTK ou restaurar o padrão remove essa camada automaticamente.";
    } else if (activeLayer.installed && activeLayer.theme) {
      layerText =
        `Camada libadwaita ativa: <strong>${escapeHtml(activeLayer.theme)}</strong>. ` +
        "Ela será removida ao aplicar um tema GTK diferente ou restaurar o padrão.";
    }
    layerNote.innerHTML = layerText;
    layerNote.hidden = !layerText;
  }

  updateThemeDirtyUI();
}

async function applyTheme() {
  if (!state || !draftTheme) return;
  const payload = {};
  for (const field of THEME_FIELDS) {
    const value = draftTheme[field] ?? "";
    if (value !== (state.theme.current[field] ?? "")) payload[field] = value;
  }
  if (!Object.keys(payload).length) {
    toastNothingToApply();
    return;
  }
  if (applyingTheme) return;
  applyingTheme = true;
  updateThemeDirtyUI();
  try {
    const result = await api("/api/theme", { method: "POST", body: payload });
    state = result.state;
    setDraftThemeFromState();
    if (!rotationDirty) syncRotationDraftFromState();
    renderAll();
    let message = result.message || "Tema aplicado.";
    if (payload.gtk_theme && payload.gtk_theme.startsWith("adw-gtk3")) {
      const actual = state.theme.current.gtk_theme;
      if (actual !== payload.gtk_theme) {
        message = `Tema aplicado. O Bluefin sincronizou o GTK3 para ${actual} conforme o estilo selecionado.`;
      }
    }
    showToast(message, "success", 8000);
  } catch (error) {
    showToast(error.message, "error", 7000);
  } finally {
    applyingTheme = false;
    updateThemeDirtyUI();
  }
}

function toastNothingToApply() {
  showToast("Nenhuma alteração pendente para aplicar.", "success");
}

async function resetThemeToFactory() {
  const confirmed = await confirmDialog({
    title: "Restaurar padrão Bluefin?",
    message:
      "Isto vai aplicar o padrão de fábrica do Dakota Bluefin:\n\n• Tema do Shell: padrão (Adwaita)\n• Tema GTK 3/4: Adwaita\n• Ícones: Adwaita\n• Cursor: Adwaita\n• Estilo: padrão do sistema\n• Cor de destaque: ardósia\n\nSeus temas instalados e wallpapers não serão apagados.",
    okLabel: "Restaurar padrão",
    danger: false,
  });
  if (!confirmed) return;
  if (applyingTheme) return;
  const button = $("#btn-reset-theme");
  const previousLabel = button.textContent;
  button.disabled = true;
  button.textContent = "Restaurando…";
  try {
    const result = await api("/api/theme/reset", { method: "POST", body: {} });
    state = result.state;
    setDraftThemeFromState();
    if (!rotationDirty) syncRotationDraftFromState();
    renderAll();
    showToast(result.message || "Tema padrão do Bluefin restaurado.", "success");
  } catch (error) {
    showToast(error.message, "error", 7000);
  } finally {
    button.disabled = false;
    button.textContent = previousLabel;
  }
}

/* -------------------------------------------------------------- wallpaper */

function libraryFoldersLabel() {
  const folders = state?.library_config?.static_folders || [];
  if (!folders.length) return "nenhuma pasta configurada";
  return folders.map((folder) => abbreviateHome(folder)).join(", ");
}

function liveFoldersLabel() {
  const folders = state?.library_config?.live_folders || [];
  if (!folders.length) return "nenhuma pasta configurada";
  return folders.map((folder) => abbreviateHome(folder)).join(", ");
}

function syncRotationDraftFromState() {
  const rotation = state.wallpaper.rotation;
  $("#rotation-frequency").value = rotation.login ? "login" : "interval";
  if (rotation.items?.length) {
    defaultDurationMinutes = rotation.items[0].duration / 60;
    $("#rotation-default-duration").value = String(defaultDurationMinutes);
  }
  const transition = Number.isFinite(Number(rotation.transition)) ? Number(rotation.transition) : 5;
  rotationDraft = {
    items: (state.wallpaper.library || []).map((item) => ({ file: item.path })),
    transition,
  };
  const durationMinutes = Number($("#rotation-default-duration")?.value || 30);
  rotationBaseline = JSON.stringify({
    items: (rotation.items || []).map((item) => item.file),
    login: Boolean(rotation.login),
    duration: durationMinutes,
    transition: Math.round(transition * 1000) / 1000,
  });
  rotationDirty = rotationBaseline !== rotationSnapshot();
}

function rotationSnapshot() {
  const durationMinutes = Number($("#rotation-default-duration")?.value || 30);
  return JSON.stringify({
    items: rotationDraft.items.map((item) => item.file),
    login: $("#rotation-frequency").value === "login",
    duration: durationMinutes,
    transition: Math.round(Number(rotationDraft.transition) * 1000) / 1000,
  });
}

function updateRotationDirtyUI() {
  rotationDirty = rotationBaseline !== "" && rotationSnapshot() !== rotationBaseline;
  $("#rotation-dirty").hidden = !rotationDirty;
  const saveButton = $("#btn-save-rotation");
  if (saveButton) saveButton.className = rotationDirty ? "btn primary" : "btn ghost";
}

function rotationCycleSeconds() {
  const count = rotationDraft.items.length;
  const transition = Number(rotationDraft.transition) || 0;
  const durationMinutes = Number($("#rotation-default-duration")?.value || 30);
  return count * (durationMinutes * 60) + count * transition;
}

function updateRotationCycleLabel() {
  const count = rotationDraft.items.length;
  const label = $("#rotation-cycle-label");
  const login = $("#rotation-frequency").value === "login";
  $("#rotation-transition").disabled = $("#rotation-default-duration").disabled = login;
  if (!count) {
    label.textContent = "Nenhuma imagem na pasta estática configurada";
    return;
  }
  const durationMinutes = Number($("#rotation-default-duration")?.value || 30);
  if (login) {
    label.textContent = `${count} imagem(ns) · próxima imagem ao iniciar uma nova sessão do GNOME`;
    return;
  }
  const average = durationMinutes * 60;
  label.textContent = `${count} imagem(ns) da pasta configurada · ciclo de ${humanDuration(rotationCycleSeconds())} · média ${humanDuration(average)}`;
}

function renderWallpaperHero() {
  if (!state) return;
  const wallpaper = state.wallpaper;
  const current = wallpaper.current;
  const rotation = wallpaper.rotation;

  const heroImage = $("#hero-image");
  const placeholder = $("#hero-placeholder");
  const placeholderText = $("#hero-placeholder-text");
  const badge = $("#hero-badge");

  const previewPath = current.preview_path;
  if (previewPath) {
    heroImage.hidden = false;
    placeholder.hidden = true;
    heroImage.onerror = () => {
      heroImage.hidden = true;
      placeholder.hidden = false;
      placeholderText.textContent = "Pré-visualização indisponível para este formato";
    };
    const route = /\.jxl$/i.test(previewPath) ? "thumb" : "image";
    const url = `/api/${route}?path=${encodeURIComponent(previewPath)}&v=${current.preview_version || ""}`;
    if (heroImage.getAttribute("src") !== url) heroImage.src = url;
  } else {
    heroImage.hidden = true;
    heroImage.removeAttribute("src");
    placeholder.hidden = false;
    if (current.kind === "bluefin-default") {
      placeholderText.textContent = "Papel dinâmico do Bluefin";
    } else if (current.kind === "rotation") {
      placeholderText.textContent = "Rotação sem pré-visualização disponível";
    } else {
      placeholderText.textContent = "Pré-visualização indisponível";
    }
  }

  let title = "Papel de parede personalizado";
  let subtitle = current.picture_uri || "—";
  let badgeText = "Outro";
  let badgeLive = false;

  if (current.kind === "rotation") {
    badgeText = rotation.active ? "Rotação ativa" : "XML de rotação";
    badgeLive = true;
    const activeIndex = rotation.active_index;
    const activeItem = activeIndex !== null ? rotation.items[activeIndex] : null;
    title = activeItem ? basename(activeItem.file) : "Rotação de papéis de parede";
    subtitle = activeItem
      ? `Imagem ${activeIndex + 1} de ${rotation.items.length} · ${abbreviateHome(dirname(activeItem.file))}`
      : `Arquivo: ${abbreviateHome(rotation.path)}`;
  } else if (current.kind === "bluefin-default") {
    badgeText = "Padrão Bluefin";
    badgeLive = true;
    title = "Papel dinâmico do Bluefin";
    subtitle = "Wallpaper sazonal e dinâmico do sistema (/var/lib/bluefin/backgrounds/current-bluefin.xml).";
  } else if (current.kind === "single") {
    badgeText = rotation.login ? "Troca no login" : "Imagem fixa";
    title = basename(current.path || current.preview_path || "") || "Imagem fixa";
    subtitle = current.path ? abbreviateHome(dirname(current.path)) : subtitle;
  }

  badge.textContent = badgeText;
  badge.classList.toggle("is-live", badgeLive);
  $("#hero-title").textContent = title;
  $("#hero-subtitle").textContent = subtitle;

  const chips = [];
  if (current.kind === "rotation") {
    chips.push(`<span class="chip ${rotation.active ? "good" : "warn"}">${rotation.active ? "Rotação ativa" : "Rotação inativa"}</span>`);
    chips.push(`<span class="chip">${rotation.items.length} imagem(ns)</span>`);
    chips.push(`<span class="chip">Ciclo: ${escapeHtml(humanDuration(rotation.total_seconds))}</span>`);
    if (rotation.error) chips.push(`<span class="chip warn">${escapeHtml(rotation.error)}</span>`);
  } else if (current.kind === "bluefin-default") {
    chips.push('<span class="chip good">Padrão do sistema</span>');
    chips.push('<span class="chip">Dinâmico por horário/estação</span>');
  } else if (current.kind === "single") {
    chips.push(`<span class="chip">${rotation.login ? "Troca no login" : "Imagem fixa"}</span>`);
    chips.push(`<span class="chip">Enquadramento: ${escapeHtml(PICTURE_OPTION_LABELS[current.picture_options] || current.picture_options)}</span>`);
  } else {
    chips.push('<span class="chip warn">Configuração personalizada</span>');
  }
  $("#wallpaper-chips").innerHTML = chips.join("");

  const select = $("#picture-options");
  select.innerHTML = "";
  for (const optionValue of wallpaper.options) {
    const option = document.createElement("option");
    option.value = optionValue;
    option.textContent = PICTURE_OPTION_LABELS[optionValue] || optionValue;
    select.appendChild(option);
  }
  if (!wallpaper.options.includes(current.picture_options) && current.picture_options) {
    const option = document.createElement("option");
    option.value = current.picture_options;
    option.textContent = current.picture_options;
    select.appendChild(option);
  }
  select.value = current.picture_options;
}

function renderRotation() {
  if (!state) return;
  const rotation = state.wallpaper.rotation;

  $("#rotation-path-label").textContent = abbreviateHome(state.wallpaper.storage.rotation_xml);

  const statusBadge = $("#rotation-status-badge");
  if (rotation.login) {
    statusBadge.textContent = "Troca no login";
    statusBadge.className = "pill good";
  } else if (rotation.active) {
    statusBadge.textContent = "Rotação ativa";
    statusBadge.className = "pill good";
  } else if (rotation.exists && rotation.items.length) {
    statusBadge.textContent = "Salva · inativa";
    statusBadge.className = "pill warn";
  } else if (rotationDraft.items.length) {
    statusBadge.textContent = "Não salva";
    statusBadge.className = "pill";
  } else {
    statusBadge.textContent = "Sem rotação";
    statusBadge.className = "pill subtle";
  }

  $("#rotation-transition").value = String(rotationDraft.transition ?? 5);
  updateRotationCycleLabel();
  updateRotationDirtyUI();
}

function renderLibraryControls() {
  const select = $("#library-folder");
  const folders = state.wallpaper.folders || [];
  const total = state.wallpaper.library.length;
  select.innerHTML = "";
  const allOption = document.createElement("option");
  allOption.value = "__all__";
  allOption.textContent = `Todas as pastas (${total})`;
  select.appendChild(allOption);
  for (const folder of folders) {
    const option = document.createElement("option");
    option.value = folder.path;
    option.textContent = `${abbreviateHome(`${state.app.home}/${folder.path}`)} (${folder.count})`;
    select.appendChild(option);
  }
  const validFolders = new Set(["__all__", ...folders.map((folder) => folder.path)]);
  if (!validFolders.has(libraryFilter.folder)) libraryFilter.folder = "__all__";
  select.value = libraryFilter.folder;
  $("#library-search").value = libraryFilter.query;
  $("#library-subtitle").textContent = `${total} imagens em ${libraryFoldersLabel()}`;
}

function filteredLibrary() {
  const query = normalizeText(libraryFilter.query.trim());
  return state.wallpaper.library.filter((item) => {
    if (libraryFilter.folder !== "__all__" && item.folder !== libraryFilter.folder) return false;
    if (!query) return true;
    return normalizeText(item.name).includes(query) || normalizeText(item.folder).includes(query);
  });
}

function renderLibrary() {
  if (!state) return;
  const grid = $("#library-grid");
  const filtered = filteredLibrary();
  const shown = filtered.slice(0, libraryLimit);
  const total = state.wallpaper.library.length;
  $("#library-empty").hidden = filtered.length > 0;
  $("#library-subtitle").textContent = filtered.length === total
    ? `${total} imagens em ${libraryFoldersLabel()}`
    : `${filtered.length} de ${total} imagens em ${libraryFoldersLabel()}`;

  const remaining = filtered.length - shown.length;
  const moreWrap = $("#library-more-wrap");
  const moreButton = $("#btn-library-more");
  moreWrap.hidden = remaining <= 0;
  moreButton.textContent = `Mostrar mais (${remaining} restantes)`;

  grid.innerHTML = "";
  const fragment = document.createDocumentFragment();

  for (const item of shown) {
    const card = document.createElement("article");
    card.className = "lib-card";
    card.dataset.path = item.path;

    const thumbButton = document.createElement("button");
    thumbButton.type = "button";
    thumbButton.className = "lib-thumb";
    thumbButton.dataset.action = "preview";
    thumbButton.title = `Ampliar ${item.name}`;
    thumbButton.setAttribute("aria-label", `Ampliar ${item.name}`);

    const fallback = document.createElement("span");
    fallback.className = "lib-fallback";
    fallback.hidden = true;
    fallback.textContent = basename(item.name).replace(/\.[^.]+$/, "");

    const img = document.createElement("img");
    img.loading = "lazy";
    img.alt = "";
    img.src = `/api/thumb?path=${encodeURIComponent(item.path)}&v=${item.version || item.mtime}`;
    img.onerror = () => {
      img.hidden = true;
      fallback.hidden = false;
    };
    thumbButton.append(img, fallback);

    const overlay = document.createElement("div");
    overlay.className = "lib-overlay";

    const singleButton = document.createElement("button");
    singleButton.type = "button";
    singleButton.className = "lib-action";
    singleButton.dataset.action = "single";
    singleButton.innerHTML = ICONS.screen;
    singleButton.title = "Usar como papel de parede fixo";
    singleButton.setAttribute("aria-label", `Usar ${item.name} como papel de parede fixo`);

    overlay.append(singleButton);

    const meta = document.createElement("div");
    meta.className = "lib-meta";
    const name = document.createElement("div");
    name.className = "lib-name";
    name.textContent = item.name;
    name.title = item.name;
    const folder = document.createElement("div");
    folder.className = "lib-folder";
    folder.textContent = abbreviateHome(item.path);
    folder.title = item.path;
    meta.append(name, folder);

    card.append(thumbButton, overlay, meta);
    fragment.appendChild(card);
  }
  grid.appendChild(fragment);
}

function liveVideoFolders(videos) {
  const counts = new Map();
  for (const video of videos) {
    counts.set(video.folder, (counts.get(video.folder) || 0) + 1);
  }
  return Array.from(counts, ([path, count]) => ({ path, count }))
    .sort((a, b) => a.path.localeCompare(b.path, "pt-BR"));
}

function renderLiveLibraryControls() {
  const select = $("#lw-library-folder");
  if (!select) return;
  const videos = state.live_wallpaper?.options?.videos || [];
  const folders = liveVideoFolders(videos);
  select.innerHTML = "";
  const allOption = document.createElement("option");
  allOption.value = "__all__";
  allOption.textContent = `Todas as pastas (${videos.length})`;
  select.appendChild(allOption);
  for (const folder of folders) {
    const option = document.createElement("option");
    option.value = folder.path;
    option.textContent = `${abbreviateHome(`${state.app.home}/${folder.path}`)} (${folder.count})`;
    select.appendChild(option);
  }
  const validFolders = new Set(["__all__", ...folders.map((folder) => folder.path)]);
  if (!validFolders.has(liveLibraryFilter.folder)) liveLibraryFilter.folder = "__all__";
  select.value = liveLibraryFilter.folder;
  const search = $("#lw-library-search");
  if (search) search.value = liveLibraryFilter.query;
}

function filteredLiveLibrary() {
  const videos = state.live_wallpaper?.options?.videos || [];
  const query = normalizeText(liveLibraryFilter.query.trim());
  return videos.filter((video) => {
    if (liveLibraryFilter.folder !== "__all__" && video.folder !== liveLibraryFilter.folder) return false;
    if (!query) return true;
    return normalizeText(video.name).includes(query) || normalizeText(video.folder).includes(query);
  });
}

function renderLiveLibrary() {
  if (!state) return;
  renderLiveLibraryControls();
  const grid = $("#lw-library-grid");
  if (!grid) return;
  const allVideos = state.live_wallpaper?.options?.videos || [];
  const filtered = filteredLiveLibrary();
  const shown = filtered.slice(0, liveLibraryLimit);
  const activePath = state.live_wallpaper?.active ? (state.live_wallpaper?.current?.video_path || "") : "";
  $("#lw-library-empty").hidden = filtered.length > 0;
  $("#lw-library-subtitle").textContent = filtered.length === allVideos.length
    ? `${allVideos.length} vídeos em ${liveFoldersLabel()}`
    : `${filtered.length} de ${allVideos.length} vídeos em ${liveFoldersLabel()}`;
  const remaining = filtered.length - shown.length;
  $("#lw-library-more-wrap").hidden = remaining <= 0;
  $("#btn-lw-library-more").textContent = `Mostrar mais (${remaining} restantes)`;
  grid.innerHTML = "";
  const fragment = document.createDocumentFragment();
  for (const item of shown) {
    const isActive = item.path === activePath;
    const card = document.createElement("article");
    card.className = `lib-card video-card${isActive ? " is-active" : ""}`;
    card.dataset.path = item.path;

    const thumbButton = document.createElement("button");
    thumbButton.type = "button";
    thumbButton.className = "lib-thumb";
    thumbButton.dataset.action = "use";
    thumbButton.title = `Usar ${item.name} como papel de parede vivo`;
    thumbButton.setAttribute("aria-label", thumbButton.title);

    const fallback = document.createElement("span");
    fallback.className = "lib-fallback";
    fallback.hidden = true;
    fallback.textContent = basename(item.name).replace(/\.[^.]+$/, "");

    const img = document.createElement("img");
    img.loading = "lazy";
    img.alt = "";
    img.src = `/api/video-thumb?path=${encodeURIComponent(item.path)}&v=${item.mtime}`;
    img.onerror = () => {
      img.hidden = true;
      fallback.hidden = false;
    };
    thumbButton.append(img, fallback);

    const overlay = document.createElement("div");
    overlay.className = "lib-overlay";
    const useButton = document.createElement("button");
    useButton.type = "button";
    useButton.className = `lib-action${isActive ? " is-added" : ""}`;
    useButton.dataset.action = "use";
    useButton.innerHTML = ICONS.play;
    useButton.title = isActive ? "Papel de parede vivo ativo" : "Usar como papel de parede vivo";
    useButton.setAttribute("aria-label", useButton.title);
    overlay.append(useButton);

    const meta = document.createElement("div");
    meta.className = "lib-meta";
    const nameRow = document.createElement("div");
    nameRow.className = "lib-name-row";
    const name = document.createElement("div");
    name.className = "lib-name";
    name.textContent = item.name;
    name.title = item.name;
    nameRow.append(name);
    if (isActive) {
      const badge = document.createElement("span");
      badge.className = "lib-active-badge";
      badge.textContent = "Ativo";
      nameRow.append(badge);
    }
    const folder = document.createElement("div");
    folder.className = "lib-folder";
    folder.textContent = abbreviateHome(item.path);
    folder.title = item.path;
    meta.append(nameRow, folder);

    card.append(thumbButton, overlay, meta);
    fragment.appendChild(card);
  }
  grid.appendChild(fragment);
}

async function activateLiveVideo(item) {
  if (!item || !state) return;
  const lw = state.live_wallpaper || {};
  if (lw.active && lw.current?.video_path === item.path) {
    if (lw.paused) {
      liveWallpaperAction({ action: "resume" });
    } else {
      showToast(`"${item.name}" já é o papel de parede vivo ativo.`, "success", 4000);
    }
    return;
  }
  liveWallpaperAction({ action: "apply", video_path: item.path });
}

async function saveRotation() {
  if (!rotationDraft.items.length) {
    showToast("Nenhuma imagem encontrada. Configure a pasta estática na Biblioteca abaixo.", "error", 7000);
    return;
  }
  const button = $("#btn-save-rotation");
  const previousLabel = button.textContent;
  button.disabled = true;
  button.textContent = "Salvando…";
  try {
    const result = await api("/api/wallpaper/rotation", {
      method: "POST",
      body: {
        items: rotationDraft.items.map((item) => ({ file: item.file })),
        login: $("#rotation-frequency").value === "login",
        duration: Math.round(Number($("#rotation-default-duration").value || 30) * 60),
        transition: Number(rotationDraft.transition),
        options: $("#picture-options").value || "zoom",
      },
    });
    state = result.state;
    if (!draftThemeDirty) setDraftThemeFromState();
    syncRotationDraftFromState();
    renderAll();
    showToast(result.message || "Rotação salva e ativada.", "success", 5000);
  } catch (error) {
    showToast(error.message, "error", 8000);
  } finally {
    button.disabled = false;
    button.textContent = previousLabel;
  }
}

async function applySingleWallpaper(item) {
  const path = typeof item === "string" ? item : item.path;
  if (!path) return;
  try {
    const result = await api("/api/wallpaper/single", {
      method: "POST",
      body: { path, options: $("#picture-options").value || "zoom" },
    });
    state = result.state;
    if (!draftThemeDirty) setDraftThemeFromState();
    if (!rotationDirty) syncRotationDraftFromState();
    renderAll();
    showToast(result.message || "Papel de parede fixo aplicado.", "success");
    return true;
  } catch (error) {
    showToast(error.message, "error", 7000);
    return false;
  }
}

async function restoreBluefinWallpaper() {
  const confirmed = await confirmDialog({
    title: "Restaurar papel padrão do Bluefin?",
    message:
      "O papel de parede atual será trocado pelo papel dinâmico sazonal do Bluefin (padrão do sistema).\n\nA sua rotação salva em wallpaper-rotation.xml não será apagada — você poderá reativá-la quando quiser pelo botão “Salvar”.",
    okLabel: "Restaurar padrão",
    danger: false,
  });
  if (!confirmed) return;
  try {
    const result = await api("/api/wallpaper/bluefin-default", {
      method: "POST",
      body: { options: $("#picture-options").value || "zoom" },
    });
    state = result.state;
    if (!draftThemeDirty) setDraftThemeFromState();
    if (!rotationDirty) syncRotationDraftFromState();
    renderAll();
    showToast(result.message || "Papel de parede padrão do Bluefin restaurado.", "success");
  } catch (error) {
    showToast(error.message, "error", 7000);
  }
}

async function changePictureOptions() {
  const select = $("#picture-options");
  try {
    const result = await api("/api/wallpaper/options", {
      method: "POST",
      body: { options: select.value },
    });
    state = result.state;
    if (!draftThemeDirty) setDraftThemeFromState();
    if (!rotationDirty) syncRotationDraftFromState();
    renderAll();
    showToast(result.message || "Enquadramento atualizado.", "success", 3000);
  } catch (error) {
    showToast(error.message, "error", 6000);
    renderAll();
  }
}

/* --------------------------------------------------------------- preview */

function openPreview(item) {
  previewItem = item;
  const dialog = $("#preview-dialog");
  const img = $("#preview-image");
  const fallback = $("#preview-fallback");
  $("#preview-title").textContent = item.name;
  $("#preview-path").textContent = item.path;
  fallback.hidden = true;
  img.hidden = false;
  img.onerror = () => {
    img.hidden = true;
    fallback.hidden = false;
  };
  img.onload = () => {
    fallback.hidden = true;
    img.hidden = false;
  };
  img.src = `/api/image?path=${encodeURIComponent(item.path)}&v=${item.mtime || Date.now()}`;
  if (!dialog.open) dialog.showModal();
}

function closePreview() {
  const dialog = $("#preview-dialog");
  if (dialog.open) dialog.close();
}

/* ------------------------------------------------------------ aplicativos */

function formatTweaksDate(iso) {
  if (!iso) return "ainda não verificada";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return date.toLocaleString("pt-BR", { dateStyle: "short", timeStyle: "short" });
}

function renderTweaks() {
  const pill = $("#tweaks-status-pill");
  const badge = $("#tweaks-installed-badge");
  const summary = $("#apps-summary");
  const info = $("#tweaks-info");
  const checkBtn = $("#btn-tweaks-check");
  const updateBtn = $("#btn-tweaks-update");
  const reinstallBtn = $("#btn-tweaks-reinstall");
  const feedback = $("#tweaks-feedback");
  if (!pill || !summary || !info || !checkBtn || !updateBtn || !reinstallBtn || !feedback) return;

  const ts = tweaksStatus;
  const busy = tweaksBusy;
  const installed = Boolean(ts && ts.installed);
  const hasLatest = Boolean(ts && ts.latest_version);
  const updateAvailable = Boolean(ts && ts.update_available);
  const hasError = Boolean(ts && ts.error);

  summary.innerHTML = "";
  const addChip = (html, className = "") => {
    const chip = document.createElement("span");
    chip.className = `chip ${className}`.trim();
    chip.innerHTML = html;
    summary.appendChild(chip);
  };

  if (!ts) {
    pill.textContent = busy === "check" ? "Verificando…" : "Carregando…";
    pill.className = "pill subtle";
    badge.textContent = "—";
    info.innerHTML = "";
    for (const [term, value] of [
      ["Versão do app", "—"],
      ["Pacote instalado", "—"],
      ["Última no Debian", "—"],
      ["Última verificação", "—"],
      ["AppManager", "—"],
      ["Caminho", "—"],
    ]) {
      const row = document.createElement("div");
      const dt = document.createElement("dt");
      dt.textContent = term;
      const dd = document.createElement("dd");
      dd.textContent = value;
      row.append(dt, dd);
      info.appendChild(row);
    }
    addChip("<strong>GNOME Tweaks</strong> consultando…", "accent");
  } else {
    let pillText = "Instalado";
    let pillClass = "good";
    if (busy === "check") {
      pillText = "Verificando…";
      pillClass = "info";
    } else if (busy === "update" || busy === "reinstall") {
      pillText = busy === "update" ? "Atualizando…" : "Reinstalando…";
      pillClass = "info";
    } else if (!installed) {
      pillText = "Não instalado";
      pillClass = "warn";
    } else if (updateAvailable) {
      pillText = "Atualização disponível";
      pillClass = "warn";
    } else if (hasError && !hasLatest) {
      pillText = "Sem verificação";
      pillClass = "subtle";
    } else if (hasLatest) {
      pillText = "Atualizado";
      pillClass = "good";
    }
    pill.textContent = pillText;
    pill.className = `pill ${pillClass}`;
    badge.textContent = installed ? `v${ts.shown_version || ts.installed_version || "?"}` : "ausente";

    if (installed) addChip(`<strong>v${escapeHtml(ts.shown_version || ts.installed_version)}</strong> instalado`, "good");
    else addChip("<strong>GNOME Tweaks</strong> não instalado", "warn");
    if (updateAvailable && hasLatest) addChip(`Debian: <strong>${escapeHtml(ts.latest_version)}</strong>`, "warn");
    else if (hasLatest) addChip(`Debian: <strong>${escapeHtml(ts.latest_version)}</strong>`, "good");
    else addChip("Debian: <strong>não verificado</strong>", hasError ? "warn" : "");

    const rows = [
      ["Versão do app", installed ? (ts.shown_version || ts.installed_version || "—") : "Não instalado"],
      [
        "Pacote instalado",
        installed
          ? ts.installed_version && ts.installed_version.includes("-")
            ? ts.installed_version
            : `${ts.installed_version || "—"} (registro do AppManager)`
          : "—",
      ],
      ["Última no Debian", hasLatest ? ts.latest_version : hasError ? "falha ao consultar" : "ainda não verificada"],
      ["Última verificação", formatTweaksDate(ts.last_checked)],
      [
        "AppManager",
        ts.registered
          ? `Registrado${ts.registered_version ? ` (${ts.registered_version})` : ""}${ts.appmanager_running ? " · em execução" : ""}`
          : "Não registrado",
      ],
      ["Caminho", abbreviateHome(ts.installed_path || "~/Applications/GnomeTweaks")],
    ];
    info.innerHTML = "";
    for (const [term, value] of rows) {
      const row = document.createElement("div");
      const dt = document.createElement("dt");
      dt.textContent = term;
      const dd = document.createElement("dd");
      dd.textContent = value;
      row.append(dt, dd);
      info.appendChild(row);
    }
  }

  const isBusy = Boolean(busy);
  checkBtn.disabled = isBusy || !ts;
  checkBtn.classList.toggle("is-busy", busy === "check");
  checkBtn.textContent = busy === "check" ? "Verificando…" : "Verificar atualização";

  let updateLabel = "Atualizar";
  let updateDisabled = isBusy;
  if (ts) {
    if (!installed) {
      updateLabel = "Instalar";
      updateDisabled = isBusy;
    } else if (updateAvailable && hasLatest) {
      updateLabel = `Atualizar para ${ts.latest_shown_version || ts.latest_version}`;
      updateDisabled = isBusy;
    } else if (!hasLatest) {
      updateLabel = "Verificar e atualizar";
      updateDisabled = isBusy;
    } else {
      updateLabel = "Já atualizado";
      updateDisabled = true;
    }
  }
  if (busy === "update") updateLabel = "Atualizando…";
  updateBtn.textContent = updateLabel;
  updateBtn.disabled = updateDisabled;
  updateBtn.classList.toggle("is-busy", busy === "update");

  reinstallBtn.disabled = isBusy || !installed;
  reinstallBtn.classList.toggle("is-busy", busy === "reinstall");
  reinstallBtn.textContent = busy === "reinstall" ? "Reinstalando…" : "Reinstalar";

  let shownFeedback = tweaksFeedback;
  if (!shownFeedback && hasError) shownFeedback = { type: "error", text: ts.error };
  if (shownFeedback) {
    feedback.hidden = false;
    feedback.className = `tweaks-feedback is-${shownFeedback.type || "info"}`;
    feedback.textContent = shownFeedback.text;
  } else {
    feedback.hidden = true;
    feedback.textContent = "";
    feedback.className = "tweaks-feedback";
  }
}

async function loadTweaksStatus(refresh = false, { silent = false } = {}) {
  if (tweaksBusy === "update" || tweaksBusy === "reinstall") return;
  if (refresh && tweaksBusy === "check") return;
  if (refresh) {
    tweaksBusy = "check";
    tweaksFeedback = null;
    renderTweaks();
  }
  try {
    const result = await api(`/api/tweaks/status${refresh ? "?refresh=1" : ""}`);
    tweaksStatus = result;
    if (result.error) {
      tweaksFeedback = { type: "error", text: result.error };
    } else if (refresh) {
      tweaksFeedback = null;
    }
  } catch (error) {
    if (!silent) {
      tweaksFeedback = { type: "error", text: `Não foi possível carregar o estado do GNOME Tweaks: ${error.message}` };
    }
  } finally {
    if (refresh) tweaksBusy = false;
    renderTweaks();
  }
}

async function checkTweaksUpdates() {
  if (tweaksBusy) return;
  await loadTweaksStatus(true);
  if (!tweaksStatus || tweaksStatus.error) return;
  if (!tweaksStatus.installed) {
    tweaksFeedback = {
      type: "info",
      text: `GNOME Tweaks não está instalado. Última versão no Debian: ${tweaksStatus.latest_version}. Use Instalar para montar o AppImage.`,
    };
  } else if (tweaksStatus.update_available) {
    tweaksFeedback = {
      type: "info",
      text: `Nova versão disponível: ${tweaksStatus.latest_version} (instalada: ${tweaksStatus.installed_version}). Use Atualizar para ${tweaksStatus.latest_shown_version || tweaksStatus.latest_version}.`,
    };
  } else {
    tweaksFeedback = {
      type: "success",
      text: `GNOME Tweaks já está atualizado (${tweaksStatus.installed_version || tweaksStatus.latest_version}).`,
    };
  }
  renderTweaks();
}

async function runTweaksUpdate(force = false) {
  if (tweaksBusy) return;
  const ts = tweaksStatus;
  const installed = Boolean(ts && ts.installed);
  const installing = !installed;
  const target = ts && ts.latest_version ? ts.latest_version : "mais recente";
  const title = force ? "Reinstalar o GNOME Tweaks?" : installing ? "Instalar o GNOME Tweaks?" : "Atualizar o GNOME Tweaks?";
  const message = force
    ? "O Bluefin Studio vai baixar o pacote oficial do Debian, remontar o AppImage, testá-lo e reinstalá-lo. A versão atual só é substituída depois que o teste passa; a anterior fica guardada para rollback.\n\nO processo pode levar até um minuto e precisa de internet. Deseja continuar?"
    : `${installing ? "O Bluefin Studio vai instalar o GNOME Tweaks" : `O Bluefin Studio vai atualizar o GNOME Tweaks para ${target}`} a partir do pacote oficial do Debian, remontando o AppImage e testando-o antes de instalar. A versão anterior fica guardada para rollback.\n\nO processo pode levar até um minuto e precisa de internet. Deseja continuar?`;
  const confirmed = await confirmDialog({
    title,
    message,
    okLabel: force ? "Reinstalar" : installing ? "Instalar" : "Atualizar",
    danger: false,
  });
  if (!confirmed) return;

  tweaksBusy = force ? "reinstall" : "update";
  tweaksFeedback = {
    type: "info",
    text: force
      ? "Reconstruindo o AppImage do GNOME Tweaks… isso pode levar até um minuto."
      : "Baixando, reconstruindo e testando o GNOME Tweaks… isso pode levar até um minuto.",
  };
  renderTweaks();
  try {
    const result = await api("/api/tweaks/update", {
      method: "POST",
      body: force ? { force: true } : {},
    });
    if (result.status) tweaksStatus = result.status;
    tweaksFeedback = { type: "success", text: result.message || "Operação concluída." };
    showToast(result.message || "GNOME Tweaks atualizado.", "success", 8000);
  } catch (error) {
    tweaksFeedback = { type: "error", text: error.message };
    showToast(error.message, "error", 9000);
  } finally {
    tweaksBusy = false;
    renderTweaks();
  }
}

/* ------------------------------------------------------------------ sobre */

function renderAbout() {
  if (!state) return;
  const app = state.app;
  $("#about-version").textContent = `v${app.version}`;
  $("#footer-version").textContent = `v${app.version}`;
  $("#about-version").textContent = `v${app.version}`;

  const installPill = $("#install-status");
  installPill.textContent = app.installed ? "Instalado" : "Código-fonte";
  installPill.className = `pill ${app.installed ? "good" : "subtle"}`;

  const paths = $("#about-paths");
  paths.innerHTML = "";
  const rows = [
    ["Aplicativo", app.installed ? "Instalado em ~/.local/share/vesper-studio" : "Executando a partir do código-fonte"],
    ["XML de rotação", abbreviateHome(app.rotation_xml || "")],
    ["Biblioteca de imagens", `${state.wallpaper.library.length} imagens em ${libraryFoldersLabel()}`],
    ["Biblioteca de live wallpapers", `${(state.live_wallpaper?.options?.videos || []).length} vídeos em ${liveFoldersLabel()}`],
    ["Servidor local", `${window.location.origin} (vinculado a 127.0.0.1)`],
  ];
  for (const [term, description] of rows) {
    const wrapper = document.createElement("div");
    const dt = document.createElement("dt");
    dt.textContent = term;
    const dd = document.createElement("dd");
    dd.textContent = description;
    wrapper.append(dt, dd);
    paths.appendChild(wrapper);
  }

  const uninstallButton = $("#btn-uninstall");
  const uninstallHint = $("#uninstall-hint");
  uninstallButton.disabled = !app.installed;
  if (app.installed) {
    uninstallButton.textContent = "Desinstalar webapp";
    uninstallHint.textContent = `Remove os arquivos instalados, atalhos, ícone e cache. Seu XML de rotação (${abbreviateHome(state.wallpaper.storage.rotation_xml)}) e seus temas continuam intactos.`;
  } else {
    uninstallHint.textContent = "Este botão fica disponível quando o webapp é executado a partir da instalação (install.sh).";
  }
  $("#btn-install-pwa").hidden = !deferredInstallPrompt;
}

async function uninstallWebapp() {
  const confirmed = await confirmDialog({
    title: "Desinstalar o Vesper?",
    message:
      "O webapp instalado será removido, incluindo o atalho no menu, o ícone, o servidor local e o cache de miniaturas.\n\nSeus temas, seus wallpapers e o arquivo wallpaper-rotation.xml são preservados. O código-fonte em ~/Projetos/vesper-studio também permanece.\n\nDeseja continuar?",
    okLabel: "Desinstalar",
    danger: true,
  });
  if (!confirmed) return;
  try {
    const result = await api("/api/app/uninstall", { method: "POST", body: {} });
    showToast(result.message || "Desinstalação iniciada.", "success", 8000);
    window.setTimeout(showFarewell, 1400);
    window.setTimeout(() => {
      try {
        window.close();
      } catch (error) {
        /* A maioria dos navegadores só permite fechar abas abertas por script; ignorar. */
      }
    }, 2600);
  } catch (error) {
    showToast(error.message, "error", 8000);
  }
}

function showFarewell() {
  updateConnection(false);
  const content = document.querySelector(".content");
  if (!content) return;
  content.innerHTML = `
    <div class="card farewell-card" style="max-width:640px;margin:48px auto;text-align:center;padding:40px 28px;">
      <img src="/static/icon.svg" alt="" width="72" height="72" style="border-radius:18px;margin-bottom:18px;">
      <h2 style="margin:0 0 10px;font-size:26px;">Webapp desinstalado</h2>
      <p style="margin:0 auto 16px;max-width:460px;color:var(--muted);">Os arquivos do aplicativo foram removidos. Seus temas, wallpapers e o XML de rotação continuam salvos no sistema.</p>
      <p style="margin:0;color:var(--muted-2);font-size:12.5px;">Você já pode fechar esta janela.</p>
    </div>`;
}

/* -------------------------------------------------------------- navegação */

let rotationRefreshTimer;
function scheduleRotationRefresh(immediate = false) {
  clearTimeout(rotationRefreshTimer);
  if (!state || document.hidden || !$("#tab-wallpapers").classList.contains("is-active")) return;
  const rotation = state.wallpaper.rotation;
  const live = state.live_wallpaper;
  const timedVideo = live.active && live.current.change_wallpaper && !live.current.change_wallpaper_login;
  const timedImage = rotation.active && rotation.items.length > 1;
  if (!timedImage && !timedVideo) return;
  const seconds = Math.min(timedImage ? rotation.next_seconds || 60 : Infinity, timedVideo ? 60 : Infinity);
  rotationRefreshTimer = setTimeout(async () => {
    const previous = state;
    try {
      const status = await api("/api/rotation-status");
      if (state !== previous) return;
      if (timedImage && status.image && rotation.items[status.index]?.file === status.image) {
        rotation.active_index = status.index;
        rotation.next_seconds = status.next;
        state.wallpaper.current.preview_path = status.image;
        state.wallpaper.current.preview_version = status.image_version;
        renderWallpaperHero();
      }
      if (timedVideo && status.video && status.video !== live.current.video_path) {
        live.current.video_path = status.video;
        live.current.video_name = basename(status.video);
        live.current.video_version = status.video_version;
        $("#lw-current-video").textContent = `Vídeo atual: ${live.current.video_name}`;
        renderLiveLibrary();
      }
      if (!gdmBusy && ["auto", "video", "wallpaper"].includes($("#gdm-source").value)) updateGdmPreview();
    } catch {
      rotation.next_seconds = 60;
    } finally {
      scheduleRotationRefresh();
    }
  }, immediate ? 0 : Math.ceil(seconds * 1000) + 250);
}

function switchTab(name) {
  const valid = ["themes", "wallpapers", "apps", "about"];
  const target = valid.includes(name) ? name : "themes";
  for (const button of $$(".tab")) {
    const active = button.dataset.tab === target;
    button.classList.toggle("is-active", active);
    button.setAttribute("aria-selected", active ? "true" : "false");
  }
  for (const panel of $$(".tab-panel")) {
    const active = panel.id === `tab-${target}`;
    panel.classList.toggle("is-active", active);
  }
  if (location.hash !== `#${target}`) {
    history.replaceState(null, "", `#${target}`);
  }
  scheduleRotationRefresh(true);
}

/* -------------------------------------------------------------- render all */

function renderLiveWallpaper() {
  const lw = state.live_wallpaper || {};
  const ext = lw.extension || {};
  const current = lw.current || {};
  const options = lw.options || {};
  const videos = options.videos || [];
  const status = $("#lw-status");
  const note = $("#lw-note");
  const currentVideoLabel = $("#lw-current-video");
  const toggleBtn = $("#btn-lw-toggle");
  const pauseBtn = $("#btn-lw-pause");
  const saveBtn = $("#btn-lw-save");
  const restoreBtn = $("#btn-lw-restore");

  status.textContent = !ext.installed
    ? "Live Core ausente"
    : ext.needs_relogin
      ? "Relogin necessário"
      : lw.active
        ? (lw.paused ? "Vídeo pausado" : "Vídeo ativo")
        : ext.enabled
          ? "Live Core ativa"
          : "Live Core instalada";

  const currentVideoPath = current.video_path || "";
  currentVideoLabel.textContent = currentVideoPath
    ? `Vídeo atual: ${current.video_name || basename(currentVideoPath)}`
    : "Nenhum vídeo selecionado. Escolha um na Biblioteca de live wallpapers abaixo.";

  const canEdit = Boolean(ext.installed && ext.schema_available);
  toggleBtn.textContent = lw.active ? "Desativar" : "Ativar";
  toggleBtn.className = lw.active ? "btn ghost" : "btn primary";
  toggleBtn.disabled = !ext.installed || ext.needs_relogin || (!lw.active && !currentVideoPath && !videos.length);
  pauseBtn.textContent = lw.paused ? "Retomar" : "Pausar";
  pauseBtn.className = "btn ghost";
  pauseBtn.disabled = !lw.active;
  saveBtn.disabled = !canEdit;
  restoreBtn.disabled = !canEdit;

  if (!ext.installed) {
    note.textContent =
      "A extensão Live Core não está instalada — ela acompanha o próprio webapp; reinstale o webapp para restaurá-la.";
  } else if (ext.needs_relogin) {
    note.textContent =
      "Live Core instalada! O GNOME Shell (Wayland) só carrega extensões novas após sair da sessão e entrar de novo. Depois do relogin, volte aqui e clique em Ativar.";
  } else if (lw.active) {
    note.textContent =
      lw.paused
        ? "O vídeo está pausado. Clique em Retomar para continuar ou Desativar para voltar ao papel de parede comum."
        : "O vídeo está cobrindo o papel de parede comum. Use Pausar para congelar ou Desativar para voltar ao papel de parede comum; sua rotação continua salva.";
  } else {
    note.textContent =
      "Escolha um vídeo na Biblioteca de live wallpapers logo abaixo ou clique em Ativar. O vídeo cobre o workspace/desktop e a área do Overview/atividades. Vídeos consomem mais bateria/GPU que imagens.";
  }

  $("#lw-volume").value = String(current.volume ?? 50);
  $("#lw-mute").checked = Boolean(current.mute);
  const fitSelect = $("#lw-fit");
  fitSelect.innerHTML = "";
  for (const fit of options.content_fits || []) {
    const option = document.createElement("option");
    option.value = String(fit.value);
    option.textContent = fit.label;
    fitSelect.append(option);
  }
  fitSelect.value = String(current.content_fit ?? 1);
  const pauseSelect = $("#lw-pause");
  pauseSelect.innerHTML = "";
  for (const mode of options.pause_modes || []) {
    const option = document.createElement("option");
    option.value = String(mode.value);
    option.textContent = mode.label;
    pauseSelect.append(option);
  }
  pauseSelect.value = String(current.pause_on_fullscreen ?? 0);
  $("#lw-lock-screen").checked = current.show_on_lock_screen !== false;
  $("#lw-change-wallpaper").checked = Boolean(current.change_wallpaper);
  $("#lw-frequency").value = current.change_wallpaper_login ? "login" : "interval";
  updateLiveFrequency();
  $("#lw-change-wallpaper-interval").value = String(current.change_wallpaper_interval ?? 15);
  $("#lw-change-wallpaper-mode").value = String(current.change_wallpaper_mode ?? 1);
  $("#lw-change-wallpaper-directory").value = abbreviateHome(current.change_wallpaper_directory || "");
  $("#lw-corner-radius").value = String(current.corner_radius ?? 30);
}

const FOLDER_PICKER_TARGETS = {
  static: "#static-library-folder",
  live: "#live-library-folder-config",
  "hanabi-static": "#lw-change-wallpaper-directory",
};

async function saveLibraryFolders(changedKind) {
  const staticValue = $("#static-library-folder")?.value.trim() || "";
  const liveValue = $("#live-library-folder-config")?.value.trim() || "";
  const body = changedKind === "live"
    ? { live_folders: liveValue ? [liveValue] : [] }
    : { static_folders: staticValue ? [staticValue] : [] };
  try {
    const result = await api("/api/wallpaper/library-config", {
      method: "POST",
      body,
    });
    state = result.state;
    libraryFilter.folder = "__all__";
    libraryLimit = LIBRARY_PAGE;
    liveLibraryFilter.folder = "__all__";
    liveLibraryLimit = LIVE_LIBRARY_PAGE;
    syncRotationDraftFromState();
    renderAll();
    showToast(result.message || "Pastas de pesquisa atualizadas.", "success", 5000);
  } catch (error) {
    showToast(error.message, "error", 7000);
    renderAll();
  }
}

async function openFolderPicker(kind) {
  const dialog = $("#folder-picker-dialog");
  const list = $("#folder-picker-list");
  const pathLabel = $("#folder-picker-path");
  const selectedKind = kind;
  const targetSelector = FOLDER_PICKER_TARGETS[selectedKind] || FOLDER_PICKER_TARGETS.static;
  const targetInput = $(targetSelector);
  if (!state) {
    try {
      const result = await api("/api/state");
      state = result.state;
      renderAll();
    } catch (error) {
      showToast("O app ainda está carregando; tente novamente em instantes.", "error", 6000);
      return;
    }
  }
  const home = state.app.home;
  let current = home;
  if (targetInput && targetInput.value.trim()) {
    const raw = targetInput.value.trim();
    current = raw.startsWith("~") ? `${home}${raw.slice(1)}` : raw;
  }

  const load = async (path) => {
    try {
      const result = await api("/api/wallpaper/browse-folders", {
        method: "POST",
        body: { path },
      });
      current = result.path;
      pathLabel.textContent = abbreviateHome(current);
      list.innerHTML = "";
      if (!result.dirs.length) {
        const empty = document.createElement("p");
        empty.className = "folder-picker-empty";
        empty.textContent = "Esta pasta não tem subpastas. Se for a que você quer, toque em “Usar esta pasta”.";
        list.append(empty);
      }
      for (const dir of result.dirs) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "folder-picker-item";
        button.textContent = dir.name;
        button.dataset.path = dir.path;
        list.append(button);
      }
      $("#folder-picker-up").disabled = !result.parent;
      $("#folder-picker-up").dataset.path = result.parent || "";
    } catch (error) {
      if (path !== home) {
        await load(home);
        return;
      }
      showToast(error.message, "error", 7000);
    }
  };

  $("#folder-picker-up").onclick = () => {
    const parent = $("#folder-picker-up").dataset.path;
    if (parent) load(parent);
  };
  $("#folder-picker-home").onclick = () => load(home);
  list.onclick = (event) => {
    const button = event.target.closest(".folder-picker-item");
    if (button) load(button.dataset.path);
  };
  $("#folder-picker-cancel").onclick = () => dialog.close();
  $("#folder-picker-ok").onclick = async () => {
    if (targetInput) targetInput.value = abbreviateHome(current);
    dialog.close();
    if (selectedKind === "static" || selectedKind === "live") {
      await saveLibraryFolders(selectedKind);
    }
  };
  dialog.oncancel = (event) => { event.preventDefault(); dialog.close(); };
  if (dialog.open) dialog.close();
  dialog.showModal();
  await load(current);
}

let liveRendererRepair = null;
let liveRendererMonitor = null;
const LIVE_RENDERER_MONITOR_SAMPLES = 12;
const LIVE_RENDERER_MONITOR_DELAY = 1500;

async function repairLiveRendererIfNeeded(force = false) {
  const extension = state?.live_wallpaper?.extension || {};
  if (liveRendererRepair) {
    await liveRendererRepair;
    return;
  }
  if (
    !state?.live_wallpaper?.active ||
    (!force && !extension.renderer_needs_restart)
  ) {
    return;
  }
  liveRendererRepair = (async () => {
    try {
      const result = await api("/api/live-wallpaper", {
        method: "POST",
        body: { action: "repair", force },
      });
      state = result.state;
      renderAll();
      showToast(result.message || "Renderização do papel de parede vivo recuperada.", "success", 6000);
    } catch (error) {
      showToast(`Não foi possível recuperar o papel de parede vivo: ${error.message}`, "error", 8000);
    } finally {
      liveRendererRepair = null;
    }
  })();
  await liveRendererRepair;
}

function startLiveRendererMonitor() {
  if (liveRendererMonitor) return liveRendererMonitor;
  liveRendererMonitor = (async () => {
    try {
      for (let sample = 0; sample < LIVE_RENDERER_MONITOR_SAMPLES; sample += 1) {
        await new Promise((resolve) => window.setTimeout(resolve, LIVE_RENDERER_MONITOR_DELAY));
        if (document.hidden || !state?.live_wallpaper?.active) return;
        const health = await api("/api/live-health");
        if (!health.active) return;
        if (health.renderer_needs_restart) {
          await repairLiveRendererIfNeeded(true);
          return;
        }
      }
    } catch (error) {
      /* A leitura é apenas diagnóstica; falhas transitórias não alteram o vídeo. */
    } finally {
      liveRendererMonitor = null;
    }
  })();
  return liveRendererMonitor;
}

async function liveWallpaperAction(body, successMessage) {
  const extension = state?.live_wallpaper?.extension || {};
  if (extension.needs_relogin && ["apply", "repair", "pause", "resume"].includes(body.action)) {
    showToast(
      "A extensão está instalada, mas esta sessão do GNOME ainda não a reconhece. Saia da sessão e entre novamente; depois recarregue o Vesper.",
      "error", 10000,
    );
    return;
  }
  const flag = $("#lw-dirty");
  const buttons = ["#btn-lw-save", "#btn-lw-restore", "#btn-lw-battery", "#btn-lw-pause", "#btn-lw-toggle"]
    .map((selector) => $(selector))
    .filter(Boolean);
  for (const button of buttons) button.disabled = true;
  flag.hidden = false;
  try {
    const result = await api("/api/live-wallpaper", { method: "POST", body });
    state = result.state;
    renderAll();
    showToast(successMessage || result.message || "Papel de parede vivo atualizado.", "success", 8000);
    await repairLiveRendererIfNeeded();
    startLiveRendererMonitor();
  } catch (error) {
    showToast(error.message, "error", 7000);
    renderLiveWallpaper();
  } finally {
    flag.hidden = true;
  }
}

function renderThemeFeed() {
  const feed = state?.theme?.feed || [];
  const container = $("#theme-icon-feed");
  if (!container) return;
  const shellVersion = state?.theme?.options?.shell_version || "";
  container.innerHTML = "";
  const fragment = document.createDocumentFragment();
  for (const item of feed) {
    const card = document.createElement("article");
    card.className = `theme-feed-card${item.compatible ? "" : " is-incompatible"}`;
    const statusPill = item.compatible
      ? `<span class="pill">Compatível GNOME ${escapeHtml(shellVersion)}</span>`
      : `<span class="pill danger">Incompatível GNOME ${escapeHtml(shellVersion)}</span>`;
    const action = item.installed
      ? `<button type="button" class="btn ghost" disabled>Instalado</button>`
      : item.compatible
        ? `<button type="button" class="btn primary" data-feed-install="${escapeHtml(item.id)}">Baixar e instalar</button>`
        : `<button type="button" class="btn ghost" disabled title="Não suporta a versão atual do GNOME">Baixar e instalar</button>`;
    card.innerHTML = `
      <div class="theme-feed-thumb">
        ${item.thumb ? `<img src="${escapeHtml(item.thumb)}" alt="" loading="lazy">` : ""}
        ${statusPill}
      </div>
      <div class="theme-feed-body">
        <div class="theme-feed-head"><strong>${escapeHtml(item.name)}</strong></div>
        <p>${escapeHtml(item.description)}</p>
        <small>${escapeHtml(item.source)} · ${item.kind === "icon" ? "Ícones" : "Tema"}</small>
        ${item.provides ? `<small class="theme-feed-provides">Fornece: ${escapeHtml(item.provides)}</small>` : ""}
        <div class="theme-feed-actions">
          ${item.url ? `<a class="btn ghost" href="${escapeHtml(item.url)}" target="_blank" rel="noopener noreferrer">Página oficial</a>` : ""}
          ${action}
        </div>
      </div>`;
    fragment.append(card);
  }
  container.append(fragment);
  $("#theme-feed-status").textContent = `${feed.filter((item) => item.compatible).length} compatíveis`;
}

function renderAuthorialThemes() {
  const list = state?.theme?.authorial || [];
  const container = $("#authorial-themes");
  if (!container) return;
  container.innerHTML = "";
  const fragment = document.createDocumentFragment();
  for (const item of list) {
    const card = document.createElement("article");
    card.className = "theme-feed-card";
    const action = item.installed
      ? `<button type="button" class="btn primary" data-authorial-apply="${escapeHtml(item.id)}">Aplicar</button>
         <button type="button" class="btn ghost" data-authorial-generate="${escapeHtml(item.id)}">Gerar novamente</button>`
      : `<button type="button" class="btn primary" data-authorial-generate="${escapeHtml(item.id)}">Gerar tema</button>`;
    const appearanceLabel = item.appearance === "light" ? "Claro" : "Escuro";
    card.innerHTML = `
      <div class="theme-feed-thumb">
        <img src="/api/authorial-themes/preview?id=${encodeURIComponent(item.id)}" alt="Prévia de ${escapeHtml(item.name)}" loading="lazy">
        <span class="pill">${appearanceLabel}${item.installed ? " · gerado" : ""}</span>
      </div>
      <div class="theme-feed-body">
        <div class="theme-feed-head"><strong>${escapeHtml(item.name)}</strong></div>
        <p>${escapeHtml(item.description || "")}</p>
        <small>${escapeHtml(item.author || "Vesper")} · Tema autoral · ${appearanceLabel}</small>
        <div class="theme-feed-actions">${action}</div>
      </div>`;
    fragment.append(card);
  }
  container.append(fragment);
  const status = $("#authorial-status");
  if (status) status.textContent = `${list.filter((item) => item.installed).length}/${list.length} gerados`;
}

async function generateAuthorialTheme(id, button) {
  const previousLabel = button.textContent;
  button.disabled = true;
  button.textContent = "Gerando…";
  try {
    const result = await api("/api/authorial-themes/generate", { method: "POST", body: { id } });
    state = result.state;
    if (!draftThemeDirty) setDraftThemeFromState();
    renderThemes();
    renderThemeFeed();
    renderAuthorialThemes();
    showToast(result.message || "Tema autoral gerado.", "success", 9000);
  } catch (error) {
    showToast(error.message, "error", 9000);
    button.disabled = false;
    button.textContent = previousLabel;
  }
}

async function applyAuthorialTheme(id, button) {
  const previousLabel = button.textContent;
  button.disabled = true;
  button.textContent = "Aplicando…";
  try {
    const result = await api("/api/authorial-themes/apply", { method: "POST", body: { id } });
    state = result.state;
    setDraftThemeFromState();
    if (typeof rotationDirty !== "undefined" && !rotationDirty) syncRotationDraftFromState();
    renderAll();
    showToast(result.message || "Tema autoral aplicado.", "success", 9000);
  } catch (error) {
    showToast(error.message, "error", 9000);
    button.disabled = false;
    button.textContent = previousLabel;
  }
}

function renderBlurMy() {
  const info = state?.blurmy;
  const status = $("#blurmy-status");
  const box = $("#blurmy-actions");
  if (!status || !box) return;
  if (!info) {
    status.textContent = "—";
    box.innerHTML = "";
    return;
  }
  let label = "Não instalado";
  if (info.active && info.installed) label = "Ativo (clone do usuário)";
  else if (info.active) label = "Ativo (extensão do sistema)";
  else if (info.installed) label = "Instalado (aguardando login)";
  else if (info.enabled) label = "Ativado";
  status.textContent = label;
  const buttonLabel =
    info.active && info.installed
      ? "Reinstalar e aplicar preset"
      : info.active
        ? "Instalar clone e aplicar preset"
        : "Instalar, ativar e aplicar preset";
  const note = info.installed
    ? "Clone do usuário instalado — o Shell o carrega no próximo login."
    : info.enabled
      ? "Usando a extensão do sistema; instale o clone para fixar o preset embutido."
      : "Extensão desativada — use o botão para instalar e ativar.";
  box.innerHTML = `<span class="hint" style="align-self:center;margin-right:auto">${escapeHtml(note)}</span>
    <button type="button" class="btn primary" data-blurmy-install>${escapeHtml(buttonLabel)}</button>`;
}

async function installBlurMy(button) {
  const previousLabel = button.textContent;
  button.disabled = true;
  button.textContent = "Aplicando…";
  try {
    const result = await api("/api/blurmy/install", { method: "POST", body: { preset: true, enable: true } });
    state = result.state;
    renderAll();
    showToast(result.message || "Blur my Shell instalado.", "success", 10000);
  } catch (error) {
    showToast(error.message, "error", 9000);
    button.disabled = false;
    button.textContent = previousLabel;
  }
}

async function resetShellTheme(button) {
  const previousLabel = button.textContent;
  button.disabled = true;
  button.textContent = "Restaurando…";
  try {
    const result = await api("/api/theme/reset-shell", { method: "POST", body: {} });
    state = result.state;
    setDraftThemeFromState();
    renderAll();
    showToast(result.message || "Tema do Shell restaurado para o padrão.", "success", 8000);
  } catch (error) {
    showToast(error.message, "error", 7000);
  } finally {
    button.disabled = false;
    button.textContent = previousLabel;
  }
}

async function installCuratedTheme(id, button) {
  const previousLabel = button.textContent;
  button.disabled = true;
  button.textContent = "Baixando…";
  try {
    const result = await api("/api/theme-feed/install", { method: "POST", body: { id } });
    state = result.state;
    if (!draftThemeDirty) setDraftThemeFromState();
    renderThemes();
    renderThemeFeed();
    renderAuthorialThemes();
    showToast(result.message || "Tema instalado.", "success", 9000);
  } catch (error) {
    showToast(error.message, "error", 9000);
    button.disabled = false;
    button.textContent = previousLabel;
  }
}

function updateStaticToggle() {
  const button = $("#btn-static-toggle");
  if (!button || !state) return;
  const active = state.wallpaper.current.kind === "single" && !state.wallpaper.current.is_rotation_active;
  button.textContent = active ? "Desativar" : "Ativar";
  button.className = active ? "btn ghost" : "btn primary";
}

let gdmPage = 0;
const GDM_PAGE_SIZE = 12;
let gdmBusy = false;
let preparedChoice = "";

function gdmChoice() {
  const mode = $("#gdm-source").value;
  const live = state.live_wallpaper || {};
  const video = mode === "video" || (mode === "auto" && live.active && live.current?.video_version);
  const item = state.wallpaper?.library?.find(i => i.path === $("#gdm-library").value);
  const current = state.wallpaper?.current || {};
  const path = mode === "library" ? item?.path : video ? live.current?.video_path : current.preview_path;
  const version = mode === "library" ? item?.version : video ? live.current?.video_version : current.preview_version;
  const key = JSON.stringify([mode, path, version, state.gdm?.poster_url]);
  const ready = state.gdm?.poster_exists && (mode === "prepared" || preparedChoice === key);
  return { mode, path, version, video, key, ready };
}

function renderGdmChoices() {
  const grid = $("#gdm-grid");
  const library = state.wallpaper?.library || [];
  grid.replaceChildren();
  if ($("#gdm-source").value !== "library") return;
  const start = gdmPage * GDM_PAGE_SIZE;
  for (const item of library.slice(start, start + GDM_PAGE_SIZE)) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.path = item.path;
    button.title = `${item.name} — ${item.folder}`;
    const img = new Image();
    img.alt = item.name;
    img.loading = "lazy";
    img.decoding = "async";
    img.src = `/api/thumb?path=${encodeURIComponent(item.path)}&v=${item.version || item.mtime}`;
    button.append(img);
    button.onclick = () => {
      $("#gdm-library").value = item.path;
      updateGdmPreview();
    };
    grid.append(button);
  }
  $("#gdm-prev").hidden = gdmPage === 0;
  $("#gdm-more").hidden = start + GDM_PAGE_SIZE >= library.length;
}

function updateGdmPreview() {
  const {mode, path, version, video, ready} = gdmChoice();
  const gdm = state.gdm || {};
  const poster = $("#gdm-poster");
  const library = mode === "library";
  $("#gdm-library-wrap").hidden = $("#gdm-choices").hidden = !library;
  $("#gdm-commands-wrap").hidden = true;
  $("#gdm-note").textContent = ready ? "Confira o JPEG antes de instalar." : "Prepare a imagem selecionada para conferir o JPEG antes de instalar.";
  for (const button of $$("#gdm-grid button")) {
    button.setAttribute("aria-pressed", String(button.dataset.path === path));
  }
  const available = mode !== "prepared" && path && version;
  $("#btn-gdm-generate").disabled = gdmBusy || !available;
  $("#btn-gdm-install").disabled = true;
  $("#gdm-status").textContent = ready ? (gdm.installed ? "Instalado" : "Imagem pronta") : "Prévia";
  $("#gdm-source-label").textContent = mode === "prepared" ? "Último JPEG preparado para instalação"
    : available ? `${video ? "Quadro do vídeo" : "Imagem"}: ${path.split("/").pop()}` : "Escolha uma fonte disponível.";
  const url = ready ? gdm.poster_url : available
    ? `/api/${video ? "video-thumb" : "thumb"}?path=${encodeURIComponent(path)}&v=${version}` : "";
  if (url && poster.getAttribute("src") === url && !poster.hidden) {
    $("#btn-gdm-install").disabled = gdmBusy || !ready || !poster.naturalWidth;
    return;
  }
  poster.hidden = !url;
  $("#gdm-poster-placeholder").hidden = !!url;
  $("#gdm-poster-placeholder-text").textContent = "Nenhuma imagem disponível";
  poster.onload = () => {
    $("#btn-gdm-install").disabled = gdmBusy || !gdmChoice().ready;
  };
  poster.onerror = () => {
    poster.hidden = true;
    $("#gdm-poster-placeholder").hidden = false;
    $("#gdm-poster-placeholder-text").textContent = "Prévia indisponível";
    $("#btn-gdm-install").disabled = true;
  };
  if (url) poster.src = url;
  else poster.removeAttribute("src");
}

function renderGdm() {
  const gdm = state.gdm || {};
  const note = $("#gdm-note");
  const librarySelect = $("#gdm-library");
  const chosen = librarySelect.value;
  librarySelect.replaceChildren();
  for (const item of state.wallpaper?.library || []) {
    const option = document.createElement("option");
    option.value = item.path;
    option.textContent = `${item.name} — ${item.folder}`;
    librarySelect.append(option);
  }
  if ([...librarySelect.options].some(option => option.value === chosen)) librarySelect.value = chosen;
  $("#gdm-source option[value=prepared]").disabled = !gdm.poster_exists;
  gdmPage = Math.max(0, Math.floor(librarySelect.selectedIndex / GDM_PAGE_SIZE));
  renderGdmChoices();
  updateGdmPreview();
  if (note) {
    note.textContent = gdm.overlay
      ? "Tema exclusivo do GDM. Após instalar, reinicie o computador quando for conveniente. O alto contraste permanece original."
      : "Modo dconf: o tema do GDM pode ignorar o fundo. A instalação requer autorização.";
  }
}

function setGdmBusy(busy) {
  gdmBusy = busy;
  for (const el of $$("#gdm-card select, #gdm-card button")) el.disabled = busy;
  if (!busy) {
    const note = $("#gdm-note");
    const message = note.textContent;
    updateGdmPreview();
    note.textContent = message;
  }
}

async function generateGdmPoster() {
  const button = $("#btn-gdm-generate");
  const wrap = $("#gdm-commands-wrap");
  const commands = $("#gdm-commands");
  const note = $("#gdm-note");
  if (!button || gdmBusy) return;
  const {mode: source, path, version} = gdmChoice();
  setGdmBusy(true);
  button.textContent = "Gerando…";
  try {
    const result = await api("/api/wallpaper/gdm-poster", {
      method: "POST", body: { source, path, expected_path: path, version },
    });
    state = result.state;
    preparedChoice = JSON.stringify([source, path, version, state.gdm.poster_url]);
    renderGdm();
    setGdmBusy(false);
    if (!gdmChoice().ready) return;
    if (result.commands?.length) {
      if (wrap) wrap.hidden = false;
      if (commands) commands.textContent = result.commands.join("\n");
    } else if (wrap) {
      wrap.hidden = true;
    }
    if (note && result.message) note.textContent = result.message;
  } catch (error) {
    if (note) note.textContent = error?.message || "Falha ao gerar o quadro do GDM.";
  } finally {
    if (gdmBusy) setGdmBusy(false);
    button.textContent = "Preparar imagem do GDM";
  }
}

async function installGdmPoster() {
  const button = $("#btn-gdm-install");
  const note = $("#gdm-note");
  if (gdmBusy || !gdmChoice().ready) return;
  setGdmBusy(true);
  button.textContent = "Aguardando autorização…";
  try {
    const result = await api("/api/wallpaper/gdm-install", { method: "POST", body: {poster_url: state.gdm.poster_url} });
    state = result.state;
    renderGdm();
    if (note) note.textContent = result.message;
    $("#gdm-commands-wrap").hidden = true;
  } catch (error) {
    if (note) note.textContent = error?.message || "Não foi possível instalar no GDM.";
  } finally {
    setGdmBusy(false);
    button.textContent = "Instalar no GDM (pedir senha)";
  }
}

function renderAll() {
  if (!state) return;
  renderThemes();
  renderThemeFeed();
  renderAuthorialThemes();
  renderBlurMy();
  renderWallpaperHero();
  renderRotation();
  renderLiveWallpaper();
  renderGdm();
  scheduleRotationRefresh();
  renderLibraryControls();
  renderLibrary();
  renderLiveLibrary();
  updateStaticToggle();
  const libraryConfig = state.library_config || {};
  const staticFolder = $("#static-library-folder");
  const liveFolder = $("#live-library-folder-config");
  if (staticFolder) staticFolder.value = libraryConfig.static_folders?.[0] ? abbreviateHome(libraryConfig.static_folders[0]) : "";
  if (liveFolder) liveFolder.value = libraryConfig.live_folders?.[0] ? abbreviateHome(libraryConfig.live_folders[0]) : "";
  renderAbout();
  renderTweaks();
  const scheme = state.theme.options.color_schemes.find((item) => item.value === state.theme.current.color_scheme);
  document.documentElement.dataset.scheme = scheme ? scheme.value : "default";
}

/* ------------------------------------------------------------------ eventos */

function updateLiveFrequency() {
  const disabled = !$("#lw-change-wallpaper").checked;
  $("#lw-frequency").disabled = disabled;
  $("#lw-change-wallpaper-interval").disabled = disabled || $("#lw-frequency").value === "login";
}

function bindEvents() {
  document.addEventListener("visibilitychange", () => scheduleRotationRefresh(true));
  $("#rotation-frequency").addEventListener("change", () => {
    updateRotationDirtyUI();
    updateRotationCycleLabel();
  });
  $("#lw-frequency").addEventListener("change", updateLiveFrequency);
  $("#lw-change-wallpaper").addEventListener("change", updateLiveFrequency);
  for (const button of $$(".tab")) {
    button.addEventListener("click", () => switchTab(button.dataset.tab));
  }

  const colorControl = $("#color-scheme-control");
  colorControl.addEventListener("click", (event) => {
    const button = event.target.closest(".seg-btn");
    if (!button || !draftTheme) return;
    draftTheme.color_scheme = button.dataset.value;
    renderThemes();
  });

  const swatches = $("#accent-swatches");
  swatches.addEventListener("click", (event) => {
    const button = event.target.closest(".accent-swatch");
    if (!button || !draftTheme) return;
    draftTheme.accent_color = button.dataset.value;
    renderThemes();
  });

  $("#shell-theme").addEventListener("change", (event) => {
    draftTheme.shell_theme = event.target.value;
    const entry = (state.theme.options.shell || []).find((item) => item.name === draftTheme.shell_theme);
    if (entry && entry.bundled_gtk && entry.libadwaita_layer) {
      draftTheme.gtk_theme = entry.name;
    }
    renderThemes();
  });
  $("#gtk-theme").addEventListener("change", (event) => {
    draftTheme.gtk_theme = event.target.value;
    renderThemes();
  });
  $("#icon-theme").addEventListener("change", (event) => {
    draftTheme.icon_theme = event.target.value;
    updateThemeDirtyUI();
  });
  $("#cursor-theme").addEventListener("change", (event) => {
    draftTheme.cursor_theme = event.target.value;
    updateThemeDirtyUI();
  });

  $("#btn-apply-theme").addEventListener("click", applyTheme);
  $("#btn-discard-theme").addEventListener("click", () => {
    if (!state) return;
    setDraftThemeFromState();
    renderThemes();
  });
  $("#btn-reset-theme").addEventListener("click", resetThemeToFactory);

  $("#theme-icon-feed").addEventListener("click", (event) => {
    const button = event.target.closest("[data-feed-install]");
    if (!button || button.disabled) return;
    installCuratedTheme(button.dataset.feedInstall, button);
  });

  $("#authorial-themes").addEventListener("click", (event) => {
    const applyButton = event.target.closest("[data-authorial-apply]");
    if (applyButton && !applyButton.disabled) {
      applyAuthorialTheme(applyButton.dataset.authorialApply, applyButton);
      return;
    }
    const button = event.target.closest("[data-authorial-generate]");
    if (!button || button.disabled) return;
    generateAuthorialTheme(button.dataset.authorialGenerate, button);
  });

  $("#blurmy-actions").addEventListener("click", (event) => {
    const button = event.target.closest("[data-blurmy-install]");
    if (!button || button.disabled) return;
    installBlurMy(button);
  });

  $("#btn-reset-shell").addEventListener("click", (event) => resetShellTheme(event.currentTarget));

  $("#picture-options").addEventListener("change", changePictureOptions);
  $("#btn-bluefin-default").addEventListener("click", restoreBluefinWallpaper);
  $("#btn-static-toggle").addEventListener("click", async () => {
    const active = state.wallpaper.current.kind === "single" && !state.wallpaper.current.is_rotation_active;
    if (active) {
      await restoreBluefinWallpaper();
    } else {
      const currentPath = state.wallpaper.current.preview_path;
      if (currentPath) await applySingleWallpaper({ path: currentPath });
      else if (state.wallpaper.library[0]) await applySingleWallpaper(state.wallpaper.library[0]);
      else showToast("Nenhum wallpaper estático encontrado na biblioteca configurada.", "error", 7000);
    }
  });

  const transitionInput = $("#rotation-transition");
  transitionInput.addEventListener("input", () => {
    const value = Number(transitionInput.value);
    if (Number.isFinite(value) && value >= 0 && value <= 60) {
      rotationDraft.transition = value;
      updateRotationDirtyUI();
      updateRotationCycleLabel();
    }
  });
  transitionInput.addEventListener("change", () => {
    let value = Number(transitionInput.value);
    if (!Number.isFinite(value)) value = rotationDraft.transition;
    value = Math.min(60, Math.max(0, value));
    rotationDraft.transition = value;
    transitionInput.value = String(value);
    updateRotationDirtyUI();
    updateRotationCycleLabel();
  });

  const defaultDurationInput = $("#rotation-default-duration");
  const savedDefault = Number(window.localStorage.getItem("bts-default-duration-min"));
  if (Number.isFinite(savedDefault) && savedDefault >= 0.1 && savedDefault <= 10080) {
    defaultDurationMinutes = savedDefault;
    defaultDurationInput.value = String(savedDefault);
  }
  defaultDurationInput.addEventListener("change", () => {
    let value = Number(defaultDurationInput.value);
    if (!Number.isFinite(value)) value = defaultDurationMinutes;
    value = Math.min(10080, Math.max(0.1, value));
    defaultDurationMinutes = value;
    defaultDurationInput.value = String(value);
    try {
      window.localStorage.setItem("bts-default-duration-min", String(value));
    } catch (error) {
      /* armazenamento local indisponível */
    }
    updateRotationDirtyUI();
    updateRotationCycleLabel();
  });

  $("#btn-save-rotation").addEventListener("click", saveRotation);

  const readLiveSettings = () => ({
    action: "settings",
    volume: Number($("#lw-volume").value),
    mute: $("#lw-mute").checked,
    content_fit: Number($("#lw-fit").value),
    pause_on_fullscreen: Number($("#lw-pause").value),
    show_on_lock_screen: $("#lw-lock-screen").checked,
    change_wallpaper: $("#lw-change-wallpaper").checked,
    change_wallpaper_login: $("#lw-frequency").value === "login",
    change_wallpaper_interval: Number($("#lw-change-wallpaper-interval").value),
    change_wallpaper_mode: Number($("#lw-change-wallpaper-mode").value),
    change_wallpaper_directory: $("#lw-change-wallpaper-directory").value,
    corner_radius: Number($("#lw-corner-radius").value),
  });

  $("#btn-lw-toggle").addEventListener("click", () => {
    if (!state) return;
    if (state.live_wallpaper?.active) {
      liveWallpaperAction({ action: "stop" });
      return;
    }
    const lw = state.live_wallpaper || {};
    const path = lw.current?.video_path || lw.options?.videos?.[0]?.path || "";
    if (!path) {
      showToast("Escolha um vídeo na Biblioteca de live wallpapers abaixo.", "error", 5000);
      return;
    }
    liveWallpaperAction({ action: "apply", video_path: path });
  });
  $("#btn-lw-pause").addEventListener("click", () => {
    if (!state?.live_wallpaper?.active) return;
    liveWallpaperAction({ action: state.live_wallpaper.paused ? "resume" : "pause" });
  });
  $("#btn-lw-battery").addEventListener("click", () => {
    liveWallpaperAction({ action: "battery_saver" });
  });
  $("#btn-gdm-generate").addEventListener("click", generateGdmPoster);
  $("#btn-gdm-install").addEventListener("click", installGdmPoster);
  $("#gdm-source").addEventListener("change", renderGdm);
  $("#gdm-library").addEventListener("change", () => {
    const selected = $("#gdm-library").selectedIndex;
    const page = Math.floor(selected / GDM_PAGE_SIZE);
    if (page !== gdmPage) {
      gdmPage = page;
      renderGdmChoices();
    }
    updateGdmPreview();
  });
  $("#gdm-prev").addEventListener("click", () => {
    gdmPage = Math.max(0, gdmPage - 1);
    renderGdmChoices();
    updateGdmPreview();
  });
  $("#gdm-more").addEventListener("click", () => {
    gdmPage++;
    renderGdmChoices();
    updateGdmPreview();
  });
  $("#btn-lw-save").addEventListener("click", () => {
    liveWallpaperAction(readLiveSettings());
  });
  $("#lw-fit").addEventListener("change", (event) => {
    const value = Number(event.target.value);
    const label = event.target.selectedOptions?.[0]?.textContent?.trim() || "";
    liveWallpaperAction(
      { action: "settings", content_fit: value },
      label ? `Enquadramento aplicado: ${label}.` : "Enquadramento aplicado.",
    );
  });
  $("#btn-lw-restore").addEventListener("click", async () => {
    const confirmed = await confirmDialog({
      title: "Restaurar renderização do papel de parede vivo?",
      message:
        "Os ajustes de renderização e rotação automática serão restaurados ao padrão (Conter sem distorção, cantos 30 e rotação automática desligada).\n\nO vídeo escolhido, a pasta atual e o áudio serão preservados.",
      okLabel: "Restaurar",
      danger: false,
    });
    if (!confirmed) return;
    liveWallpaperAction({ action: "restore" });
  });

  let searchTimer = 0;
  $("#library-search").addEventListener("input", (event) => {
    const value = event.target.value;
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(() => {
      libraryFilter.query = value;
      libraryLimit = LIBRARY_PAGE;
      renderLibrary();
    }, 120);
  });
  $("#library-folder").addEventListener("change", (event) => {
    libraryFilter.folder = event.target.value;
    libraryLimit = LIBRARY_PAGE;
    renderLibrary();
  });

  let liveSearchTimer = 0;
  $("#lw-library-search").addEventListener("input", (event) => {
    const value = event.target.value;
    window.clearTimeout(liveSearchTimer);
    liveSearchTimer = window.setTimeout(() => {
      liveLibraryFilter.query = value;
      liveLibraryLimit = LIVE_LIBRARY_PAGE;
      renderLiveLibrary();
    }, 120);
  });
  $("#lw-library-folder").addEventListener("change", (event) => {
    liveLibraryFilter.folder = event.target.value;
    liveLibraryLimit = LIVE_LIBRARY_PAGE;
    renderLiveLibrary();
  });
  $("#btn-lw-library-more").addEventListener("click", () => {
    liveLibraryLimit += LIVE_LIBRARY_PAGE;
    renderLiveLibrary();
  });
  const liveLibraryGrid = $("#lw-library-grid");
  liveLibraryGrid.addEventListener("click", (event) => {
    const card = event.target.closest(".lib-card");
    if (!card) return;
    const item = (state.live_wallpaper?.options?.videos || [])
      .find((entry) => entry.path === card.dataset.path);
    if (item) activateLiveVideo(item);
  });
  for (const input of $$(".folder-picker-input")) {
    input.addEventListener("click", () => openFolderPicker(input.dataset.kind));
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        openFolderPicker(input.dataset.kind);
      }
    });
  }

  $("#btn-library-more").addEventListener("click", () => {
    libraryLimit += LIBRARY_PAGE;
    renderLibrary();
  });

  const libraryGrid = $("#library-grid");
  libraryGrid.addEventListener("click", (event) => {
    const actionButton = event.target.closest("[data-action]");
    const card = event.target.closest(".lib-card");
    if (!card) return;
    const path = card.dataset.path;
    const item = state.wallpaper.library.find((entry) => entry.path === path);
    if (!item) return;
    const action = actionButton ? actionButton.dataset.action : null;
    if (action === "single") {
      applySingleWallpaper(item);
    } else {
      openPreview(item);
    }
  });

  $("#preview-apply").addEventListener("click", async () => {
    if (!previewItem) return;
    const ok = await applySingleWallpaper(previewItem);
    if (ok) closePreview();
  });
  $("#preview-close").addEventListener("click", closePreview);
  const previewDialog = $("#preview-dialog");
  previewDialog.addEventListener("click", (event) => {
    if (event.target === previewDialog) closePreview();
  });

  $("#btn-tweaks-check").addEventListener("click", checkTweaksUpdates);
  $("#btn-tweaks-update").addEventListener("click", () => runTweaksUpdate(false));
  $("#btn-tweaks-reinstall").addEventListener("click", () => runTweaksUpdate(true));
  const tweaksIcon = $("#tweaks-icon");
  if (tweaksIcon) tweaksIcon.addEventListener("error", () => { tweaksIcon.hidden = true; });

  $("#btn-uninstall").addEventListener("click", uninstallWebapp);
  $("#btn-install-pwa").addEventListener("click", async () => {
    if (!deferredInstallPrompt) return;
    deferredInstallPrompt.prompt();
    try {
      await deferredInstallPrompt.userChoice;
    } catch (error) {
      /* ignorar */
    }
    deferredInstallPrompt = null;
    renderAbout();
  });

  window.addEventListener("beforeinstallprompt", (event) => {
    event.preventDefault();
    deferredInstallPrompt = event;
    renderAbout();
  });
  window.addEventListener("appinstalled", () => {
    deferredInstallPrompt = null;
    showToast("Webapp instalado no navegador.", "success");
    renderAbout();
  });

  window.addEventListener("hashchange", () => switchTab(location.hash.replace(/^#/, "")));
}

/* --------------------------------------------------------------------- init */

async function init() {
  bindEvents();
  switchTab(location.hash.replace(/^#/, "") || "themes");

  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("/sw.js").catch(() => {
        /* PWA offline é opcional; o app funciona normalmente sem SW. */
      });
    });
  }

  try {
    const result = await api("/api/state");
    state = result.state;
    setDraftThemeFromState();
    syncRotationDraftFromState();
    renderAll();
    await repairLiveRendererIfNeeded();
    startLiveRendererMonitor();
    // O status vem primeiro do cache local (instantâneo); a consulta ao
    // Debian só acontece em segundo plano, sem travar a interface.
    loadTweaksStatus(false, { silent: true }).then(() => {
      const checked = tweaksStatus && tweaksStatus.last_checked ? Date.parse(tweaksStatus.last_checked) : 0;
      if (!checked || Date.now() - checked > TWEAKS_CHECK_TTL_MS) {
        loadTweaksStatus(true, { silent: true });
      }
    });
  } catch (error) {
    updateConnection(false);
    showToast(`Não foi possível carregar o estado: ${error.message}`, "error", 10000);
  }
}

document.addEventListener("DOMContentLoaded", init);
