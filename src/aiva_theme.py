# -*- coding: utf-8 -*-
"""Aiva Messenger visual system: static monochrome cosmic theme.

Mirrors the landing site palette (site/styles.css): near-black #020203,
warm white #f7f7f4, hairline translucent borders, glassy dark panels,
Unbounded display + Manrope body typography. No animations or moving
backgrounds are used in the messenger itself.
"""

from __future__ import annotations

import flet as ft

BG = "#020203"
INK = "#f7f7f4"
WHITE = "#ffffff"
FONT_DISPLAY = "Unbounded"
FONT_BODY = "Manrope"


def rgba(color: str, alpha: float) -> str:
    return ft.Colors.with_opacity(max(0.0, min(1.0, alpha)), color)


def palette(dark: bool = True) -> dict[str, str]:
    if dark:
        return {
            "bg": "#020203",
            "bg_soft": "#07070a",
            "ink": "#f7f7f4",
            "ink_strong": "#ffffff",
            "muted": rgba("#f7f7f4", 0.66),
            "soft": rgba("#f7f7f4", 0.44),
            "faint": rgba("#f7f7f4", 0.24),
            "line": rgba("#ffffff", 0.14),
            "line_strong": rgba("#ffffff", 0.34),
            "line_soft": rgba("#ffffff", 0.08),
            "panel": rgba("#0a0a0e", 0.72),
            "panel_strong": rgba("#0a0a0e", 0.94),
            "panel_soft": rgba("#ffffff", 0.045),
            "panel_hover": rgba("#ffffff", 0.08),
            "sidebar": rgba("#050507", 0.82),
            "header": rgba("#070709", 0.74),
            "composer": "#1d1d22",
            "composer_border": rgba("#ffffff", 0.08),
            "composer_button": rgba("#ffffff", 0.07),
            "composer_cursor": "#a78bfa",
            "composer_accent": "#8b6cf6",
            "composer_on_accent": "#ffffff",
            "field_bg": rgba("#ffffff", 0.045),
            "field_border": rgba("#ffffff", 0.16),
            "field_focus": rgba("#f7f7f4", 0.68),
            "own_bg": "#f7f7f4",
            "own_fg": "#020203",
            "own_muted": rgba("#020203", 0.62),
            "own_line": rgba("#020203", 0.16),
            "own_subtle": rgba("#020203", 0.07),
            "in_bg": rgba("#15151b", 0.80),
            "in_fg": "#f7f7f4",
            "in_muted": rgba("#f7f7f4", 0.58),
            "in_line": rgba("#ffffff", 0.13),
            "in_subtle": rgba("#ffffff", 0.07),
            "scrim": rgba("#000000", 0.58),
            "selected": rgba("#f7f7f4", 0.10),
            "selected_line": rgba("#f7f7f4", 0.20),
            "accent": "#f7f7f4",
            "on_accent": "#020203",
            "online": "#f7f7f4",
            "shadow": rgba("#000000", 0.42),
            "ring": rgba("#ffffff", 0.07),
            "ring_soft": rgba("#ffffff", 0.04),
        }
    return {
        "bg": "#f4f4f0",
        "bg_soft": "#fbfbf9",
        "ink": "#0a0a0c",
        "ink_strong": "#000000",
        "muted": rgba("#0a0a0c", 0.64),
        "soft": rgba("#0a0a0c", 0.44),
        "faint": rgba("#0a0a0c", 0.22),
        "line": rgba("#0a0a0c", 0.13),
        "line_strong": rgba("#0a0a0c", 0.34),
        "line_soft": rgba("#0a0a0c", 0.07),
        "panel": rgba("#ffffff", 0.80),
        "panel_strong": rgba("#ffffff", 0.97),
        "panel_soft": rgba("#0a0a0c", 0.04),
        "panel_hover": rgba("#0a0a0c", 0.065),
        "sidebar": rgba("#ffffff", 0.72),
        "header": rgba("#ffffff", 0.68),
        "composer": "#ffffff",
        "composer_border": rgba("#0a0a0c", 0.10),
        "composer_button": rgba("#0a0a0c", 0.05),
        "composer_cursor": "#7c5cff",
        "composer_accent": "#7c5cff",
        "composer_on_accent": "#ffffff",
        "field_bg": rgba("#0a0a0c", 0.035),
        "field_border": rgba("#0a0a0c", 0.15),
        "field_focus": rgba("#0a0a0c", 0.62),
        "own_bg": "#0a0a0c",
        "own_fg": "#f7f7f4",
        "own_muted": rgba("#f7f7f4", 0.62),
        "own_line": rgba("#f7f7f4", 0.16),
        "own_subtle": rgba("#f7f7f4", 0.09),
        "in_bg": rgba("#ffffff", 0.88),
        "in_fg": "#0a0a0c",
        "in_muted": rgba("#0a0a0c", 0.56),
        "in_line": rgba("#0a0a0c", 0.10),
        "in_subtle": rgba("#0a0a0c", 0.045),
        "scrim": rgba("#0a0a0c", 0.34),
        "selected": rgba("#0a0a0c", 0.07),
        "selected_line": rgba("#0a0a0c", 0.16),
        "accent": "#0a0a0c",
        "on_accent": "#f7f7f4",
        "online": "#0a0a0c",
        "shadow": rgba("#0a0a0c", 0.16),
        "ring": rgba("#0a0a0c", 0.08),
        "ring_soft": rgba("#0a0a0c", 0.045),
    }


