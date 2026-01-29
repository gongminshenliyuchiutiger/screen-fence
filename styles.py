
MAIN_STYLE = """
QMainWindow {
    background-color: #1e1e2e;
}
QWidget#CentralWidget {
    background-color: #1e1e2e;
}
QLabel {
    color: #cdd6f4;
    font-size: 14px;
    font-family: "Microsoft JhengHei", "Segoe UI";
}
QPushButton {
    background-color: #89b4fa;
    color: #11111b;
    border-radius: 8px;
    padding: 10px;
    font-weight: bold;
    font-size: 14px;
    border: none;
}
QPushButton:hover {
    background-color: #b4befe;
}
QPushButton#AddButton {
    background-color: #a6e3a1;
}
QPushButton#AddButton:hover {
    background-color: #94e2d5;
}
QPushButton#DeleteButton {
    background-color: #f38ba8;
}
QPushButton#DeleteButton:hover {
    background-color: #eba0ac;
}
QListWidget {
    background-color: #313244;
    border-radius: 10px;
    color: #cdd6f4;
    padding: 5px;
    outline: none;
}
QListWidget::item {
    padding: 10px;
}
QListWidget::item:selected {
    background-color: #45475a;
    border-radius: 5px;
}
QLineEdit {
    background-color: #313244;
    border: 2px solid #45475a;
    border-radius: 5px;
    color: #cdd6f4;
    padding: 5px;
}
QLabel#CopyrightLabel {
    color: #9399b2;
    font-size: 12px;
}
QCheckBox {
    color: #1a1b26; /* Dark text for dialog white background */
    font-size: 14px;
}
QDialog QCheckBox {
    color: #1a1b26;
}
#CentralWidget QCheckBox {
    color: #cdd6f4; /* Light text for main app dark background */
}
QCheckBox::indicator {
    width: 18px;
    height: 18px;
}
QDialog QLabel {
    color: #1a1b26;
    font-weight: bold;
}
"""

def get_dynamic_fence_style(color="#89b4fa", opacity=0.3, font_size=14, ghost_mode=False, is_hovered=False):
    """Generates a dynamic stylesheet for a fence."""
    # Convert hex color to rgba for background
    if color.startswith('#'):
        r = int(color[1:3], 16)
        g = int(color[3:5], 16)
        b = int(color[5:7], 16)
    else:
        r, g, b = 137, 180, 250 # Default catppuccin blue
        
    bg_opacity = opacity
    border_opacity = 0.5
    title_opacity = 1.0
    
    # If in ghost mode and not hovered, make borders and title transparent
    if ghost_mode and not is_hovered:
        border_opacity = 0.0
        title_opacity = 0.0
        bg_opacity = bg_opacity * 0.5 # Dim background further
        
    style = f"""
        #FenceContainer {{
            background-color: rgba({r}, {g}, {b}, {bg_opacity});
            border: 2px solid rgba({r}, {g}, {b}, {border_opacity});
            border-top: 4px solid rgba({r}, {g}, {b}, {border_opacity});
            border-radius: 12px;
        }}
        
        #FenceTitle {{
            color: rgba(205, 214, 244, {title_opacity});
            font-size: {font_size}px;
            font-weight: bold;
            padding: 5px;
            background: transparent;
        }}
        
        QScrollArea {{
            border: none;
            background: transparent;
        }}
        
        #IconContainer {{
            background: transparent;
        }}
    """
    return style

FENCE_STYLE = """
QFrame#FenceContainer {
    background-color: rgba(69, 71, 90, 180);
    border: 2px solid #89b4fa;
    border-radius: 15px;
}
QLabel#FenceTitle {
    color: #cdd6f4;
    font-weight: bold;
    font-size: 16px;
    background: transparent;
}
QScrollArea {
    background: transparent;
    border: none;
}
QWidget#IconContainer {
    background: transparent;
}
"""

ICON_STYLE = """
QWidget#FileItem {
    background: transparent;
    border-radius: 5px;
}
QWidget#FileItem:hover {
    background-color: rgba(137, 180, 250, 50);
}
QLabel#FileName {
    color: #cdd6f4;
    font-size: 11px;
    background: transparent;
}
"""
