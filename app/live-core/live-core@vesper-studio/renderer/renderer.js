// SPDX-License-Identifier: GPL-3.0-or-later

// src/constants.ts
var APPLICATION_ID = "io.github.rgnldo.VesperRenderer";
var RENDERER_OBJECT_PATH = `/${APPLICATION_ID.replaceAll(".", "/")}`;

// src/renderer/renderer.ts
import GObject from "gi://GObject";
import Gtk from "gi://Gtk?version=4.0";
import Gio from "gi://Gio";
import GLib from "gi://GLib";
import Gdk from "gi://Gdk?version=4.0";
import Gst from "gi://Gst";
var gstVersion = Gst.version();
console.log(`GStreamer version: ${gstVersion.join(".")}`);
var gtkVersion = [
  Gtk.get_major_version(),
  Gtk.get_minor_version(),
  Gtk.get_micro_version()
];
console.log(`Gtk version: ${gtkVersion.join(".")}`);
var isGstVersionAtLeast = (major, minor) => gstVersion[0] > major || gstVersion[0] === major && gstVersion[1] >= minor;
var GstPlay = null;
try {
  GstPlay = (await import("gi://GstPlay")).default;
} catch (e) {
  console.error(e);
  console.warn("GstPlay, or the typelib is not installed. Renderer will fallback to GtkMediaFile!");
}
var haveGstPlay = GstPlay !== null;
var GstAudio = null;
try {
  GstAudio = (await import("gi://GstAudio")).default;
} catch (e) {
  console.error(e);
  console.warn("GstAudio, or the typelib is not installed.");
}
var haveGstAudio = GstAudio !== null;
var useGstGL = isGstVersionAtLeast(1, 24);
var extSettings = null;
var extSchemaId = "io.github.rgnldo.vesper.live-core";
var settingsSchemaSource = Gio.SettingsSchemaSource.get_default();
if (settingsSchemaSource?.lookup(extSchemaId, false))
  extSettings = Gio.Settings.new(extSchemaId);