def _light_scheme(p: dict[str, str]) -> ft.ColorScheme:
    return ft.ColorScheme(
        primary=p["ink"],
        on_primary=p["bg"],
        primary_container=p["panel_soft"],
        on_primary_container=p["ink"],
        secondary=p["ink"],
        on_secondary=p["bg"],
        secondary_container=p["panel_soft"],
        on_secondary_container=p["ink"],
        tertiary=p["ink"],
        on_tertiary=p["bg"],
        error=p["ink"],
        on_error=p["bg"],
        error_container=p["panel_soft"],
        on_error_container=p["ink"],
        surface=p["bg_soft"],
        on_surface=p["ink"],
        on_surface_variant=p["muted"],
        surface_bright=p["bg_soft"],
        surface_dim=p["bg"],
        surface_container=p["bg_soft"],
        surface_container_high=p["bg_soft"],
        surface_container_highest=p["bg_soft"],
        surface_container_low=p["bg_soft"],
        surface_container_lowest=p["bg"],
        outline=p["line_strong"],
        outline_variant=p["line"],
        shadow="#000000",
        scrim="#000000",
        inverse_surface=p["ink"],
        on_inverse_surface=p["bg"],
        inverse_primary=p["bg"],
    )


def _build_theme(dark: bool) -> ft.Theme:
    p = palette(dark)
    body_style = ft.TextStyle(font_family=FONT_BODY, color=p["ink"])
    return ft.Theme(
        font_family=FONT_BODY,
        use_material3=True,
        color_scheme=_light_scheme(p),
        scaffold_bgcolor=p["bg"],
        canvas_color=p["bg"],
        card_bgcolor=p["panel"],
        divider_color=p["line"],
        hint_color=p["soft"],
        splash_color=rgba(p["ink"], 0.08),
        highlight_color=rgba(p["ink"], 0.05),
        hover_color=rgba(p["ink"], 0.07),
        focus_color=rgba(p["ink"], 0.10),
        disabled_color=p["faint"],
        text_theme=ft.TextTheme(
            body_large=body_style,
            body_medium=body_style,
            body_small=body_style,
            title_large=ft.TextStyle(font_family=FONT_DISPLAY, color=p["ink"]),
            title_medium=ft.TextStyle(font_family=FONT_DISPLAY, color=p["ink"]),
            title_small=ft.TextStyle(font_family=FONT_DISPLAY, color=p["ink"]),
            label_large=body_style,
            label_medium=body_style,
            label_small=body_style,
        ),
        dialog_theme=ft.DialogTheme(
            bgcolor=p["panel_strong"],
            elevation=0,
            shadow_color=p["shadow"],
            shape=ft.RoundedRectangleBorder(
                radius=26,
                side=ft.BorderSide(1, p["line"]),
            ),
            title_text_style=ft.TextStyle(
                font_family=FONT_DISPLAY,
                size=19,
                weight=ft.FontWeight.W_600,
                color=p["ink"],
            ),
            content_text_style=ft.TextStyle(
                font_family=FONT_BODY,
                size=14,
                color=p["muted"],
            ),
            actions_padding=ft.Padding.only(left=20, right=20, top=4, bottom=16),
            barrier_color=p["scrim"],
        ),
        popup_menu_theme=ft.PopupMenuTheme(
            color=p["panel_strong"],
            elevation=6,
            shadow_color=p["shadow"],
            icon_color=p["ink"],
            shape=ft.RoundedRectangleBorder(
                radius=16,
                side=ft.BorderSide(1, p["line"]),
            ),
            label_text_style=ft.TextStyle(
                font_family=FONT_BODY,
                size=13,
                color=p["ink"],
            ),
        ),
        text_button_theme=ft.TextButtonTheme(
            style=ft.ButtonStyle(
                color=p["ink"],
                overlay_color=rgba(p["ink"], 0.08),
                shape=ft.RoundedRectangleBorder(radius=999),
                padding=ft.Padding.symmetric(horizontal=16, vertical=10),
                text_style=ft.TextStyle(
                    font_family=FONT_BODY,
                    size=14,
                    weight=ft.FontWeight.W_600,
                    color=p["ink"],
                ),
            )
        ),
        outlined_button_theme=ft.OutlinedButtonTheme(
            style=ft.ButtonStyle(
                color=p["ink"],
                overlay_color=rgba(p["ink"], 0.08),
                side=ft.BorderSide(1, p["line_strong"]),
                shape=ft.RoundedRectangleBorder(radius=999),
                padding=ft.Padding.symmetric(horizontal=18, vertical=10),
                text_style=ft.TextStyle(
                    font_family=FONT_BODY,
                    size=14,
                    weight=ft.FontWeight.W_600,
                    color=p["ink"],
                ),
            )
        ),
        filled_button_theme=ft.FilledButtonTheme(
            style=ft.ButtonStyle(
                color=p["on_accent"],
                bgcolor=p["accent"],
                overlay_color=rgba(p["bg"], 0.10),
                elevation=0,
                shape=ft.RoundedRectangleBorder(radius=999),
                padding=ft.Padding.symmetric(horizontal=20, vertical=12),
                text_style=ft.TextStyle(
                    font_family=FONT_BODY,
                    size=14,
                    weight=ft.FontWeight.W_700,
                    color=p["on_accent"],
                ),
            )
        ),
        icon_button_theme=ft.IconButtonTheme(
            style=ft.ButtonStyle(
                color=p["ink"],
                icon_color=p["ink"],
                overlay_color=rgba(p["ink"], 0.08),
                shape=ft.CircleBorder(),
            )
        ),
        input_decoration_theme=ft.InputDecorationTheme(
            filled=True,
            fill_color=p["field_bg"],
            content_padding=ft.Padding.symmetric(horizontal=16, vertical=14),
            hover_color=rgba(p["ink"], 0.03),
            focus_color=rgba(p["ink"], 0.04),
            icon_color=p["muted"],
            prefix_icon_color=p["muted"],
            suffix_icon_color=p["muted"],
            label_style=ft.TextStyle(font_family=FONT_BODY, size=13, color=p["muted"]),
            floating_label_style=ft.TextStyle(font_family=FONT_BODY, size=12, color=p["muted"]),
            hint_style=ft.TextStyle(font_family=FONT_BODY, size=14, color=p["soft"]),
            helper_style=ft.TextStyle(font_family=FONT_BODY, size=12, color=p["soft"]),
            error_style=ft.TextStyle(font_family=FONT_BODY, size=12, color=p["ink"]),
            border=ft.OutlineInputBorder(
                border_radius=16,
                side=ft.BorderSide(1, p["field_border"]),
            ),
        ),
        divider_theme=ft.DividerTheme(color=p["line"], thickness=1, space=16),
        snackbar_theme=ft.SnackBarTheme(
            bgcolor="#0b0b0e" if dark else "#0a0a0c",
            elevation=6,
            behavior=ft.SnackBarBehavior.FLOATING,
            shape=ft.RoundedRectangleBorder(
                radius=16,
                side=ft.BorderSide(1, rgba("#ffffff", 0.12)),
            ),
            content_text_style=ft.TextStyle(
                font_family=FONT_BODY,
                size=13,
                color="#f7f7f4",
            ),
            close_icon_color="#f7f7f4",
        ),
        progress_indicator_theme=ft.ProgressIndicatorTheme(
            color=p["ink"],
            circular_track_color=p["line"],
            linear_track_color=p["line"],
        ),
        scrollbar_theme=ft.ScrollbarTheme(
            thickness=6,
            radius=8,
            thumb_color=p["line_strong"],
            track_color=rgba(p["ink"], 0.03),
        ),
    )


