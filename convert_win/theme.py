"""Colours and the one stylesheet. No colour literal anywhere else."""
DARK = {"bg": "#1b1d22", "panel": "#252830", "border": "#343844", "text": "#e8eaf0", "muted": "#9aa1b2",
        "tile": "#2f3340", "accent": "#4c8dff", "accent_text": "#ffffff", "error": "#ff6b6b", "ok": "#4cd08a",
        "select": "#343844", "hot": "#343844",  # select: the menu selection as it was; hot: the tile's x on hover, as it was
        "fill": "#2f6fe0"}  # fill: the blue behind accent_text, 4.7:1
LIGHT = {"bg": "#f3f4f7", "panel": "#ffffff", "border": "#7b8393", "text": "#1c1f26", "muted": "#555c6b",
         "tile": "#e3e7ee", "accent": "#1b5ccc", "accent_text": "#ffffff", "error": "#b42318", "ok": "#17703f",
         "select": "#dde3ed", "hot": "#d6dce6", "fill": "#1b5ccc"}
PALETTE = dict(DARK)  # the live palette: changed in place by ui.apply_theme, so readers that keep the dict see the switch


def resolve(setting, scheme):
    """"dark" or "light" for a setting ("system", "dark", "light") and the Windows scheme. Anything but "dark" is light."""
    if setting in ("dark", "light"):
        return setting
    return "dark" if scheme == "dark" else "light"


def stylesheet(p=None, chevron="", chevron_up=""):
    """`chevron`, `chevron_up`: paths (forward slashes) of the select and spin-box arrow images; empty keeps Qt's own arrows.
    `p` defaults to the live PALETTE, read at call time."""
    p = PALETTE if p is None else p
    arrow = f"image: url({chevron}); width: 10px; height: 10px;" if chevron else ""
    arrow_up = f"image: url({chevron_up}); width: 10px; height: 10px;" if chevron_up else ""
    return f"""
    QWidget {{ background: {p['bg']}; color: {p['text']}; font-family: 'Segoe UI'; font-size: 13px; }}
    QToolTip {{ background: {p['panel']}; color: {p['text']}; border: 1px solid {p['border']}; }}
    QListWidget, QComboBox, QSpinBox, QGroupBox {{ background: {p['panel']}; border: 1px solid {p['border']};
        border-radius: 6px; padding: 4px; }}
    QListWidget#drop {{ border: 1px dashed {p['border']}; }}
    QListWidget#drop:focus {{ border: 1px solid {p['accent']}; }}
    QListWidget#drop[drag="true"] {{ border: 2px dashed {p['accent']}; }}
    QListWidget#drop QScrollBar:vertical {{ background: transparent; width: 8px; margin: 2px; }}
    QListWidget#drop QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 4px; min-height: 24px; }}
    QListWidget#drop QScrollBar::add-line:vertical, QListWidget#drop QScrollBar::sub-line:vertical {{ height: 0; }}
    QListWidget#drop QScrollBar::add-page:vertical, QListWidget#drop QScrollBar::sub-page:vertical {{ background: transparent; }}
    QLabel#update {{ color: {p['accent']}; font-size: 13px; }}
    QLabel#version {{ color: {p['muted']}; font-size: 12px; }}
    QLabel#version:focus {{ background: {p['tile']}; color: {p['text']}; border-radius: 4px; }}
    QLabel#hint {{ background: transparent; color: {p['muted']}; }}
    QComboBox, QSpinBox {{ border-radius: 8px; padding: 0 12px; min-height: 34px; }}
    QComboBox:hover, QComboBox:on, QComboBox:focus, QSpinBox:hover, QSpinBox:focus, QGroupBox:focus {{ border-color: {p['accent']}; }}
    QComboBox[empty="true"] {{ color: {p['muted']}; }}
    QComboBox::drop-down {{ border: none; width: 28px; subcontrol-origin: padding; subcontrol-position: center right; }}
    QComboBox::down-arrow {{ {arrow} }}
    QComboBox QAbstractItemView {{ background: {p['panel']}; border: 1px solid {p['border']}; border-radius: 8px;
        outline: 0; padding: 2px; selection-background-color: {p['fill']}; selection-color: {p['accent_text']}; }}
    QComboBox QAbstractItemView::item {{ min-height: 32px; padding-left: 8px; }}
    QSpinBox::up-button, QSpinBox::down-button {{ background: transparent; border: none; width: 22px; }}
    QSpinBox::up-arrow {{ {arrow_up} }}
    QSpinBox::down-arrow {{ {arrow} }}
    QGroupBox QComboBox, QGroupBox QSpinBox {{ background: {p['bg']}; }}
    QGroupBox QLabel, QGroupBox QCheckBox {{ background: transparent; }}
    QCheckBox {{ border: 1px solid transparent; border-radius: 4px; padding: 2px 0; }}
    QCheckBox:focus {{ border-color: {p['accent']}; }}
    QGroupBox {{ margin-top: 10px; padding-top: 12px; }}
    QGroupBox::title {{ subcontrol-origin: margin; left: 10px; color: {p['muted']}; }}
    QPushButton {{ background: {p['panel']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 7px 16px; }}
    QPushButton:focus {{ border-color: {p['accent']}; }}
    QPushButton:disabled {{ color: {p['muted']}; }}
    QPushButton#primary {{ background: {p['fill']}; color: {p['accent_text']}; border: 2px solid {p['fill']}; padding: 5px 14px;
        font-weight: 600; }}
    QPushButton#primary:focus {{ border-color: {p['text']}; }}
    QPushButton#primary:disabled {{ background: {p['border']}; border-color: {p['border']}; color: {p['muted']}; }}
    QMenu {{ background: {p['panel']}; border: 1px solid {p['border']}; border-radius: 6px; padding: 4px; color: {p['text']}; }}
    QMenu::item {{ background: transparent; padding: 7px 16px; }}
    QMenu::item:selected {{ background: {p['select']}; }}
    QMenu::item:disabled {{ color: {p['muted']}; }}
    QProgressBar {{ background: {p['panel']}; border: none; border-radius: 4px; height: 8px; text-align: center; }}
    QProgressBar::chunk {{ background: {p['accent']}; border-radius: 4px; }}
    QLabel#muted {{ color: {p['muted']}; }}
    QLabel#error {{ color: {p['error']}; }}
    QLabel#ok {{ color: {p['ok']}; }}
    """
