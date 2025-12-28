# gui/styles.py

class ModernDarkTheme:
    """
    现代深色主题 QSS 样式表
    """
    STYLESHEET = """
    /* ============================================================
       GLOBAL SETTINGS
       ============================================================ */
    QWidget {
        background-color: #181818; /* Deep Dark Background */
        color: #E0E0E0;            /* Primary Text */
        font-family: "Segoe UI", "Microsoft YaHei", sans-serif;
        font-size: 13px;
    }

    /* ============================================================
       GROUP BOXES
       ============================================================ */
    QGroupBox {
        background-color: #1E1E1E;
        border: 1px solid #333333;
        border-radius: 8px;
        margin-top: 24px; /* Space for title */
        padding-top: 10px;
        font-weight: bold;
    }
    QGroupBox::title {
        subcontrol-origin: margin;
        subcontrol-position: top left;
        padding: 4px 8px;
        left: 10px;
        top: 0px;
        color: #00E676; /* Neon Green Accent */
        background-color: #181818; /* Match parent bg to hide border behind text */
        border: 1px solid #333333;
        border-radius: 4px;
    }

    /* ============================================================
       BUTTONS
       ============================================================ */
    QPushButton {
        background-color: #2D2D2D;
        border: 1px solid #3E3E3E;
        border-radius: 4px;
        padding: 6px 16px;
        color: #E0E0E0;
        font-weight: 600;
    }
    QPushButton:hover {
        background-color: #383838;
        border-color: #00E676; /* Hover Accent */
        color: #FFFFFF;
    }
    QPushButton:pressed {
        background-color: #1E1E1E;
        border-color: #00B248;
    }
    QPushButton:disabled {
        background-color: #181818;
        color: #555555;
        border-color: #252525;
    }

    /* Primary Action Buttons (Start/Stop) */
    QPushButton[objectName="btn_start"] {
        background-color: #1B5E20; /* Dark Green */
        border: 1px solid #2E7D32;
        color: #E8F5E9;
        font-size: 14px;
        padding: 10px 20px;
    }
    QPushButton[objectName="btn_start"]:hover {
        background-color: #2E7D32;
        border-color: #4CAF50;
        color: #FFFFFF;
    }

    QPushButton[objectName="btn_stop"] {
        background-color: #B71C1C; /* Dark Red */
        border: 1px solid #C62828;
        color: #FFEBEE;
        font-size: 14px;
        padding: 10px 20px;
    }
    QPushButton[objectName="btn_stop"]:hover {
        background-color: #C62828;
        border-color: #EF5350;
        color: #FFFFFF;
    }

    /* Icon Buttons (Refresh, Add, etc.) */
    QPushButton[text="🔄"], QPushButton[text="➕"], QPushButton[text="🎨"], QPushButton[text="↘ 迷你"] {
        padding: 4px 8px;
        background-color: transparent;
        border: 1px solid transparent;
    }
    QPushButton[text="🔄"]:hover, QPushButton[text="➕"]:hover, QPushButton[text="🎨"]:hover, QPushButton[text="↘ 迷你"]:hover {
        background-color: #333333;
        border: 1px solid #444444;
    }

    /* ============================================================
       INPUT FIELDS
       ============================================================ */
    QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QTimeEdit {
        background-color: #252526;
        border: 1px solid #3E3E3E;
        border-radius: 4px;
        padding: 5px 8px;
        color: #E0E0E0;
        selection-background-color: #264F78;
    }
    QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QTimeEdit:focus {
        border: 1px solid #00E676; /* Focus Glow */
        background-color: #2D2D2D;
    }
    QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled, QTimeEdit:disabled {
        background-color: #181818;
        color: #555555;
        border-color: #252525;
    }

    /* SpinBox Up/Down Buttons */
    QSpinBox::up-button, QDoubleSpinBox::up-button, QTimeEdit::up-button {
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 16px;
        border-left: 1px solid #3E3E3E;
        border-bottom: 1px solid #3E3E3E;
        background-color: #2D2D2D;
        border-top-right-radius: 4px;
    }
    QSpinBox::down-button, QDoubleSpinBox::down-button, QTimeEdit::down-button {
        subcontrol-origin: border;
        subcontrol-position: bottom right;
        width: 16px;
        border-left: 1px solid #3E3E3E;
        border-top: 1px solid #3E3E3E;
        background-color: #2D2D2D;
        border-bottom-right-radius: 4px;
    }
    QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover, QTimeEdit::up-button:hover,
    QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover, QTimeEdit::down-button:hover {
        background-color: #383838;
    }
    QSpinBox::up-button:pressed, QDoubleSpinBox::up-button:pressed, QTimeEdit::up-button:pressed,
    QSpinBox::down-button:pressed, QDoubleSpinBox::down-button:pressed, QTimeEdit::down-button:pressed {
        background-color: #1E1E1E;
    }
    
    /* SpinBox Arrows (using Unicode or simple borders if images not available) */
    QSpinBox::up-arrow, QDoubleSpinBox::up-arrow, QTimeEdit::up-arrow {
        width: 0; height: 0;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-bottom: 4px solid #CCCCCC;
    }
    QSpinBox::down-arrow, QDoubleSpinBox::down-arrow, QTimeEdit::down-arrow {
        width: 0; height: 0;
        border-left: 4px solid transparent;
        border-right: 4px solid transparent;
        border-top: 4px solid #CCCCCC;
    }
    QSpinBox::up-arrow:disabled, QSpinBox::down-arrow:disabled {
        border-bottom-color: #555555;
        border-top-color: #555555;
    }

    /* Combo Box Dropdown */
    QComboBox::drop-down {
        subcontrol-origin: padding;
        subcontrol-position: top right;
        width: 20px;
        border-left-width: 0px;
    }
    QComboBox::down-arrow {
        image: none; /* Can use custom arrow image if available */
        border-left: 5px solid transparent;
        border-right: 5px solid transparent;
        border-top: 5px solid #888888;
        margin-right: 6px;
    }

    /* ============================================================
       TAB WIDGET
       ============================================================ */
    QTabWidget::pane {
        border: 1px solid #333333;
        background-color: #1E1E1E;
        border-radius: 4px;
        top: -1px;
    }
    QTabBar::tab {
        background: #181818;
        color: #888888;
        border: 1px solid transparent;
        padding: 8px 16px;
        margin-right: 4px;
        border-top-left-radius: 4px;
        border-top-right-radius: 4px;
        font-weight: 600;
    }
    QTabBar::tab:selected {
        background: #1E1E1E;
        color: #00E676; /* Active Tab Text */
        border-top: 2px solid #00E676; /* Active Indicator */
    }
    QTabBar::tab:hover {
        background: #252526;
        color: #E0E0E0;
    }

    /* ============================================================
       SCROLL BARS
       ============================================================ */
    QScrollBar:vertical {
        border: none;
        background: #181818;
        width: 8px;
        margin: 0px;
    }
    QScrollBar::handle:vertical {
        background: #424242;
        min-height: 20px;
        border-radius: 4px;
    }
    QScrollBar::handle:vertical:hover {
        background: #686868;
    }
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
        height: 0px;
    }

    /* ============================================================
       OTHER WIDGETS
       ============================================================ */
    /* Checkbox */
    QCheckBox {
        spacing: 8px;
        color: #CCCCCC;
    }
    QCheckBox::indicator {
        width: 16px;
        height: 16px;
        border: 1px solid #555555;
        border-radius: 3px;
        background: #252526;
    }
    QCheckBox::indicator:checked {
        background-color: #00E676;
        border-color: #00E676;
        /* Checkmark is usually drawn by OS/Qt, but color sets bg */
    }
    QCheckBox::indicator:hover {
        border-color: #00E676;
    }

    /* Text Edit (Logs) */
    QTextEdit {
        background-color: #0F0F0F;
        border: 1px solid #333333;
        color: #9CDCFE;
        font-family: "Consolas", "Courier New", monospace;
        border-radius: 4px;
        padding: 4px;
    }

    /* Header Label */
    QLabel#header_title {
        color: #00E676;
        font-size: 18px;
        font-weight: bold;
        letter-spacing: 1px;
    }
    """