def apply_cosmic_theme(page: ft.Page) -> None:
    """Register bundled fonts and monochrome light/dark Material themes."""
    try:
        page.fonts = {
            FONT_BODY: "fonts/Manrope.ttf",
            FONT_DISPLAY: "fonts/Unbounded.ttf",
        }
    except Exception:
        pass
    page.bgcolor = BG
    page.theme = _build_theme(False)
    page.dark_theme = _build_theme(True)


class CosmicBackdrop:
    """Static cosmic backdrop: base ink, two soft glows and an orbit ring."""

    def __init__(self, dark: bool = True):
        self.base = ft.Container(left=0, top=0, right=0, bottom=0)
        self.glow_top = ft.Container(left=0, top=0, right=0, bottom=0)
        self.glow_side = ft.Container(left=0, top=0, right=0, bottom=0)
        self._ring_outer = ft.Container(
            width=520,
            height=520,
            border_radius=260,
            border=ft.Border.all(1, rgba("#ffffff", 0.07)),
        )
        self._ring_inner = ft.Container(
            width=330,
            height=330,
            border_radius=165,
            border=ft.Border.all(1, rgba("#ffffff", 0.04)),
        )
        self._stars = []
        star_layout = [
            (34, 96, 2.0, 0.50),
            (126, 34, 1.5, 0.36),
            (438, 64, 2.0, 0.52),
            (512, 156, 1.5, 0.34),
            (62, 356, 1.5, 0.32),
            (452, 404, 2.0, 0.44),
            (236, 22, 1.5, 0.40),
            (330, 486, 1.5, 0.30),
        ]
        star_controls = []
        for x, y, size, alpha in star_layout:
            dot = ft.Container(
                left=x,
                top=y,
                width=size,
                height=size,
                border_radius=size,
                bgcolor=rgba("#ffffff", alpha),
            )
            self._stars.append((dot, alpha))
            star_controls.append(dot)
        self._ring_stack = ft.Stack(
            [self._ring_outer, self._ring_inner] + star_controls,
            width=520,
            height=520,
        )
        self._ring_wrap = ft.Container(
            left=0,
            right=0,
            top=-160,
            height=680,
            alignment=ft.Alignment(0, 0),
            content=self._ring_stack,
        )
        self.paint(dark)

    def paint(self, dark: bool) -> None:
        if dark:
            self.base.bgcolor = "#020203"
            self.glow_top.gradient = ft.RadialGradient(
                center=ft.Alignment(0, -0.55),
                radius=0.9,
                colors=[rgba("#ffffff", 0.11), rgba("#ffffff", 0.035), rgba("#ffffff", 0.0)],
                stops=[0.0, 0.42, 1.0],
            )
            self.glow_side.gradient = ft.RadialGradient(
                center=ft.Alignment(-0.72, 0.58),
                radius=0.85,
                colors=[rgba("#ffffff", 0.055), rgba("#ffffff", 0.015), rgba("#ffffff", 0.0)],
                stops=[0.0, 0.45, 1.0],
            )
            self._ring_outer.border = ft.Border.all(1, rgba("#ffffff", 0.07))
            self._ring_inner.border = ft.Border.all(1, rgba("#ffffff", 0.04))
            for dot, alpha in self._stars:
                dot.bgcolor = rgba("#ffffff", alpha)
        else:
            self.base.bgcolor = "#f4f4f0"
            self.glow_top.gradient = ft.RadialGradient(
                center=ft.Alignment(0, -0.55),
                radius=0.95,
                colors=[rgba("#ffffff", 1.0), rgba("#ffffff", 0.55), rgba("#ffffff", 0.0)],
                stops=[0.0, 0.42, 1.0],
            )
            self.glow_side.gradient = ft.RadialGradient(
                center=ft.Alignment(-0.72, 0.58),
                radius=0.85,
                colors=[rgba("#0a0a0c", 0.055), rgba("#0a0a0c", 0.015), rgba("#0a0a0c", 0.0)],
                stops=[0.0, 0.45, 1.0],
            )
            self._ring_outer.border = ft.Border.all(1, rgba("#0a0a0c", 0.075))
            self._ring_inner.border = ft.Border.all(1, rgba("#0a0a0c", 0.045))
            for dot, alpha in self._stars:
                dot.bgcolor = rgba("#0a0a0c", alpha * 0.45)

    def layers(self) -> list[ft.Control]:
        return [self.base, self.glow_top, self.glow_side, self._ring_wrap]


