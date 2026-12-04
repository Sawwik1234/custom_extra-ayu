"""Settings pages.

Every page is built from the same primitives, reads live values through
:class:`core.prefs.Prefs` and reuses the plugin callbacks. Numbers are entered as
text, so each numeric row validates and clamps on change instead of trusting the
input widget.
"""

from __future__ import annotations

import os
from typing import Any, Callable, List, Optional

import ayu_assets as assets
import ayu_colors as colors
import ayu_compat as compat
import ayu_files as files
import ayu_javabridge as javabridge
import ayu_prefs as prefs
import ayu_state as state
import ayu_theme as theme
from ayu_i18n import t
import ayu_skins as skins_registry
import ayu_themes as themes_model
import ayu_compose as compose
from ayu_bulletin import bulletin_error, dialog_choose

KIND_LABELS = (
    (prefs.KIND_GRADIENT, "kind_gradient"),
    (prefs.KIND_PARALLAX, "kind_parallax"),
    (prefs.KIND_PARTICLES, "kind_particles"),
    (prefs.KIND_VIDEO, "kind_video"),
)

PARTICLE_LABELS = (
    (prefs.PARTICLES_SNOW, "particles_snow"),
    (prefs.PARTICLES_STARS, "particles_stars"),
    (prefs.PARTICLES_BUBBLES, "particles_bubbles"),
    (prefs.PARTICLES_RAIN, "particles_rain"),
)

SKIN_MODE_LABELS = (
    (prefs.SKIN_AUTO, "skins_mode_auto"),
    (prefs.SKIN_TINT, "skins_mode_tint"),
    (prefs.SKIN_TEXTURE, "skins_mode_texture"),
)


def _index_of(options, value: str) -> int:
    for index, (key, _label) in enumerate(options):
        if key == value:
            return index
    return 0


