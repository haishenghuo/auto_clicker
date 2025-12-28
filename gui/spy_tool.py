import sys
import mss
import numpy as np
import cv2
import win32gui
import win32api
import win32con
import ctypes
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
    QGridLayout, QLineEdit, QApplication
)
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap, QColor, QPainter, QPen

# [修复] 将辅助类移到最上方，防止定义找不到
class QLineEdit_ReadOnly(QLineEdit):
    def __init__(self, text=""):
        super().__init__(text)
        self.setReadOnly(True)
        self.setStyleSheet("background: #2E2E2E; color: #00E676; border: 1px solid #444;")

class UISpyWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("🕵️ UI 探测器 (Spy)")
        self.resize(280, 400)
        # 保持置顶，工具窗口
        self.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.Tool)
        
        self.sct = mss.mss()
        self.frozen = False
        self.f9_pressed_last_frame = False # 用于F9防抖
        
        self.init_ui()
        
        # [核心] 使用定时器刷新 (30FPS)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_loop)
        self.timer.start(33) 
        
    def init_ui(self):
        layout = QVBoxLayout(self)
        
        # --- 1. 放大镜区域 ---
        self.lbl_zoom = QLabel()
        self.lbl_zoom.setFixedSize(140, 140)
        self.lbl_zoom.setStyleSheet("border: 2px solid #00E676; background: black;")
        self.lbl_zoom.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # 居中放置
        h_zoom = QHBoxLayout()
        h_zoom.addStretch()
        h_zoom.addWidget(self.lbl_zoom)
        h_zoom.addStretch()
        layout.addLayout(h_zoom)
        
        # --- 2. 信息显示区域 ---
        grid = QGridLayout()
        grid.setSpacing(5)
        
        self.ed_abs_pos = QLineEdit_ReadOnly()
        self.ed_rel_pos = QLineEdit_ReadOnly()
        self.ed_rgb = QLineEdit_ReadOnly()
        self.ed_hex = QLineEdit_ReadOnly()
        self.ed_hwnd = QLineEdit_ReadOnly()
        self.ed_class = QLineEdit_ReadOnly()
        self.ed_title = QLineEdit_ReadOnly()

        def add_row(r, label, widget):
            lbl = QLabel(label)
            lbl.setStyleSheet("color: #BBB; font-size: 11px;")
            grid.addWidget(lbl, r, 0)
            grid.addWidget(widget, r, 1)

        add_row(0, "屏幕坐标:", self.ed_abs_pos)
        add_row(1, "窗口坐标:", self.ed_rel_pos)
        add_row(2, "颜色 RGB:", self.ed_rgb)
        add_row(3, "颜色 HEX:", self.ed_hex)
        add_row(4, "句柄 HWND:", self.ed_hwnd)
        add_row(5, "窗口类名:", self.ed_class)
        add_row(6, "窗口标题:", self.ed_title)
        
        layout.addLayout(grid)
        
        # --- 3. 颜色预览条 ---
        self.color_preview = QLabel()
        self.color_preview.setFixedHeight(25)
        self.color_preview.setStyleSheet("background: #000; border: 1px solid gray;")
        layout.addWidget(self.color_preview)
        
        # --- 4. 控制栏 ---
        h_btn = QHBoxLayout()
        self.btn_freeze = QPushButton("❄️ 冻结 (F9)")
        self.btn_freeze.clicked.connect(self.toggle_freeze)
        h_btn.addWidget(self.btn_freeze)
        
        self.lbl_status = QLabel("运行中")
        self.lbl_status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_status.setStyleSheet("color: #00E676; font-weight: bold;")
        h_btn.addWidget(self.lbl_status)
        
        layout.addLayout(h_btn)
        
        # 说明
        tip = QLabel("提示: 鼠标指向目标，按 F9 冻结数据。\n双击输入框可全选复制。")
        tip.setWordWrap(True)
        tip.setStyleSheet("font-size: 10px; color: gray; margin-top: 5px;")
        layout.addWidget(tip)

    def toggle_freeze(self):
        self.frozen = not self.frozen
        if self.frozen:
            self.lbl_status.setText("⏸ 已冻结")
            self.lbl_status.setStyleSheet("color: #FF5252; font-weight: bold;")
            self.btn_freeze.setText("▶️ 继续 (F9)")
        else:
            self.lbl_status.setText("Running")
            self.lbl_status.setStyleSheet("color: #00E676; font-weight: bold;")
            self.btn_freeze.setText("❄️ 冻结 (F9)")

    def update_loop(self):
        # [修复] 全局按键检测 (无需焦点)
        # 检测 F9 (VK_F9 = 0x78)
        f9_down = win32api.GetAsyncKeyState(0x78) & 0x8000
        if f9_down:
            if not self.f9_pressed_last_frame: # 防抖：只在按下的一瞬间触发
                self.toggle_freeze()
                self.f9_pressed_last_frame = True
        else:
            self.f9_pressed_last_frame = False

        if self.frozen: return
        
        try:
            self._update_info_internal()
        except Exception as e:
            # 打印错误，方便调试
            print(f"Spy Tool Error: {e}")

    def _update_info_internal(self):
        # 1. 获取鼠标位置
        mx, my = win32api.GetCursorPos()

        # 2. 截图 (放大镜) - 抓取鼠标周围区域
        # 抓取范围变小一点，放大倍数变大，看像素更清楚
        grab_size = 11  # 奇数更好，中心点明确
        region = {
            "top": my - grab_size // 2, 
            "left": mx - grab_size // 2, 
            "width": grab_size, 
            "height": grab_size
        }
        
        # [修复] 边界检查，防止 mss 报错
        # 注意：多显示器下负坐标是合法的，但在某些 mss 版本可能导致 crash
        # 这里简单处理：如果截取失败，就跳过
        try:
            sct_img = self.sct.grab(region)
        except:
            return # 可能是边界溢出，暂时忽略

        img = np.array(sct_img)
        
        # 获取中心点颜色 (MSS 是 BGRA)
        # 确保索引不越界
        cy = img.shape[0] // 2
        cx = img.shape[1] // 2
        b, g, r, a = img[cy, cx]
        
        # 生成预览图 (放大)
        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGRA2RGB)
        h, w, ch = img_rgb.shape
        qt_img = QImage(img_rgb.data, w, h, ch * w, QImage.Format.Format_RGB888)
        
        # [优化] 使用 FastTransformation (邻近插值) 获得像素风效果
        pix = QPixmap.fromImage(qt_img).scaled(
            self.lbl_zoom.width(), 
            self.lbl_zoom.height(), 
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.FastTransformation 
        )
        
        # 画十字准星 (在放大后的图上画)
        painter = QPainter(pix)
        pen = QPen(QColor(255, 0, 0, 180)) # 半透明红
        pen.setWidth(1)
        painter.setPen(pen)
        
        # 画中心框
        mw = self.lbl_zoom.width()
        mh = self.lbl_zoom.height()
        pixel_w = mw / grab_size
        pixel_h = mh / grab_size
        
        # 绘制中心格子的边框
        center_rect_x = (mw - pixel_w) / 2
        center_rect_y = (mh - pixel_h) / 2
        painter.drawRect(int(center_rect_x), int(center_rect_y), int(pixel_w), int(pixel_h))
        
        # 绘制十字线
        painter.drawLine(int(mw/2), 0, int(mw/2), mh)
        painter.drawLine(0, int(mh/2), mw, int(mh/2))
        painter.end()
        
        self.lbl_zoom.setPixmap(pix)
        
        # 更新文本信息
        self.ed_abs_pos.setText(f"{mx}, {my}")
        self.ed_rgb.setText(f"{r}, {g}, {b}")
        self.ed_hex.setText(f"#{r:02X}{g:02X}{b:02X}")
        
        # 颜色反色作为文字颜色，增强对比度
        fg_color = "black" if (r*0.299 + g*0.587 + b*0.114) > 186 else "white"
        self.color_preview.setStyleSheet(f"background: rgb({r},{g},{b}); color: {fg_color}; border: 1px solid white;")
        self.color_preview.setText(f" RGB({r},{g},{b}) ")
        self.color_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        
        # 3. 获取窗口信息
        try:
            hwnd = win32gui.WindowFromPoint((mx, my))
            # 尝试获取更上层的窗口，避免获取到无用的子控件
            # 但有时候我们需要子控件，这里可以做一个权衡
            # 或者同时显示？这里先显示当前句柄
            
            self.ed_hwnd.setText(f"{hwnd} (0x{hwnd:X})")
            
            cls_name = win32gui.GetClassName(hwnd)
            self.ed_class.setText(cls_name)
            
            title = win32gui.GetWindowText(hwnd)
            self.ed_title.setText(title if title else "<无标题>")
            
            # 计算相对坐标
            client_point = win32gui.ScreenToClient(hwnd, (mx, my))
            self.ed_rel_pos.setText(f"{client_point[0]}, {client_point[1]}")
        except Exception:
            self.ed_class.setText("N/A")
            self.ed_rel_pos.setText("N/A")