def screen_stack(dark: bool, content: ft.Control, padding: int = 20) -> tuple[ft.Stack, CosmicBackdrop]:
    """Full-screen static backdrop with centered content above it."""
    backdrop = CosmicBackdrop(dark)
    content_layer = ft.Container(
        left=0,
        top=0,
        right=0,
        bottom=0,
        alignment=ft.Alignment(0, 0),
        padding=padding,
        content=content,
    )
    return (
        ft.Stack(
            backdrop.layers() + [content_layer],
            expand=True,
            clip_behavior=ft.ClipBehavior.HARD_EDGE,
        ),
        backdrop,
    )


def brand_mark(p: dict[str, str], size: int = 52) -> ft.Container:
    return ft.Container(
        width=size,
        height=size,
        border_radius=int(size * 0.28),
        bgcolor=p["panel_soft"],
        border=ft.Border.all(1, p["line"]),
        alignment=ft.Alignment(0, 0),
        clip_behavior=ft.ClipBehavior.HARD_EDGE,
        content=ft.Image(src="icon.png", width=size, height=size, fit=ft.BoxFit.COVER),
    )


def eyebrow(text: str, p: dict[str, str], dot: bool = True) -> ft.Container:
    row = []
    if dot:
        row.append(ft.Container(width=6, height=6, border_radius=3, bgcolor=p["ink"]))
    row.append(
        ft.Text(
            text.upper(),
            size=10,
            color=p["muted"],
            weight=ft.FontWeight.W_600,
            font_family=FONT_BODY,
            style=ft.TextStyle(letter_spacing=1.5),
        )
    )
    return ft.Container(
        content=ft.Row(row, spacing=8, tight=True, vertical_alignment=ft.CrossAxisAlignment.CENTER),
        padding=ft.Padding.symmetric(horizontal=12, vertical=6),
        border=ft.Border.all(1, p["line"]),
        border_radius=999,
        bgcolor=p["panel_soft"],
    )


