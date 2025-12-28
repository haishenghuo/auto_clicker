from PyQt6.QtWidgets import QWidget, QApplication
from PyQt6.QtCore import Qt, QTimer, QRect
from PyQt6.QtGui import QPainter, QPen, QColor

class DebugOverlay(QWidget):
    def __init__(self):
        super().__init__()
        # 设置为无边框、顶层、工具窗口、鼠标穿透
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint | 
            Qt.WindowType.WindowStaysOnTopHint | 
            Qt.WindowType.Tool |
            Qt.WindowType.WindowTransparentForInput
        )
        # 背景透明关键设置
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        
        self.rect_to_draw = None
        self.draw_color = Qt.GlobalColor.green
        
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.clear_draw)
        
        self.update_screen_geometry()

    def update_screen_geometry(self):
        """ 获取所有屏幕的组合边界，确保覆盖多显示器 """
        total_rect = QRect()
        for screen in QApplication.screens():
            total_rect = total_rect.united(screen.geometry())
        self.setGeometry(total_rect)

    def show_rect(self, x, y, w, h, color=Qt.GlobalColor.green, duration=1000):
        """ 显示矩形框 """
        self.update_screen_geometry()
        
        # 记录要绘制的矩形 (绝对坐标)
        self.rect_to_draw = QRect(x, y, w, h)
        self.draw_color = color
        
        # 强制置顶并刷新
        self.raise_()
        self.update()
        
        if not self.isVisible():
            self.show()
            
        self.timer.start(duration)

    def clear_draw(self):
        self.rect_to_draw = None
        self.update()

    def paintEvent(self, event):
        if self.rect_to_draw:
            painter = QPainter(self)
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            
            # 绘制边框
            pen = QPen(self.draw_color)
            pen.setWidth(5) # 加粗线条以便更明显
            painter.setPen(pen)
            painter.drawRect(self.rect_to_draw)