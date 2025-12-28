from PyQt6.QtWidgets import QWidget, QHBoxLayout, QLabel, QPushButton, QFrame, QApplication, QVBoxLayout, QSizePolicy
from PyQt6.QtCore import Qt, pyqtSignal, QPoint, QRect, QTimer
from PyQt6.QtGui import QPainter, QPen, QColor
from PIL import ImageGrab
import time
import os

class SnippingToolWidget(QWidget):
    signal_snip_finished = pyqtSignal(str)
    signal_region_selected = pyqtSignal(int, int, int, int)

    def __init__(self):
        super().__init__()
        self.mode = 'save'
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.setGeometry(0, 0, 0, 0)
        self.start_pos = QPoint()
        self.current_pos = QPoint()
        self.global_start_pos = QPoint()
        self.global_current_pos = QPoint()
        self.is_snipping = False

    def start_snip(self, mode='save'):
        self.mode = mode
        screens = QApplication.screens()
        if not screens: return
        virtual_rect = screens[0].geometry()
        for screen in screens[1:]:
            virtual_rect = virtual_rect.united(screen.geometry())
        self.setGeometry(virtual_rect)
        self.show()
        self.raise_()
        self.activateWindow()
        self.setCursor(Qt.CursorShape.CrossCursor)
        self.is_snipping = True

    def paintEvent(self, event):
        if self.is_snipping:
            painter = QPainter(self)
            painter.fillRect(self.rect(), QColor(0, 0, 0, 100))
            if self.start_pos != self.current_pos:
                pen = QPen(Qt.GlobalColor.red, 2) if self.mode == 'save' else QPen(Qt.GlobalColor.green, 2)
                painter.setPen(pen)
                painter.setBrush(Qt.BrushStyle.NoBrush)
                rect = QRect(self.start_pos, self.current_pos).normalized()
                painter.drawRect(rect)

    def mousePressEvent(self, event):
        self.start_pos = event.pos()
        self.current_pos = self.start_pos
        self.global_start_pos = event.globalPosition().toPoint()
        self.global_current_pos = self.global_start_pos
        self.update()

    def mouseMoveEvent(self, event):
        self.current_pos = event.pos()
        self.global_current_pos = event.globalPosition().toPoint()
        self.update()

    def mouseReleaseEvent(self, event):
        self.is_snipping = False
        self.close()
        self.hide()
        QApplication.processEvents()
        time.sleep(0.1)
        x1, y1 = min(self.global_start_pos.x(), self.global_current_pos.x()), min(self.global_start_pos.y(), self.global_current_pos.y())
        x2, y2 = max(self.global_start_pos.x(), self.global_current_pos.x()), max(self.global_start_pos.y(), self.global_current_pos.y())
        if x2 - x1 > 5 and y2 - y1 > 5:
            if self.mode == 'save':
                try:
                    img = ImageGrab.grab(bbox=(x1, y1, x2, y2), all_screens=True)
                    if not os.path.exists("targets"): os.makedirs("targets")
                    path = f"targets/target_{int(time.time())}.png"
                    img.save(path)
                    self.signal_snip_finished.emit(path)
                except Exception as e:
                    print(f"截图保存失败: {e}")
            else:
                self.signal_region_selected.emit(x1, y1, x2, y2)