def display_text(
    value: str,
    p: dict[str, str],
    size: int = 24,
    weight: ft.FontWeight = ft.FontWeight.W_600,
    text_align=None,
    expand: bool = False,
) -> ft.Text:
    kwargs = {}
    if text_align is not None:
        kwargs["text_align"] = text_align
    if expand:
        kwargs["expand"] = True
    return ft.Text(
        value,
        size=size,
        weight=weight,
        font_family=FONT_DISPLAY,
        color=p["ink"],
        **kwargs,
    )


def body_text(
    value: str,
    p: dict[str, str],
    size: int = 14,
    color_key: str = "muted",
    weight: ft.FontWeight = ft.FontWeight.NORMAL,
    text_align=None,
    expand: bool = False,
    max_lines=None,
    italic: bool = False,
    no_wrap: bool = False,
) -> ft.Text:
    kwargs = {
        "font_family": FONT_BODY,
        "size": size,
        "color": p[color_key],
        "weight": weight,
        "italic": italic,
        "no_wrap": no_wrap,
    }
    if text_align is not None:
        kwargs["text_align"] = text_align
    if expand:
        kwargs["expand"] = True
    if max_lines is not None:
        kwargs["max_lines"] = max_lines
        kwargs["overflow"] = ft.TextOverflow.ELLIPSIS
    return ft.Text(value, **kwargs)