class Pages:
    """Builds every settings page. Holds the plugin for callbacks."""

    def __init__(self, plugin: Any) -> None:
        self.plugin = plugin
        self.prefs = plugin.prefs

    def page_home(self) -> List[Any]:
        plugin = self.plugin
        skin = self.prefs.text("skin_active") or t("skins_mode_auto")
        return [
            self._switch("wallpaper_enabled", "wallpaper_enabled", plugin.on_wallpaper_changed),
            compose.action(t("menu_wallpaper"), self._kind_label(), icon="msg_photos",
                           sub_page=self.page_wallpaper),
            compose.action(t("menu_chats"), t("per_chat_count", count=plugin.wallpaper.overrides.count()),
                           icon="msg_chat", sub_page=self.page_per_chat),
            compose.action(t("header_themes"), self.prefs.text("theme_active") or t("menu_custom_colors" if self.prefs.bool("theme_custom_applied") else "theme_none"),
                           icon="msg_colors", sub_page=self.page_themes),
            compose.action(t("header_skins"), skin if self.prefs.bool("skins_enabled") else t("off"),
                           icon="msg_settings", sub_page=self.page_skins),
            compose.action(t("page_performance"), icon="msg_speed", sub_page=self.page_performance),
            compose.action(t("page_diagnostics"), icon="msg_info", sub_page=self.page_diagnostics),
        ]

    def _switch(self, key: str, label: str, apply: Callable, hint: Optional[str] = None) -> Any:
        def change(value: bool) -> None:
            self.prefs.set(key, value)
            apply()

        return compose.switch(key, t(label), self.prefs.bool(key), t(hint) if hint else None,
                              on_change=change)

    def _kind_label(self) -> str:
        kind = self.prefs.text("wallpaper_kind")
        return t(KIND_LABELS[_index_of(KIND_LABELS, kind)][1])

    def page_wallpaper(self) -> List[Any]:
        return [
            compose.action(t("wallpaper_kind"), self._kind_label(), icon="msg_play",
                           sub_page=self.page_animation),
            compose.action(t("wallpaper_source"), self._source_summary(), icon="msg_photos",
                           sub_page=self.page_source),
            compose.action(t("menu_placement"), icon="msg_chat", sub_page=self.page_placement),
            compose.action(t("header_look"), t("menu_look_hint"), icon="msg_settings",
                           sub_page=self.page_look),
        ]

    def page_animation(self) -> List[Any]:
        rows = []
        active = self.prefs.text("wallpaper_kind")
        for kind, label in KIND_LABELS:
            rows.append(compose.action(t(label), t("menu_selected") if kind == active else None,
                                       icon="msg_check" if kind == active else "msg_play",
                                       on_click=lambda _view, value=kind: self._choose_kind(value)))
        rows.append(compose.action(t("menu_particles"), icon="msg_settings", sub_page=self.page_particles))
        return rows

    def _choose_kind(self, kind: str) -> None:
        local = self.plugin.wallpaper.local_path()
        if kind == prefs.KIND_GRADIENT:
            self.plugin.select_palette(self.prefs.text("wallpaper_builtin"))
        elif ((kind == prefs.KIND_VIDEO and not (local and assets.is_video(local))) or
              (kind == prefs.KIND_PARALLAX and not (local and assets.is_image(local)))):
            self.plugin.pick_background_file()
        else:
            self.prefs.set("wallpaper_kind", kind, reload_settings=True)
            self.plugin.on_wallpaper_changed()

    def page_source(self) -> List[Any]:
        plugin = self.plugin
        rows = [
            compose.info(t("wallpaper_current"), self._source_summary()),
            compose.action(t("menu_palettes"), icon="msg_colors", sub_page=self.page_palettes),
            compose.action(t("wallpaper_pick_file"), t("wallpaper_pick_file_sub"), icon="msg_photos",
                           on_click=lambda _view: plugin.pick_background_file()),
            compose.text_input("wallpaper_url_entry", t("wallpaper_url"), self.prefs.text("wallpaper_url"),
                               t("menu_url_hint"), on_change=plugin.on_url_entered),
        ]
        path = self.prefs.text("wallpaper_file")
        if path and files.exists(path) and self.prefs.text("wallpaper_source") != prefs.SOURCE_FILE:
            rows.append(compose.action(t("menu_last_file"), os.path.basename(path), icon="msg_file",
                                       on_click=lambda _view: plugin.use_cached_background(path)))
        if self.prefs.text("wallpaper_url"):
            rows.append(compose.action(t("menu_load_url"), icon="msg_retry",
                                       on_click=lambda _view: plugin.on_url_entered(self.prefs.text("wallpaper_url"))))
        return rows

    def page_palettes(self) -> List[Any]:
        active = self.prefs.text("wallpaper_builtin") if self.prefs.text("wallpaper_source") == prefs.SOURCE_BUILTIN else None
        return [
            compose.action(t(name), t("menu_selected") if name == active else None,
                           icon="msg_check" if name == active else "msg_colors",
                           on_click=lambda _view, palette=name: self.plugin.select_palette(palette))
            for name in assets.BUILTIN_NAMES
        ]

    def page_placement(self) -> List[Any]:
        apply = self.plugin.on_wallpaper_changed
        return [
            self._switch("wallpaper_apply_chat", "wallpaper_apply_chat", apply),
            self._switch("wallpaper_apply_dialogs", "wallpaper_apply_dialogs", apply),
            self._switch("wallpaper_apply_everywhere", "wallpaper_apply_everywhere", apply,
                         "wallpaper_apply_everywhere_sub"),
        ]

    def page_look(self) -> List[Any]:
        rows = [
            self._number_row(key, t(key), t(key + "_sub"))
            for key in ("wallpaper_dim", "wallpaper_tint", "wallpaper_blur", "wallpaper_speed", "wallpaper_scale")
        ]
        for key in ("wallpaper_offset_x", "wallpaper_offset_y"):
            rows.append(self._number_row(key, t(key), None))
        rows.append(self._switch("wallpaper_fade", "wallpaper_fade", self.plugin.on_wallpaper_changed,
                                 "wallpaper_fade_sub"))
        rows.append(self._number_row("wallpaper_fade_duration", t("wallpaper_fade_duration"),
                                     t("wallpaper_fade_duration_sub")))
        return rows

    # ------------------------------------------------------------------ A2
    def page_particles(self) -> List[Any]:
        rows = [self._choice("particles_type", PARTICLE_LABELS, self.plugin.on_wallpaper_changed)]
        rows.append(self._number_row("particles_count", t("particles_count"), t("particles_count_sub")))
        rows.append(self._number_row("particles_size", t("particles_size"), None))
        rows.append(self._number_row("particles_speed", t("particles_speed"), None))
        rows.append(self._number_row("particles_alpha", t("particles_alpha"), None))
        rows.append(
            compose.text_input(
                "particles_color",
                t("particles_color"),
                self.prefs.text("particles_color"),
                t("particles_color_sub"),
                on_change=lambda value: self._set_color("particles_color", value),
            )
        )
        return rows

    # ------------------------------------------------------------------ B
    def page_themes(self) -> List[Any]:
        plugin = self.plugin
        active = self.prefs.text("theme_active")
        rows = [
            compose.action(t("menu_saved_themes"), active or t("theme_none"), icon="msg_colors",
                           sub_page=self.page_theme_library),
            compose.action(t("menu_theme_colors"), icon="msg_edit", sub_page=self.page_theme_colors),
            compose.action(t("theme_create"), icon="msg_add", on_click=lambda _view: plugin.create_theme_from_current()),
            compose.action(t("theme_import"), t("theme_import_sub"), icon="msg_file",
                           on_click=lambda _view: plugin.import_theme_archive()),
            compose.action(t("theme_reset"), icon="msg_retry", on_click=lambda _view: plugin.reset_theme()),
        ]
        return rows

    def page_theme_library(self) -> List[Any]:
        themes = themes_model.load_all()
        if not themes:
            return [compose.info(t("theme_list_empty"), t("theme_list_empty_sub"))]
        active = self.prefs.text("theme_active")
        rows = []
        for index, item in enumerate(themes):
            name = str(item["name"])
            rows.append(compose.action(name, t("menu_selected") if name == active else item.get("accent"),
                                       icon="msg_check" if name == active else "msg_colors",
                                       sub_page=lambda i=index, n=name: self.page_saved_theme(i, n)))
        return rows

    def page_saved_theme(self, index: int, name: str) -> List[Any]:
        plugin = self.plugin
        def run(action: Callable) -> None:
            items = themes_model.load_all()
            current = index if index < len(items) and items[index].get("name") == name else themes_model.find_index(items, name)
            if current >= 0:
                action(current)

        rows = [
            compose.action(t("theme_apply"), name, icon="msg_done",
                           on_click=lambda _view: run(plugin.apply_theme_by_index)),
            compose.action(t("theme_preview_header"), name, icon="msg_colors",
                           on_click=lambda _view: run(plugin.preview_theme)),
        ]
        if name == self.prefs.text("theme_active"):
            rows.append(compose.action(t("theme_delete"), name, icon="msg_delete",
                                       on_click=lambda _view: plugin.delete_theme(name)))
        return rows

    def page_theme_colors(self) -> List[Any]:
        rows = [self._color_row("theme_accent", t("theme_accent"), t("theme_accent_sub"))]
        for key in ("theme_out_bubble", "theme_in_bubble", "theme_header_color", "theme_page_color"):
            rows.append(self._color_row(key, t(key), None))
        rows.append(self._number_row("theme_bubbles_alpha", t("theme_bubbles_alpha"), None))
        rows.append(compose.action(t("theme_apply"), t("theme_apply_sub"), icon="msg_done",
                                   on_click=lambda _view: self.plugin.apply_current_theme()))
        return rows

    # ------------------------------------------------------------------ C
    def page_skins(self) -> List[Any]:
        plugin = self.plugin
        rows = [
            self._switch("skins_enabled", "skins_enabled", plugin.apply_skins, "skins_enabled_sub"),
            self._choice("skins_mode", SKIN_MODE_LABELS, plugin.apply_skins),
        ]
        folders = plugin.skins.scan()
        if folders:
            rows.append(compose.action(t("skin_active"), self.prefs.text("skin_active") or t("skin_none"),
                                       icon="msg_folder", on_click=lambda _view:
                                       dialog_choose(t("skin_active"), folders, lambda i: plugin.activate_skin(i, folders))))
        else:
            rows.append(compose.info(t("skin_state_missing"), t("skin_import_hint")))

        rows.append(
            compose.action(
                t("skin_create"),
                t("skin_import_hint"),
                icon="msg_folder",
                on_click=lambda _view: plugin.create_default_skin(),
            )
        )
        rows.append(
            compose.action(
                t("skin_import"),
                t("skin_import_sub"),
                icon="msg_file",
                on_click=lambda _view: plugin.import_skin_archive(),
            )
        )
        rows.append(
            compose.action(
                t("skin_reload"),
                None,
                icon="msg_retry",
                on_click=lambda _view: plugin.apply_skins(force_reload=True),
            )
        )
        rows.append(
            compose.info(
                t("skin_state"),
                self._skin_summary(),
                icon="msg_info",
            )
        )
        rows.append(compose.action(t("menu_skin_elements"), icon="msg_info", sub_page=self.page_skin_elements))
        return rows

    def page_skin_elements(self) -> List[Any]:
        rows = []
        for element, label in (
            (skins_registry.ELEMENT_OUT, t("skin_element_out")),
            (skins_registry.ELEMENT_IN, t("skin_element_in")),
            (skins_registry.ELEMENT_PANEL, t("skin_element_panel")),
            (skins_registry.ELEMENT_HEADER, t("skin_element_header")),
        ):
            rows.append(compose.info(label, self._element_status(element)))
        return rows

    # ------------------------------------------------------------------ D
    def page_per_chat(self) -> List[Any]:
        plugin = self.plugin
        overrides = plugin.wallpaper.overrides
        rows: List[Any] = [compose.header(t("header_per_chat"))]
        items = overrides.items()
        if not items:
            rows.append(compose.info(t("per_chat_empty"), t("menu_chat_help")))
            return rows
        kind_labels = {key: t(label) for key, label in KIND_LABELS}
        for dialog_key, data in items:
            kind = str(data.get("kind") or self.prefs.text("wallpaper_kind"))
            rows.append(compose.action(t("menu_chat", id=dialog_key), kind_labels.get(kind, kind),
                                       icon="msg_chat", on_click=lambda _view, key=dialog_key:
                                       plugin.on_wallpaper_menu_click({"dialog_id": key})))
        rows.append(compose.action(t("per_chat_reset_all"), icon="msg_delete",
                                   on_click=lambda _view: plugin.clear_all_chat_overrides()))
        return rows

    # ------------------------------------------------------------------ E
    def page_performance(self) -> List[Any]:
        plugin = self.plugin
        rows: List[Any] = [compose.header(t("header_perf_general"))]
        rows.append(
            self._switch("perf_eco", "perf_eco", plugin.apply_performance, "perf_eco_sub")
        )
        rows.append(self._number_row("perf_fps", t("perf_fps"), t("perf_fps_sub"), on_change=plugin.apply_performance))
        rows.append(self._number_row("perf_quality", t("perf_quality"), t("perf_quality_sub")))
        rows.append(
            self._switch("perf_pause_scroll", "perf_pause_scroll", plugin.apply_performance)
        )
        rows.append(
            self._switch("perf_pause_idle", "perf_pause_idle", plugin.apply_performance)
        )
        rows.append(
            self._number_row(
                "perf_idle_delay",
                t("perf_pause_idle_delay"),
                t("perf_pause_idle_delay_sub"),
                on_change=plugin.apply_performance,
            )
        )
        rows.append(
            self._switch("perf_pause_background", "perf_pause_background", plugin.apply_performance)
        )
        rows.append(
            compose.action(
                t("header_particles"),
                None,
                icon="msg_settings",
                sub_page=self.page_particles,
            )
        )
        rows.append(
            compose.info(
                t("perf_active", state=t(self._state_key())),
                None,
                icon="msg_info",
            )
        )
        return rows

    # ------------------------------------------------------------------ F
    def page_diagnostics(self) -> List[Any]:
        plugin = self.plugin
        rows: List[Any] = [compose.header(t("diag_header_env"))]
        rows.append(compose.info(t("diag_client"), plugin.client_version()))
        rows.append(compose.info(t("diag_android"), "%s (API %d)" % (plugin.android_release(), compat.android_version())))
        rows.append(compose.info(t("diag_platform"), compat.summary(), accent=compat.supported(), red=not compat.supported()))
        rows.append(compose.info(t("diag_sdk"), plugin.plugin_sdk_version()))
        rows.append(compose.divider(t("diag_headers")))
        for name, bound in sorted(javabridge.bindings().items()):
            rows.append(
                compose.info(
                    name,
                    t("diag_hook_bound") if bound else t("diag_hook_missing"),
                    accent=bound,
                    red=not bound,
                )
            )
        rows.append(compose.info(t("diag_events_seen", count=state.hook_events)))
        last_error = state.last_error or ""
        rows.append(
            compose.info(
                t("diag_last_error", error=last_error) if last_error else t("diag_no_errors"),
                None,
                red=bool(last_error),
            )
        )
        rows.append(compose.divider())
        rows.append(
            compose.switch(
                "diag_debug",
                t("diag_log_level"),
                self.prefs.bool("diag_debug"),
                t("diag_log_level_sub"),
                on_change=lambda value: plugin.set_debug(value),
            )
        )
        rows.append(
            compose.action(
                t("diag_copy_log"),
                t("diag_copy_log_sub"),
                icon="msg_copy",
                on_click=lambda _view: plugin.copy_log(),
            )
        )
        rows.append(
            compose.action(
                t("diag_reset"),
                t("diag_reset_sub"),
                icon="msg_delete",
                on_click=lambda _view: plugin.reset_everything(),
            )
        )
        return rows

    # ------------------------------------------------------------------ rows
    def _number_row(self, key: str, text: str, subtext: Optional[str],
                    on_change: Optional[Callable] = None) -> Any:
        return compose.slider(
            key,
            text,
            self.prefs.int(key),
            subtext,
            on_change=lambda value: self._set_number(key, value, on_change),
        )

    def _color_row(self, key: str, text: str, subtext: Optional[str]) -> Any:
        return compose.text_input(
            key,
            text,
            self.prefs.text(key),
            subtext,
            on_change=lambda value: self._set_color(key, value),
        )

    # ------------------------------------------------------------------ setters
    def _set_number(self, key: str, value: Any, after: Optional[Callable] = None) -> None:
        try:
            number = prefs.clamp_int(key, str(value).strip())
        except Exception:
            return
        self.prefs.set(key, number)
        if key.startswith("wallpaper_") or key.startswith("particles_"):
            self.plugin.on_wallpaper_changed()
        if after is not None:
            try:
                after()
            except Exception:
                pass

    def _set_color(self, key: str, value: Any) -> None:
        parsed = colors.parse(str(value))
        if parsed is None:
            bulletin_error(t("theme_invalid_color"))
            return
        self.prefs.set(key, colors.to_hex(parsed))
        if key.startswith("theme_"):
            self.plugin.on_theme_changed()
        else:
            self.plugin.on_wallpaper_changed()

    def _choice(self, key: str, options: tuple, apply: Callable) -> Any:
        labels = [t(label) for _, label in options]
        def choose(index: int) -> None:
            if 0 <= index < len(options):
                self.prefs.set(key, options[index][0], reload_settings=True)
                apply()

        return compose.action(t(key), labels[_index_of(options, self.prefs.text(key))], icon="msg_list",
                              on_click=lambda _view: dialog_choose(t(key), labels, choose))

    # ------------------------------------------------------------------ helpers
    def _source_summary(self) -> str:
        if self.prefs.text("wallpaper_source") == prefs.SOURCE_BUILTIN:
            return t(self.prefs.text("wallpaper_builtin"))
        service = self.plugin.wallpaper
        path = service.local_path()
        if path:
            size = files.file_size(path)
            return "%s · %.1f MB" % (service.describe_source(), size / (1024.0 * 1024.0))
        if service.last_error():
            return t("wallpaper_state_error", error=service.last_error())
        return t("wallpaper_missing")

    def _skin_summary(self) -> str:
        count = state.skin_elements
        if not count:
            return t("skin_state_missing")
        return t("skin_state_ok", count=count)

    def _element_status(self, element: str) -> str:
        skin = self.plugin.skins.current() if self.plugin.skins else None
        if skin is None:
            return t("off")
        if skin.has(element):
            return os.path.basename(skin.images.get(element, "")) or t("on")
        return t("off")

    def _state_key(self) -> str:
        if state.render_state == state.STATE_RUNNING:
            return "perf_state_running"
        if state.render_state == state.STATE_PAUSED:
            return "perf_state_paused"
        return "perf_state_off"
