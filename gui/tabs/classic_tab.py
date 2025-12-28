import time
import pyautogui
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QGroupBox, QLabel, 
    QPushButton, QSpinBox, QDoubleSpinBox, QComboBox, QApplication,
    QCheckBox  # <--- 已添加 QCheckBox
)
from PyQt6.QtCore import QTimer
from gui.widgets import RegionPreviewWindow

class ClassicTab(QWidget):
    def __init__(self, main_window_logger=None):
        super().__init__()
        self.logger = main_window_logger # 用于向主窗口日志输出
        self.coordinate_pick_cycle = 0
        self.timer_mouse_track = QTimer()
        self.timer_mouse_track.timeout.connect(self.update_tracker_label)
        self.preview_window = None
        
        self.init_ui()

    def log(self, msg):
        if self.logger:
            self.logger.append(msg)

    def init_ui(self):
        layout = QVBoxLayout(self)

        # --- 坐标范围 ---
        group_pos = QGroupBox("坐标范围")
        layout_pos = QVBoxLayout()
        
        # 追踪栏
        layout_track = QHBoxLayout()
        self.lbl_tracker = QLabel("鼠标位置: 0, 0")
        self.lbl_tracker.setStyleSheet("color: #FF5722; font-weight: bold;")
        layout_track.addWidget(self.lbl_tracker)
        
        self.btn_track = QPushButton("📍 开启追踪")
        self.btn_track.clicked.connect(self.toggle_mouse_tracking)
        layout_track.addWidget(self.btn_track)
        
        btn_preview = QPushButton('预览范围')
        btn_preview.clicked.connect(self.preview_click_area)
        layout_track.addWidget(btn_preview)
        layout_pos.addLayout(layout_track)
        
        # 坐标输入
        layout_coord = QHBoxLayout()
        self.input_x_start = QSpinBox()
        self.input_x_end = QSpinBox()
        self.input_y_start = QSpinBox()
        self.input_y_end = QSpinBox()
        for s in [self.input_x_start, self.input_x_end, self.input_y_start, self.input_y_end]:
            s.setRange(-9999, 9999)
            s.setValue(200)
        self.input_x_end.setValue(500)
        self.input_y_end.setValue(500)
        
        layout_coord.addWidget(QLabel("X:"))
        layout_coord.addWidget(self.input_x_start)
        layout_coord.addWidget(self.input_x_end)
        layout_coord.addWidget(QLabel("Y:"))
        layout_coord.addWidget(self.input_y_start)
        layout_coord.addWidget(self.input_y_end)
        layout_pos.addLayout(layout_coord)
        
        self.btn_pick = QPushButton("🖱️ 拾取坐标")
        self.btn_pick.clicked.connect(self.start_coordinate_picker)
        layout_pos.addWidget(self.btn_pick)
        
        group_pos.setLayout(layout_pos)
        layout.addWidget(group_pos)

        # --- 点击间隔与方式 ---
        layout_int = QHBoxLayout()
        self.input_int_min = QDoubleSpinBox()
        self.input_int_min.setRange(0, 999999)
        self.input_int_min.setValue(0.1)
        self.input_int_max = QDoubleSpinBox()
        self.input_int_max.setRange(0, 999999)
        self.input_int_max.setValue(0.5)
        
        layout_int.addWidget(QLabel("间隔(s):"))
        layout_int.addWidget(self.input_int_min)
        layout_int.addWidget(QLabel("-"))
        layout_int.addWidget(self.input_int_max)
        
        self.combo_btn = QComboBox()
        self.combo_btn.addItems(['left', 'right', 'middle'])
        self.combo_type = QComboBox()
        self.combo_type.addItems(['Single', 'Double'])
        layout_int.addWidget(self.combo_btn)
        layout_int.addWidget(self.combo_type)
        layout.addLayout(layout_int)

        # --- 额外点击 ---
        group_extra = QGroupBox("➕ 额外点击 (经典模式)")
        layout_extra = QVBoxLayout()
        self.chk_extra = QCheckBox("启用")
        self.chk_extra.toggled.connect(self.update_ui_state)
        layout_extra.addWidget(self.chk_extra)
        
        layout_ex_coord = QHBoxLayout()
        self.input_ex_x_start = QSpinBox()
        self.input_ex_x_end = QSpinBox()
        self.input_ex_y_start = QSpinBox()
        self.input_ex_y_end = QSpinBox()
        for s in [self.input_ex_x_start, self.input_ex_x_end, self.input_ex_y_start, self.input_ex_y_end]:
            s.setRange(-9999, 9999); s.setValue(300)
            
        layout_ex_coord.addWidget(QLabel("X:"))
        layout_ex_coord.addWidget(self.input_ex_x_start)
        layout_ex_coord.addWidget(self.input_ex_x_end)
        layout_ex_coord.addWidget(QLabel("Y:"))
        layout_ex_coord.addWidget(self.input_ex_y_start)
        layout_ex_coord.addWidget(self.input_ex_y_end)
        layout_extra.addLayout(layout_ex_coord)
        
        layout_ex_set = QHBoxLayout()
        self.input_ex_int_min = QDoubleSpinBox()
        self.input_ex_int_min.setRange(0, 999999); self.input_ex_int_min.setValue(1.0)
        self.input_ex_int_max = QDoubleSpinBox()
        self.input_ex_int_max.setRange(0, 999999); self.input_ex_int_max.setValue(1.5)
        
        layout_ex_set.addWidget(QLabel("间隔:"))
        layout_ex_set.addWidget(self.input_ex_int_min)
        layout_ex_set.addWidget(QLabel("-"))
        layout_ex_set.addWidget(self.input_ex_int_max)
        
        self.combo_ex_btn = QComboBox()
        self.combo_ex_btn.addItems(['left', 'right'])
        self.combo_ex_type = QComboBox()
        self.combo_ex_type.addItems(['Single', 'Double'])
        self.spin_ex_count = QSpinBox()
        self.spin_ex_count.setValue(1); self.spin_ex_count.setPrefix("x")
        
        layout_ex_set.addWidget(self.combo_ex_btn)
        layout_ex_set.addWidget(self.combo_ex_type)
        layout_ex_set.addWidget(self.spin_ex_count)
        layout_extra.addLayout(layout_ex_set)
        
        group_extra.setLayout(layout_extra)
        layout.addWidget(group_extra)
        
        layout.addStretch()
        self.update_ui_state()

    # --- 逻辑方法 ---
    def update_ui_state(self):
        e = self.chk_extra.isChecked()
        for w in [self.input_ex_x_start, self.input_ex_x_end, self.input_ex_y_start, self.input_ex_y_end, 
                  self.input_ex_int_min, self.input_ex_int_max, self.combo_ex_btn, self.combo_ex_type, self.spin_ex_count]:
            w.setEnabled(e)

    def update_tracker_label(self):
        x, y = pyautogui.position()
        self.lbl_tracker.setText(f"鼠标位置: {x}, {y}")

    def toggle_mouse_tracking(self):
        if self.timer_mouse_track.isActive():
            self.timer_mouse_track.stop()
            self.btn_track.setText("📍 开启追踪")
            self.lbl_tracker.setText("鼠标位置: -")
        else:
            self.timer_mouse_track.start(100)
            self.btn_track.setText("⏸️ 停止追踪")

    def start_coordinate_picker(self):
        self.btn_pick.setText("3s..."); self.btn_pick.setEnabled(False)
        for i in range(3, 0, -1):
            self.btn_pick.setText(f"⏳ {i}..."); QApplication.processEvents(); time.sleep(1)
        x, y = pyautogui.position()
        if self.coordinate_pick_cycle == 0:
            self.input_x_start.setValue(x); self.input_y_start.setValue(y)
            self.log(f"📌 起点: {x}, {y}"); self.coordinate_pick_cycle = 1
        else:
            self.input_x_end.setValue(x); self.input_y_end.setValue(y)
            self.log(f"📌 终点: {x}, {y}"); self.coordinate_pick_cycle = 0
        self.btn_pick.setText("🖱️ 拾取坐标"); self.btn_pick.setEnabled(True)

    def preview_click_area(self):
        start_x = self.input_x_start.value(); start_y = self.input_y_start.value()
        w = self.input_x_end.value() - start_x; h = self.input_y_end.value() - start_y
        if w > 0 and h > 0:
            self.preview_window = RegionPreviewWindow(start_x, start_y, w, h)
        else:
            self.log("❌ 预览失败：坐标无效")

    # --- 数据接口 ---
    def get_config(self):
        """返回经典模式的配置字典"""
        return {
            'x_start': self.input_x_start.value(),
            'x_end': self.input_x_end.value(),
            'y_start': self.input_y_start.value(),
            'y_end': self.input_y_end.value(),
            'interval_min': self.input_int_min.value(),
            'interval_max': self.input_int_max.value(),
            'classic_btn': self.combo_btn.currentText(),
            'classic_clicks': 2 if self.combo_type.currentText() == 'Double' else 1,
            'extra_enabled': self.chk_extra.isChecked(),
            'extra_x_start': self.input_ex_x_start.value(),
            'extra_x_end': self.input_ex_x_end.value(),
            'extra_y_start': self.input_ex_y_start.value(),
            'extra_y_end': self.input_ex_y_end.value(),
            'extra_interval_min': self.input_ex_int_min.value(),
            'extra_interval_max': self.input_ex_int_max.value(),
            'extra_btn': self.combo_ex_btn.currentText(),
            'extra_count': self.spin_ex_count.value(),
            'extra_clicks': 2 if self.combo_ex_type.currentText() == 'Double' else 1
        }

    def load_config(self, data: dict):
        """从字典加载配置"""
        self.input_x_start.setValue(data.get('x_start', 0))
        self.input_x_end.setValue(data.get('x_end', 0))
        self.input_y_start.setValue(data.get('y_start', 0))
        self.input_y_end.setValue(data.get('y_end', 0))
        self.input_int_min.setValue(data.get('interval_min', 0.1))
        self.input_int_max.setValue(data.get('interval_max', 0.5))
        
        idx = self.combo_btn.findText(data.get('classic_btn', 'left'))
        if idx >= 0: self.combo_btn.setCurrentIndex(idx)
        
        c_clicks = data.get('classic_clicks', 1)
        self.combo_type.setCurrentIndex(1 if c_clicks == 2 else 0)

        # 额外点击
        self.chk_extra.setChecked(data.get('extra_enabled', False))
        self.input_ex_x_start.setValue(data.get('extra_x_start', 0))
        self.input_ex_x_end.setValue(data.get('extra_x_end', 0))
        self.input_ex_y_start.setValue(data.get('extra_y_start', 0))
        self.input_ex_y_end.setValue(data.get('extra_y_end', 0))
        self.input_ex_int_min.setValue(data.get('extra_interval_min', 1.0))
        self.input_ex_int_max.setValue(data.get('extra_interval_max', 1.5))
        self.spin_ex_count.setValue(data.get('extra_count', 1))
        
        idx_ex = self.combo_ex_btn.findText(data.get('extra_btn', 'left'))
        if idx_ex >= 0: self.combo_ex_btn.setCurrentIndex(idx_ex)
        self.combo_ex_type.setCurrentIndex(1 if data.get('extra_clicks', 1) == 2 else 0)