def glass_card(
    content: ft.Control,
    p: dict[str, str],
    *,
    padding=24,
    radius: int = 26,
    width=None,
    max_width=None,
    expand: bool = False,
    bgcolor: str | None = None,
    border_color: str | None = None,
    shadow: bool = True,
    alignment=None,
) -> ft.Container:
    kwargs = {
        "content": content,
        "padding": padding,
        "bgcolor": bgcolor or p["panel"],
        "border": ft.Border.all(1, border_color or p["line"]),
        "border_radius": radius,
        "clip_behavior": ft.ClipBehavior.NONE,
    }
    if width is not None:
        kwargs["width"] = width
    if max_width is not None:
        kwargs["max_width"] = max_width
    if expand:
        kwargs["expand"] = True
    if alignment is not None:
        kwargs["alignment"] = alignment
    if shadow:
        kwargs["shadow"] = ft.BoxShadow(blur_radius=42, spread_radius=0, color=p["shadow"])
    return ft.Container(**kwargs)


def field(
    p: dict[str, str],
    *,
    label: str | None = None,
    hint_text: str | None = None,
    value: str | None = None,
    password: bool = False,
    can_reveal_password: bool = False,
    width=None,
    expand: bool = False,
    text_size: int = 14,
    min_lines=None,
    max_lines=None,
    multiline: bool = False,
    content_padding=None,
    border_radius: int = 16,
    text_align=None,
    on_submit=None,
) -> ft.TextField:
    kwargs = {
        "label": label,
        "hint_text": hint_text,
        "value": value,
        "password": password,
        "can_reveal_password": can_reveal_password,
        "filled": True,
        "fill_color": p["field_bg"],
        "color": p["ink"],
        "cursor_color": p["ink"],
        "selection_color": rgba(p["ink"], 0.20),
        "text_size": text_size,
        "border_radius": border_radius,
        "border_color": p["field_border"],
        "border_width": 1,
        "focused_border_color": p["field_focus"],
        "focused_border_width": 1.4,
        "label_style": ft.TextStyle(font_family=FONT_BODY, size=13, color=p["muted"]),
        "hint_style": ft.TextStyle(font_family=FONT_BODY, size=14, color=p["soft"]),
        "text_style": ft.TextStyle(font_family=FONT_BODY, size=text_size, color=p["ink"]),
        "content_padding": content_padding
        or ft.Padding.symmetric(horizontal=16, vertical=14),
    }
    if width is not None:
        kwargs["width"] = width
    if expand:
        kwargs["expand"] = expand
    if min_lines is not None:
        kwargs["min_lines"] = min_lines
    if max_lines is not None:
        kwargs["max_lines"] = max_lines
    if multiline:
        kwargs["multiline"] = True
    if text_align is not None:
        kwargs["text_align"] = text_align
    control = ft.TextField(**kwargs)
    if on_submit is not None:
        control.on_submit = on_submit
    return control