var preferClappersink = extSettings?.get_boolean("prefer-clappersink") ?? false;
var forceMediaFile = extSettings?.get_boolean("force-mediafile") ?? false;
var isEnableVADecoders = extSettings?.get_boolean("enable-va") ?? false;
var isEnableNvSl = extSettings?.get_boolean("enable-nvsl") ?? false;
var isEnableGraphicsOffload = extSettings?.get_boolean("enable-graphics-offload") ?? false;
var codePath = "src";
var contentFit = extSettings?.get_int("content-fit") ?? Gtk.ContentFit.CONTAIN;
var mute = extSettings?.get_boolean("mute") ?? false;
var nohide = false;
var videoPath = extSettings?.get_string("video-path") ?? "";
var volume = (extSettings?.get_int("volume") ?? 50) / 100;
var randomStartPosition = extSettings?.get_boolean("random-start-position") ?? false;
var changeWallpaper = extSettings?.get_boolean("change-wallpaper") ?? true;
var changeWallpaperDirectoryPath = extSettings?.get_string("change-wallpaper-directory-path") ?? "";
var changeWallpaperMode = extSettings?.get_int("change-wallpaper-mode") ?? 0;
var changeWallpaperInterval = extSettings?.get_int("change-wallpaper-interval") ?? 15;
var windowDimension = { width: 1920, height: 1080 };
var windowed = false;
var isDebugMode = extSettings?.get_boolean("debug-mode") ?? true;
var changeWallpaperTimerId = null;
var HanabiRendererWindow = GObject.registerClass(
  { GTypeName: "HanabiRendererWindow" },
  class HanabiRendererWindow2 extends Gtk.ApplicationWindow {
    _setup(widget, gdkMonitor) {
      const cssProvider = new Gtk.CssProvider();
      cssProvider.load_from_file(
        Gio.File.new_for_path(
          GLib.build_filenamev([codePath, "renderer", "stylesheet.css"])
        )
      );
      Gtk.StyleContext.add_provider_for_display(
        Gdk.Display.get_default(),
        cssProvider,
        Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
      );
      this.set_child(widget);
      if (!windowed) {
        const geometry = gdkMonitor.get_geometry();
        this.set_size_request(geometry.width, geometry.height);
        this.set_resizable(false);
      }
    }
  }
);
var HanabiRenderer = GObject.registerClass(
  { GTypeName: "HanabiRenderer" },
  class HanabiRenderer2 extends Gtk.Application {
    hanabiWindows;
    pictures;
    sharedPaintable;
    gstImplName;
    playing;
    randomStartPending;
    geometryRebuildPending;
    play;
    adapter;
    media;
    dbus;
    display;
    monitors;
    constructor(props) {
      super({
        application_id: APPLICATION_ID,
        flags: Gio.ApplicationFlags.HANDLES_COMMAND_LINE,
        ...props
      });
      GLib.log_set_debug_enabled(isDebugMode);
      this.hanabiWindows = [];
      this.pictures = [];
      this.sharedPaintable = null;
      this.gstImplName = "";
      this.playing = false;
      this.randomStartPending = true;
      this.play = null;
      this.adapter = null;
      this.media = null;
      this.dbus = null;
      this.display = null;
      this.monitors = [];
      this.exportDbus();
      this.setupGst();
      this.connect("activate", (app) => {
        this.display = Gdk.Display.get_default();
        this.monitors = this.display ? Array.from(
          { length: this.display.get_monitors().get_n_items() },
          (_, i) => this.display.get_monitors().get_item(i)
        ) : [];
        if (!app.activeWindow) {
          this.buildUI();
          this.hanabiWindows.forEach((window) => window.present());
          this.setupMonitorTracking();
        }
      });
      this.connect("command-line", (_app, commandLine) => {
        const argv = commandLine.get_arguments();
        if (this.parseArgs(argv)) {
          this.activate();
          commandLine.set_exit_status(0);
        } else {
          commandLine.set_exit_status(1);
        }
      });
      this.connect("shutdown", () => this.stopPlayback());
      extSettings?.connect("changed", (settings, key) => {
        switch (key) {
          case "video-path":
            videoPath = settings.get_string(key);
            this.setFilePath(videoPath);
            break;
          case "mute":
            mute = settings.get_boolean(key);
            this.setMute(mute);
            break;
          case "volume":
            volume = settings.get_int(key) / 100;
            this.setVolume(volume);
            break;
          case "random-start-position":
            randomStartPosition = settings.get_boolean(key);
            break;
          case "change-wallpaper":
            changeWallpaper = settings.get_boolean(key);
            this.setAutoWallpaper();
            break;
          case "change-wallpaper-interval":
            changeWallpaperInterval = settings.get_int(key);
            this.setAutoWallpaper();
            break;
          case "change-wallpaper-directory-path":
            changeWallpaperDirectoryPath = settings.get_string(key);
            this.setAutoWallpaper();
            break;
          case "change-wallpaper-mode":
            changeWallpaperMode = settings.get_int(key);
            break;
          case "content-fit":
            contentFit = settings.get_int(key);
            this.pictures.forEach(
              (picture) => picture.set_content_fit(contentFit)
            );
            break;
          case "debug-mode":
            isDebugMode = settings.get_boolean(key);
            GLib.log_set_debug_enabled(isDebugMode);
            break;
        }
      });
    }
    parseArgs(argv) {
      let lastCommand = null;
      for (const arg of argv) {
        if (!lastCommand) {
          switch (arg) {
            case "-M":
            case "--mute":
              mute = true;
              console.debug(`mute = ${mute}`);
              break;
            case "-N":
            case "--nohide":
              nohide = true;
              console.debug(`nohide = ${nohide}`);
              break;
            case "-W":
            case "--windowed":
            case "-P":
            case "--codepath":
            case "-F":
            case "--filepath":
            case "-V":
            case "--volume":
              lastCommand = arg;
              break;
            default:
              console.error(`Argument ${arg} not recognized. Aborting.`);
              return false;
          }
          continue;
        }
        switch (lastCommand) {
          case "-W":
          case "--windowed": {
            windowed = true;
            const data = arg.split(":");
            windowDimension = {
              width: parseInt(data[0]),
              height: parseInt(data[1])
            };
            console.debug(`windowed = ${windowed}, windowDimension = ${JSON.stringify(windowDimension)}`);
            break;
          }
          case "-P":
          case "--codepath":
            codePath = arg;
            console.debug(`codepath = ${codePath}`);
            break;
          case "-F":
          case "--filepath":
            videoPath = arg;
            console.debug(`filepath = ${videoPath}`);
            break;
          case "-V":
          case "--volume":
            volume = Math.max(0, Math.min(1, parseFloat(arg)));
            console.debug(`volume = ${volume}`);
            break;
        }
        lastCommand = null;
      }
      return true;
    }
    setupGst() {
      this.setPluginDecodersRank("nvcodec", Gst.Rank.PRIMARY + 1, isEnableNvSl);
      if (isEnableVADecoders)
        this.setPluginDecodersRank("va", Gst.Rank.PRIMARY + 3);
    }
    setPluginDecodersRank(pluginName, rank, useStateless = false) {
      const gstRegistry = Gst.Registry.get();
      const features = gstRegistry.get_feature_list_by_plugin(pluginName);
      for (const feature of features) {
        const featureName = feature.get_name();
        if (!featureName)
          continue;
        if (!featureName.endsWith("dec") && !featureName.endsWith("postproc"))
          continue;
        const isStateless = featureName.includes("sl");
        if (isStateless !== useStateless)
          continue;
        const oldRank = feature.get_rank();
        if (rank === oldRank)
          continue;
        feature.set_rank(rank);
        console.debug(`changed rank: ${oldRank} -> ${rank} for ${featureName}`);
      }
    }
    currentGeometries() {
      if (!this.display)
        return [];
      const list = this.display.get_monitors();
      return Array.from({ length: list.get_n_items() }, (_, i) => list.get_item(i));
    }
    setupMonitorTracking() {
      if (!this.display)
        return;
      const list = this.display.get_monitors();
      const connectMonitor = (monitor) => {
        if (monitor)
          monitor.connect("notify::geometry", () => this.scheduleGeometryRebuild());
      };
      for (let i = 0; i < list.get_n_items(); i++)
        connectMonitor(list.get_item(i));
      list.connect("items-changed", () => {
        for (let i = 0; i < list.get_n_items(); i++)
          connectMonitor(list.get_item(i));
        this.scheduleGeometryRebuild();
      });
    }
    scheduleGeometryRebuild() {
      if (this.geometryRebuildPending || windowed)
        return;
      // Ao voltar da suspensão ou do desligamento da tela o GDK pode ainda
      // reportar geometria 0x0; janelas fixas nesse tamanho não se recuperam
      // (cogl "width > 0" falha e o wallpaper some). Reconstrói quando a
      // geometria voltar a ser válida.
      this.geometryRebuildPending = GLib.timeout_add(
        GLib.PRIORITY_DEFAULT,
        300,
        () => {
          this.geometryRebuildPending = null;
          this.rebuildWindowsForGeometry();
          return false;
        }
      );
    }
    rebuildWindowsForGeometry() {
      if (windowed || !this.display)
        return;
      const monitors = this.currentGeometries();
      if (!monitors.length)
        return;
      if (monitors.some((monitor) => {
        const geometry = monitor.get_geometry();
        return geometry.width <= 0 || geometry.height <= 0;
      }))
        return;
      const unchanged = this.hanabiWindows.length > 0
        && this.monitors.length === monitors.length
        && this.monitors.every((monitor, index) => {
          const before = monitor?.get_geometry();
          const now = monitors[index]?.get_geometry();
          return before && now
            && before.x === now.x && before.y === now.y
            && before.width === now.width && before.height === now.height;
        });
      if (unchanged)
        return;
      this.monitors = monitors;
      this.hanabiWindows.forEach((window) => {
        try {
          window.destroy();
        } catch (e) {
          console.warn(`Falha ao destruir janela antiga: ${e}`);
        }
      });
      this.hanabiWindows = [];
      this.pictures = [];
      this.buildUI();
      this.hanabiWindows.forEach((window) => window.present());
      console.log(`renderer reenquadrado para ${monitors.length} monitor(es)`);
    }
    buildUI() {
      this.monitors.forEach((gdkMonitor, index) => {
        let widget = this.getWidgetFromSharedPaintable();
        if (index > 0 && !widget)
          return;
        if (!widget) {
          if (!forceMediaFile && haveGstPlay) {
            let sink = null;
            if (preferClappersink)
              sink = Gst.ElementFactory.make("clappersink", "clappersink");
            if (!sink)
              sink = Gst.ElementFactory.make("gtk4paintablesink", "gtk4paintablesink");
            if (sink)
              widget = this.getWidgetFromSink(sink);
          }
          if (!widget)
            widget = this.getGtkStockWidget();
        }
        if (!widget)
          return;
        const geometry = gdkMonitor.get_geometry();
        const state = {
          position: [geometry.x, geometry.y],
          keepAtBottom: true,
          keepMinimized: true,
          keepPosition: true
        };
        const windowTitle = nohide ? `Hanabi Renderer #${index} (using ${this.gstImplName})` : `@${APPLICATION_ID}!${JSON.stringify(state)}|${index}`;
        const window = new HanabiRendererWindow({
          application: this,
          decorated: !!nohide,
          default_height: windowed ? windowDimension.height : geometry.height,
          default_width: windowed ? windowDimension.width : geometry.width,
          title: windowTitle
        });
        window._setup(widget, gdkMonitor);
        this.hanabiWindows.push(window);
      });
      console.log(`using ${this.gstImplName} for video output`);
    }
    getWidgetFromSharedPaintable() {
      if (this.sharedPaintable) {
        const picture = new Gtk.Picture({
          paintable: this.sharedPaintable,
          hexpand: true,
          vexpand: true
        });
        picture.set_content_fit(contentFit);
        this.pictures.push(picture);
        if (isEnableGraphicsOffload) {
          const offload = Gtk.GraphicsOffload["new"](picture);
          offload.set_enabled(Gtk.GraphicsOffloadEnabled.ENABLED);
          return offload;
        }
        return picture;
      }
      return null;
    }
    getWidgetFromSink(sink) {
      this.gstImplName = sink.name;
      let widget = null;
      if (sink.widget) {
        if (sink.widget instanceof Gtk.Picture) {
          this.sharedPaintable = sink.widget.paintable;
          const box = new Gtk.Box();
          box.append(sink.widget);
          box.append(this.getWidgetFromSharedPaintable());
          sink.widget.hide();
          widget = box;
        } else {
          widget = sink.widget;
        }
      } else if (sink.paintable) {
        this.sharedPaintable = sink.paintable;
        widget = this.getWidgetFromSharedPaintable();
      }
      if (!widget)
        return null;
      // O gtk4paintablesink já renderiza via GL por conta própria; embrulhá-lo
      // no glsinkbin não é necessário e está associado ao panic cross-thread
      // do gst-plugin-gtk4 no teardown ("Value accessed from different thread
      // than where it was created"). Só o clappersink usa o glsinkbin.
      if (useGstGL && this.gstImplName === "clappersink") {
        const glsink = Gst.ElementFactory.make("glsinkbin", "glsinkbin");
        if (glsink) {
          this.gstImplName = `glsinkbin + ${this.gstImplName}`;
          glsink.set_property("sink", sink);
          sink = glsink;
        }
      }
      this.play = GstPlay.Play.new(
        GstPlay.PlayVideoOverlayVideoRenderer.new_with_sink(null, sink)
      );
      this.adapter = GstPlay.PlaySignalAdapter.new(this.play);
      this.adapter.connect(
        "end-of-stream",
        (adapter) => adapter.play.seek(0)
      );
      this.adapter.connect(
        "warning",
        (_adapter, err) => {
          console.warn(err);
          this.handleGstWarning();
        }
      );
      this.adapter.connect(
        "error",
        (_adapter, err) => console.error(err)
      );
      let stateSignal = this.adapter.connect(
        "state-changed",
        (_adapter, state) => {
          if (state >= GstPlay.PlayState.PAUSED) {
            this.setVolume(volume);
            this.setMute(mute);
            if (stateSignal !== null) {
              this.adapter.disconnect(stateSignal);
              stateSignal = null;
            }
          }
        }
      );
      this.adapter.connect("state-changed", (_adapter, state) => {
        this.playing = state === GstPlay.PlayState.PLAYING;
        if (this.playing && changeWallpaper && !changeWallpaperTimerId) this.setAutoWallpaper();
        this.dbus.emit_signal(
          "isPlayingChanged",
          new GLib.Variant("(b)", [this.playing])
        );
      });
      this.adapter.connect("state-changed", (_adapter, state) => {
        if (state >= GstPlay.PlayState.PAUSED)
          this.maybeSeekRandomGst();
      });
      const file = Gio.File.new_for_path(videoPath);
      this.play.set_uri(file.get_uri());
      this.markRandomStartPending();
      this.setPlay();
      this.setAutoWallpaper();
      return widget;
    }
    getGtkStockWidget() {
      this.gstImplName = "GtkMediaFile";
      this.media = Gtk.MediaFile.new_for_filename(videoPath);
      this.media.set({ loop: true });
      this.media.connect("notify::prepared", () => {
        this.setVolume(volume);
        this.setMute(mute);
        this.maybeSeekRandomMedia();
      });
      this.media.connect("notify::playing", (media) => {
        this.playing = media.get_playing();
        if (this.playing && changeWallpaper && !changeWallpaperTimerId) this.setAutoWallpaper();
        this.dbus.emit_signal(
          "isPlayingChanged",
          new GLib.Variant("(b)", [this.playing])
        );
      });
      this.sharedPaintable = this.media;
      const widget = this.getWidgetFromSharedPaintable();
      this.markRandomStartPending();
      this.setPlay();
      this.setAutoWallpaper();
      return widget;
    }
    exportDbus() {
      const dbusXml = `
            <node>
                <interface name="${APPLICATION_ID}">
                    <method name="setPlay"/>
                    <method name="setPause"/>
                    <property name="isPlaying" type="b" access="read"/>
                    <signal name="isPlayingChanged">
                        <arg name="isPlaying" type="b"/>
                    </signal>
                </interface>
            </node>`;
      this.dbus = Gio.DBusExportedObject.wrapJSObject(dbusXml, this);
      this.dbus.export(Gio.DBus.session, RENDERER_OBJECT_PATH);
    }
    setVolume(_volume) {
      const player = this.play ?? this.media;
      if (!player)
        return;
      if (this.play) {
        if (haveGstAudio) {
          _volume = GstAudio.StreamVolume.convert_volume(
            GstAudio.StreamVolumeFormat.CUBIC,
            GstAudio.StreamVolumeFormat.LINEAR,
            _volume
          );
        } else {
          _volume = Math.pow(_volume, 3);
        }
      }
      if (player.volume === _volume)
        player.volume = null;
      player.volume = _volume;
    }
    setMute(_mute) {
      if (this.play) {
        if (this.play.mute === _mute)
          this.play.mute = !_mute;
        this.play.mute = _mute;
      } else if (this.media) {
        if (this.media.muted === _mute)
          this.media.muted = !_mute;
        this.media.muted = _mute;
      }
    }
    setFilePath(_videoPath) {
      const file = Gio.File.new_for_path(_videoPath);
      if (this.play) {
        this.play.set_uri(file.get_uri());
      } else if (this.media) {
        this.media.stream_unprepared();
        this.media.file = file;
      }
      this.markRandomStartPending();
      this.setPlay();
    }
    setPlay() {
      if (this.play)
        this.play.play();
      else if (this.media)
        this.media.play();
    }
    setPause() {
      if (this.play)
        this.play.pause();
      else if (this.media)
        this.media.pause();
    }
    handleGstWarning() {
      // Depois de suspender/retomar, o relógio do GStreamer pode ficar
      // defasado ("problema no temporizador"). Na primeira falha, reposiciona
      // o vídeo; se repetir em seguida, encerra para a extensão subir uma
      // instância nova (o renderer é single-instance).
      const now = Date.now();
      this.gstWarningTimes = (this.gstWarningTimes || []).filter((t) => now - t < 15000);
      this.gstWarningTimes.push(now);
      if (this.gstWarningTimes.length >= 2) {
        console.warn("Falhas repetidas do GStreamer; encerrando para reiniciar o renderer.");
        this.stopPlayback();
        GLib.idle_add(GLib.PRIORITY_DEFAULT, () => {
          this.quit();
          return GLib.SOURCE_REMOVE;
        });
        return;
      }
      if (this.play && this.playing) {
        try {
          this.play.seek(0);
        } catch (e) {
          console.warn(e);
        }
      }
    }
    stopPlayback() {
      // Para o pipeline na thread principal antes do processo sair. Deixar o
      // GstPlay/gtk4paintablesink ser finalizado no teardown do GApplication
      // faz o gst-plugin-gtk4 abortar com SIGABRT ("Value accessed from
      // different thread than where it was created").
      if (this.playbackStopped)
        return;
      this.playbackStopped = true;
      if (this.play) {
        try {
          this.play.pause();
        } catch (e) {
          console.warn(e);
        }
        try {
          this.play.stop();
        } catch (e) {
          console.warn(e);
        }
      }
      this.play = null;
      this.adapter = null;
      if (this.media) {
        try {
          this.media.pause();
        } catch (e) {
          console.warn(e);
        }
        this.media = null;
      }
    }
    setAutoWallpaper() {
      if (changeWallpaperTimerId) {
        GLib.source_remove(changeWallpaperTimerId);
        changeWallpaperTimerId = null;
      }
      const cache = GLib.build_filenamev([GLib.get_user_cache_dir(), "vesper-studio"]);
      const stamp = `${cache}/next-video.json`;
      if (!changeWallpaper || !changeWallpaperDirectoryPath) {
        if (GLib.file_test(stamp, GLib.FileTest.EXISTS)) GLib.unlink(stamp);
        return;
      }
      const interval = changeWallpaperInterval * 60000;
      const key = JSON.stringify([changeWallpaperDirectoryPath, interval]);
      let due = Date.now() + interval;
      try {
        if (GLib.file_test(stamp, GLib.FileTest.EXISTS)) {
          const saved = JSON.parse(new TextDecoder().decode(GLib.file_get_contents(stamp)[1]));
          if (saved.key === key && Number.isFinite(saved.due)) due = Math.min(saved.due, due);
        }
      } catch (error) { console.warn(error); }
      const save = () => {
        try {
          GLib.mkdir_with_parents(cache, 0o700);
          GLib.file_set_contents(stamp, JSON.stringify({key, due}));
        } catch (error) { console.warn(error); }
      };
      const schedule = () => {
        const seconds = Math.max(1, Math.ceil((due - Date.now()) / 1000));
        changeWallpaperTimerId = GLib.timeout_add_seconds(GLib.PRIORITY_DEFAULT, seconds, () => {
          changeWallpaperTimerId = null;
          if (Date.now() >= due) {
            // An expired interval stays pending until playback resumes.
            if (!this.playing) return GLib.SOURCE_REMOVE;
            due = Date.now() + interval;
            save();
            try { this.advanceWallpaper(); } catch (error) { console.warn(error); }
          }
          schedule();
          return GLib.SOURCE_REMOVE;
        });
      };
      save();
      schedule();
    }
    advanceWallpaper() {
      const dir = Gio.File.new_for_path(changeWallpaperDirectoryPath);
      const children = dir.enumerate_children("standard::name,standard::type,standard::size",
        Gio.FileQueryInfoFlags.NOFOLLOW_SYMLINKS, null);
      const paths = [];
      try {
        let info;
        while ((info = children.next_file(null))) {
          const name = info.get_name();
          if (info.get_file_type() === Gio.FileType.REGULAR && info.get_size() > 0 &&
              !name.startsWith(".") && !name.includes(".tmp.") && /\.(mp4|mkv|webm|m4v|gif)$/i.test(name))
            paths.push(dir.get_child(name).get_path());
        }
      } finally { children.close(null); }
      if (!paths.length) return;
      const current = extSettings.get_string("video-path");
      const index = paths.sort().indexOf(current);
      let next = paths[(index + 1) % paths.length];
      if (changeWallpaperMode === 1) next = paths[index <= 0 ? paths.length - 1 : index - 1];
      if (changeWallpaperMode === 2) {
        const others = paths.filter(path => path !== current);
        next = others[Math.floor(Math.random() * others.length)];
      }
      if (next && next !== current) extSettings.set_string("video-path", next);
    }
    get isPlaying() {
      return this.playing;
    }
    markRandomStartPending() {
      this.randomStartPending = true;
    }
    maybeSeekRandomGst() {
      if (!this.play || !randomStartPosition || !this.randomStartPending)
        return;
      const duration = Number(this.play.get_duration());
      if (!duration || duration <= 0) {
        this.randomStartPending = false;
        return;
      }
      const maxPosition = Math.max(duration - Number(Gst.SECOND ?? 1e9), 0);
      const position = Math.floor(Math.random() * (maxPosition + 1));
      this.play.seek(position);
      this.randomStartPending = false;
    }
    maybeSeekRandomMedia() {
      if (!this.media || !randomStartPosition || !this.randomStartPending)
        return;
      const duration = this.media.get_duration();
      if (!duration || duration <= 0) {
        this.randomStartPending = false;
        return;
      }
      const maxPosition = Math.max(duration - GLib.USEC_PER_SEC, 0);
      const position = Math.floor(Math.random() * (maxPosition + 1));
      this.media.seek(position);
      this.randomStartPending = false;
    }
  }
);
Gst.init([]);
var renderer = new HanabiRenderer();
renderer.run(ARGV);