class RegionPreviewWindow(QWidget):
    def __init__(self, x, y, w, h, duration=2000, color=QColor(255, 0, 0)):
        super().__init__()
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool | Qt.WindowType.WindowTransparentForInput)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setGeometry(x, y, w, h)
        self.color = color
        
        # Add label for coordinates
        self.label = QLabel(f"{x},{y} ({w}x{h})", self)
        self.label.setStyleSheet("color: white; background-color: rgba(0,0,0,150); padding: 2px; border-radius: 3px;")
        self.label.move(5, 5)
        
        self.show()
        if duration > 0:
            QTimer.singleShot(duration, self.close)

    def paintEvent(self, event):
        painter = QPainter(self)
        # Draw border
        pen = QPen(self.color, 3, Qt.PenStyle.SolidLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(0, 0, self.width(), self.height())
        
        # Draw semi-transparent fill
        painter.setPen(Qt.PenStyle.NoPen)
        fill_color = QColor(self.color)
        fill_color.setAlpha(30)
        painter.setBrush(fill_color)
        painter.drawRect(0, 0, self.width(), self.height())

class MiniOverlayWindow(QWidget):
    signal_restore = pyqtSignal()
    signal_start_stop = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.resize(220, 60)
        self.is_dragging = False
        self.drag_offset = QPoint()

        layout = QHBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        self.bg_frame = QFrame()
        self.bg_frame.setStyleSheet("background-color: rgba(0, 0, 0, 180); border-radius: 10px; color: white;")
        frame_layout = QHBoxLayout(self.bg_frame)

        self.status_label = QLabel("等待中...")
        self.status_label.setStyleSheet("font-weight: bold; color: #00E676;")
        frame_layout.addWidget(self.status_label)

        self.btn_action = QPushButton("开始")
        self.btn_action.setFixedSize(60, 30)
        self.btn_action.setStyleSheet("background-color: #2979FF; border: none; border-radius: 5px; font-weight: bold;")
        self.btn_action.clicked.connect(self.signal_start_stop.emit)
        frame_layout.addWidget(self.btn_action)

        self.btn_restore = QPushButton("还原")
        self.btn_restore.setFixedSize(40, 30)
        self.btn_restore.setStyleSheet("background-color: #757575; border: none; border-radius: 5px;")
        self.btn_restore.clicked.connect(self.signal_restore.emit)
        frame_layout.addWidget(self.btn_restore)
        layout.addWidget(self.bg_frame)

    def update_status(self, is_running):
        if is_running:
            self.status_label.setText("运行中...")
            self.status_label.setStyleSheet("color: #FF1744;")
            self.btn_action.setText("停止")
            self.btn_action.setStyleSheet("background-color: #FF1744; border-radius: 5px;")
        else:
            self.status_label.setText("已停止")
            self.status_label.setStyleSheet("color: #00E676;")
            self.btn_action.setText("开始")
            self.btn_action.setStyleSheet("background-color: #2979FF; border-radius: 5px;")

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.is_dragging = True
            self.drag_offset = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self.is_dragging:
            self.move(event.globalPosition().toPoint() - self.drag_offset)

    def mouseReleaseEvent(self, event):
        self.is_dragging = False

class CollapsibleBox(QWidget):
    def __init__(self, title="", parent=None):
        super().__init__(parent)
        self.toggle_button = QPushButton(title)
        self.toggle_button.setCheckable(True)
        self.toggle_button.setChecked(True) # Default expanded
        self.toggle_button.clicked.connect(self.on_pressed)
        self.toggle_button.setStyleSheet("""
            QPushButton {
                text-align: left; 
                padding: 8px; 
                border: none;
                background-color: #1E1E1E;
                color: #00E676;
                font-weight: bold;
                border-radius: 4px;
                border-left: 3px solid #00E676;
            }
            QPushButton:hover {
                background-color: #2D2D2D;
            }
            QPushButton:checked {
                background-color: #252526;
            }
        """)

        self.content_area = QWidget()
        self.content_area.setVisible(True) # Default visible
        
        self.main_layout = QVBoxLayout(self)
        self.main_layout.setSpacing(0)
        self.main_layout.setContentsMargins(0, 0, 0, 0)
        self.main_layout.addWidget(self.toggle_button)
        self.main_layout.addWidget(self.content_area)
        
        self.update_icon()

    def setContentLayout(self, layout):
        self.content_area.setLayout(layout)
        # Add some padding to content
        layout.setContentsMargins(10, 10, 10, 10)

    def on_pressed(self):
        self.content_area.setVisible(self.toggle_button.isChecked())
        self.update_icon()

    def update_icon(self):
        arrow = "▼" if self.toggle_button.isChecked() else "▶"
        title = self.toggle_button.text().split(" ", 1)[-1]
        self.toggle_button.setText(f"{arrow} {title}")