def primary_button(
    label: str,
    p: dict[str, str],
    *,
    on_click=None,
    icon=None,
    width=None,
    height: int = 46,
    expand: bool = False,
    padding=None,
) -> ft.Button:
    kwargs = {
        "content": ft.Text(
            label,
            font_family=FONT_BODY,
            size=14,
            weight=ft.FontWeight.W_700,
            color=p["on_accent"],
        ),
        "bgcolor": p["accent"],
        "color": p["on_accent"],
        "elevation": 0,
        "height": height,
        "style": ft.ButtonStyle(
            shape=ft.StadiumBorder(),
            padding=padding or ft.Padding.symmetric(horizontal=20, vertical=12),
            overlay_color=rgba(p["bg"], 0.10),
            elevation=0,
        ),
        "on_click": on_click,
    }
    if icon is not None:
        kwargs["icon"] = icon
        kwargs["icon_color"] = p["on_accent"]
    if width is not None:
        kwargs["width"] = width
    if expand:
        kwargs["expand"] = True
    return ft.Button(**kwargs)


def ghost_button(
    label: str,
    p: dict[str, str],
    *,
    on_click=None,
    icon=None,
    width=None,
    height: int = 44,
    expand: bool = False,
    strong: bool = False,
    padding=None,
) -> ft.OutlinedButton:
    kwargs = {
        "content": ft.Text(
            label,
            font_family=FONT_BODY,
            size=14,
            weight=ft.FontWeight.W_600,
            color=p["ink"],
        ),
        "height": height,
        "style": ft.ButtonStyle(
            color=p["ink"],
            overlay_color=rgba(p["ink"], 0.08),
            side=ft.BorderSide(1, p["line_strong"] if strong else p["line"]),
            shape=ft.StadiumBorder(),
            padding=padding or ft.Padding.symmetric(horizontal=18, vertical=10),
        ),
        "on_click": on_click,
    }
    if icon is not None:
        kwargs["icon"] = icon
        kwargs["icon_color"] = p["ink"]
    if width is not None:
        kwargs["width"] = width
    if expand:
        kwargs["expand"] = True
    return ft.OutlinedButton(**kwargs)


def icon_button(
    icon,
    p: dict[str, str],
    *,
    on_click=None,
    tooltip: str | None = None,
    size: int = 38,
    icon_size: int = 19,
    color: str | None = None,
    bgcolor: str | None = None,
    border: bool = False,
    radius: int | None = None,
    action=None,
    visible: bool = True,
) -> ft.IconButton:
    shape = (
        ft.RoundedRectangleBorder(radius=radius)
        if radius is not None
        else ft.CircleBorder()
    )
    style_kwargs = {
        "shape": shape,
        "overlay_color": rgba(p["ink"], 0.09),
        "padding": ft.Padding.all(0),
    }
    if border:
        style_kwargs["side"] = ft.BorderSide(1, p["line"])
    kwargs = {
        "icon": icon,
        "icon_size": icon_size,
        "icon_color": color or p["ink"],
        "width": size,
        "height": size,
        "style": ft.ButtonStyle(**style_kwargs),
        "visible": visible,
    }
    if bgcolor is not None:
        kwargs["bgcolor"] = bgcolor
    if on_click is not None:
        kwargs["on_click"] = on_click
    if tooltip is not None:
        kwargs["tooltip"] = tooltip
    if action is not None:
        kwargs["action"] = action
    return ft.IconButton(**kwargs)


def restyle_icon_button(
    control: ft.IconButton,
    p: dict[str, str],
    *,
    color: str | None = None,
    bgcolor: str | None = None,
    border: bool = False,
    radius: int | None = None,
) -> None:
    control.icon_color = color or p["ink"]
    control.bgcolor = bgcolor
    shape = (
        ft.RoundedRectangleBorder(radius=radius)
        if radius is not None
        else ft.CircleBorder()
    )
    style_kwargs = {
        "shape": shape,
        "overlay_color": rgba(p["ink"], 0.09),
        "padding": ft.Padding.all(0),
    }
    if border:
        style_kwargs["side"] = ft.BorderSide(1, p["line"])
    control.style = ft.ButtonStyle(**style_kwargs)


def restyle_field(control: ft.TextField, p: dict[str, str], text_size: int = 14) -> None:
    control.fill_color = p["field_bg"]
    control.border_color = p["field_border"]
    control.focused_border_color = p["field_focus"]
    control.color = p["ink"]
    control.cursor_color = p["ink"]
    control.selection_color = rgba(p["ink"], 0.20)
    control.label_style = ft.TextStyle(font_family=FONT_BODY, size=13, color=p["muted"])
    control.hint_style = ft.TextStyle(font_family=FONT_BODY, size=text_size, color=p["soft"])
    control.text_style = ft.TextStyle(font_family=FONT_BODY, size=text_size, color=p["ink"])


def cosmic_dialog(
    title: str | ft.Control,
    content: ft.Control,
    p: dict[str, str],
    *,
    actions=None,
    width=None,
    inset_padding=None,
    content_padding=None,
    scrollable: bool = False,
) -> ft.AlertDialog:
    if isinstance(title, str):
        title = ft.Text(title, font_family=FONT_DISPLAY, size=19, weight=ft.FontWeight.W_600, color=p["ink"])
    if width is not None:
        # AlertDialog in Flet 1.x has no width/height; constrain its body instead.
        content = ft.Container(content=content, width=width)
    kwargs = {
        "title": title,
        "content": content,
        "actions": actions or [],
        "bgcolor": p["panel_strong"],
        "elevation": 0,
        "shape": ft.RoundedRectangleBorder(radius=26, side=ft.BorderSide(1, p["line"])),
        "title_text_style": ft.TextStyle(font_family=FONT_DISPLAY, size=19, weight=ft.FontWeight.W_600, color=p["ink"]),
        "content_text_style": ft.TextStyle(font_family=FONT_BODY, size=14, color=p["muted"]),
        "actions_padding": ft.Padding.only(left=20, right=20, top=4, bottom=16),
        "scrollable": scrollable,
    }
    if inset_padding is not None:
        kwargs["inset_padding"] = inset_padding
    if content_padding is not None:
        kwargs["content_padding"] = content_padding
    return ft.AlertDialog(**kwargs)


def divider(p: dict[str, str], padding: int = 0) -> ft.Container:
    return ft.Container(
        height=1,
        bgcolor=p["line"],
        margin=ft.Margin.symmetric(vertical=padding),
    )


def chip(
    text: str,
    p: dict[str, str],
    *,
    subtle: bool = True,
    on_click=None,
) -> ft.Container:
    return ft.Container(
        content=ft.Text(
            text,
            size=11,
            color=p["muted"] if subtle else p["ink"],
            font_family=FONT_BODY,
            weight=ft.FontWeight.W_600,
        ),
        padding=ft.Padding.symmetric(horizontal=10, vertical=4),
        border=ft.Border.all(1, p["line"]),
        border_radius=999,
        bgcolor=p["panel_soft"],
        on_click=on_click,
    )


def snack(text: str) -> ft.SnackBar:
    return ft.SnackBar(
        content=ft.Text(text, font_family=FONT_BODY, size=13, color="#f7f7f4"),
        bgcolor="#0b0b0e",
        elevation=6,
        shape=ft.RoundedRectangleBorder(radius=16, side=ft.BorderSide(1, rgba("#ffffff", 0.12))),
        behavior=ft.SnackBarBehavior.FLOATING,
    )
