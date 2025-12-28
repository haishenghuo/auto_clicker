#--- START OF FILE gui/main_window.py ---
import sys
import time
import mss
import json
from dataclasses import asdict
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QPushButton, QTabWidget, QTextEdit, QGroupBox, QCheckBox, 
    QSpinBox, QDoubleSpinBox, QComboBox, QTimeEdit, QInputDialog, 
    QMessageBox, QSystemTrayIcon, QMenu, QStyle, QApplication,
    QLineEdit, QGridLayout, QFileDialog
)
from PyQt6.QtCore import pyqtSignal, Qt, QTime, QEvent, QTimer, QThread
from PyQt6.QtGui import QColor, QPalette
from pynput import keyboard
import pyautogui
from core.hardware import HardwareDriver

from config.models import AppConfig
from config.settings_manager import SettingsPresetManager
from core.worker import AutomationWorkerThread, SystemMonitorThread
from core.adb_manager import AdbManager
from core.utils import get_all_windows
from gui.widgets import SnippingToolWidget, MiniOverlayWindow, CollapsibleBox
from gui.tabs.classic_tab import ClassicTab
from gui.tabs.macro_tab import MacroTab
from gui.tabs.vision_tab import VisionTab
from gui.tabs.flow_editor import FlowEditorTab
from gui.styles import ModernDarkTheme

class AdbScanThread(QThread):
    scan_finished = pyqtSignal(list)

    def __init__(self, adb_manager):
        super().__init__()
        self.adb_manager = adb_manager

    def run(self):
        devices = self.adb_manager.list_devices()
        self.scan_finished.emit(devices)

class AutoClickerApplication(QMainWindow):
    signal_hotkey_start = pyqtSignal()
    signal_hotkey_stop = pyqtSignal()
    signal_hotkey_record = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self.preset_manager = SettingsPresetManager()
        self.adb_manager = AdbManager()
        self.worker_thread = None
        self.stat_success = 0
        self.stat_fail = 0
        self.stat_cpu = 0.0
        self.stat_mem = 0.0
        self.is_dark_theme = False
        self.trigger_color_rgb = None
        self.trigger_position = None
        self.hotkey_string_start = "Key.f6"
        self.hotkey_string_stop = "Key.f7"
        self.recording_key_mode = None
        
        # Components
        self.snipping_tool = SnippingToolWidget()
        self.mini_window = MiniOverlayWindow()
        self.mini_window.signal_start_stop.connect(self.toggle_start_stop)
        self.mini_window.signal_restore.connect(self.restore_from_mini)
        
        # [修改] 延迟启动监控线程，防止 UI 初始化失败导致 crash
        self.monitor_thread = SystemMonitorThread()
        self.monitor_thread.signal_system_stats.connect(self.update_monitor_labels)
        
        self.init_ui()
        self.init_hotkeys()
        self.toggle_theme(force_light=True)
        
        # [修改] UI 准备好后再启动监控
        self.monitor_thread.start()

    def init_ui(self):
        self.setWindowTitle('🖱️ Auto Clicker Ultimate (Visual Debug Enabled)')
        self.resize(780, 1000)
        cw = QWidget(); self.setCentralWidget(cw); self.main_layout = QVBoxLayout(cw)
        
        self._init_header()
        self._init_tabs()
        self._init_global_settings()
        self._init_control_panel()
        self.init_tray()
        
        last_session = self.preset_manager.get_preset("__last_session__")
        if last_session:
            try:
                self.load_config_to_ui(last_session)
                self.text_log.append("<font color='#90CAF9'>ℹ️ 已恢复上次关闭时的状态</font>")
            except Exception as e:
                self.text_log.append(f"<font color='orange'>⚠️ 恢复状态失败: {e}</font>")

    def _init_header(self):
        top_layout = QHBoxLayout()
        title_label = QLabel("🚀 AutoClicker Ultimate")
        title_label.setObjectName("header_title")
        top_layout.addWidget(title_label)
        top_layout.addStretch()
        
        self.btn_mini = QPushButton("↘ 迷你")
        self.btn_mini.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_mini.clicked.connect(self.switch_to_mini)
        top_layout.addWidget(self.btn_mini)
        
        self.btn_theme = QPushButton("🎨")
        self.btn_theme.setFixedWidth(40)
        self.btn_theme.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_theme.clicked.connect(self.toggle_theme)
        top_layout.addWidget(self.btn_theme)
        
        self.main_layout.addLayout(top_layout)

    def _init_tabs(self):
        self.tab_widget = QTabWidget()
        self.text_log = QTextEdit()
        self.text_log.setMaximumHeight(150)
        self.text_log.setReadOnly(True)
        self.text_log.document().setMaximumBlockCount(1000)
        
        self.tab_classic = ClassicTab(self.text_log)
        self.tab_vision = VisionTab(self.text_log, self.snipping_tool)
        self.tab_macro = MacroTab(self.text_log)
        self.tab_flow = FlowEditorTab(self)
        
        self.tab_widget.addTab(self.tab_classic, "🎯 经典模式")
        self.tab_widget.addTab(self.tab_vision, "👁️ 视觉/OCR")
        self.tab_widget.addTab(self.tab_flow, "🕸️ 流程视图")
        self.tab_widget.addTab(self.tab_macro, "📼 脚本录制")
        
        self.main_layout.addWidget(self.tab_widget)

    def _init_global_settings(self):
        settings_layout = QVBoxLayout()
        row1 = QHBoxLayout()
        
        grp_target = CollapsibleBox("🎯 目标与输入")
        l_target = QVBoxLayout()
        
        l_target.addWidget(QLabel("绑定窗口:"))
        self.edit_win_title = QLineEdit()
        self.edit_win_title.setPlaceholderText("输入窗口标题(部分)...")
        l_target.addWidget(self.edit_win_title)
        
        l_target.addWidget(QLabel("输入方式:"))
        self.cb_input = QComboBox()
        self.cb_input.addItems(['win32', 'hardware', 'adb'])
        self.cb_input.currentIndexChanged.connect(self.on_input_method_changed)
        l_target.addWidget(self.cb_input)
        
        self.stack_input_settings = QVBoxLayout()
        
        self.chk_silent = QCheckBox("静默模式 (后台点击)")
        self.chk_silent.setToolTip("不激活窗口，不抢鼠标焦点")
        self.stack_input_settings.addWidget(self.chk_silent)
        
        self.cw_adb = QWidget()
        l_adb = QHBoxLayout(self.cw_adb); l_adb.setContentsMargins(0,0,0,0)
        self.cb_adb_device = QComboBox(); self.cb_adb_device.setMinimumWidth(120)
        l_adb.addWidget(self.cb_adb_device)
        btn_refresh_adb = QPushButton("🔄"); btn_refresh_adb.setFixedSize(30, 25)
        btn_refresh_adb.clicked.connect(self.refresh_adb_devices)
        l_adb.addWidget(btn_refresh_adb)
        btn_connect_adb = QPushButton("➕"); btn_connect_adb.setFixedSize(30, 25)
        btn_connect_adb.clicked.connect(self.manual_adb_connect)
        l_adb.addWidget(btn_connect_adb)
        self.stack_input_settings.addWidget(self.cw_adb)
        
        self.cw_port = QWidget()
        l_port = QHBoxLayout(self.cw_port); l_port.setContentsMargins(0,0,0,0)
        self.cb_port = QComboBox(); self.cb_port.setEditable(True)
        l_port.addWidget(self.cb_port)
        btn_scan = QPushButton("🔄"); btn_scan.setFixedSize(30, 25)
        btn_scan.clicked.connect(self.scan_ports)
        l_port.addWidget(btn_scan)
        self.stack_input_settings.addWidget(self.cw_port)
        
        l_target.addLayout(self.stack_input_settings)
        grp_target.setContentLayout(l_target)
        row1.addWidget(grp_target)
        
        grp_behavior = CollapsibleBox("🧠 行为与智能")
        l_behavior = QVBoxLayout()
        
        h_row = QHBoxLayout()
        self.chk_human = QCheckBox("拟人移动")
        self.chk_gauss = QCheckBox("正态分布")
        h_row.addWidget(self.chk_human); h_row.addWidget(self.chk_gauss)
        l_behavior.addLayout(h_row)
        
        j_row = QHBoxLayout()
        j_row.addWidget(QLabel("随机抖动:"))
        self.spin_jitter = QSpinBox(); self.spin_jitter.setSuffix(" px"); self.spin_jitter.setRange(0, 50); self.spin_jitter.setValue(3)
        j_row.addWidget(self.spin_jitter)
        l_behavior.addLayout(j_row)
        
        self.chk_perf = QCheckBox("性能模式 (0.5x降采样)")
        l_behavior.addWidget(self.chk_perf)
        
        s_row = QHBoxLayout()
        s_row.addWidget(QLabel("扫描间隔:"))
        self.spin_scan = QDoubleSpinBox(); self.spin_scan.setSuffix(" s"); self.spin_scan.setRange(0.1, 60.0); self.spin_scan.setValue(0.5)
        s_row.addWidget(self.spin_scan)
        l_behavior.addLayout(s_row)
        
        grp_behavior.setContentLayout(l_behavior)
        row1.addWidget(grp_behavior)
        
        settings_layout.addLayout(row1)
        
        row2 = QHBoxLayout()
        
        grp_limits = CollapsibleBox("⏱️ 限制与计划")
        l_limits = QGridLayout()
        
        l_limits.addWidget(QLabel("次数限制:"), 0, 0)
        self.sp_count = QSpinBox(); self.sp_count.setRange(0, 99999); self.sp_count.setSpecialValueText("无限")
        l_limits.addWidget(self.sp_count, 0, 1)
        
        self.chk_duration = QCheckBox("时长(分):")
        self.chk_duration.toggled.connect(lambda c: self.sp_duration.setEnabled(c))
        l_limits.addWidget(self.chk_duration, 1, 0)
        self.sp_duration = QDoubleSpinBox(); self.sp_duration.setRange(0, 9999); self.sp_duration.setValue(60); self.sp_duration.setEnabled(False)
        l_limits.addWidget(self.sp_duration, 1, 1)
        
        self.chk_schedule = QCheckBox("定时启动:")
        self.chk_schedule.toggled.connect(lambda c: self.edit_schedule.setEnabled(c))
        l_limits.addWidget(self.chk_schedule, 0, 2)
        self.edit_schedule = QTimeEdit(); self.edit_schedule.setTime(QTime.currentTime()); self.edit_schedule.setEnabled(False)
        l_limits.addWidget(self.edit_schedule, 0, 3)
        
        self.chk_endtime = QCheckBox("截止时间:")
        self.chk_endtime.toggled.connect(lambda c: self.edit_endtime.setEnabled(c))
        l_limits.addWidget(self.chk_endtime, 1, 2)
        self.edit_endtime = QTimeEdit(); self.edit_endtime.setTime(QTime.currentTime()); self.edit_endtime.setEnabled(False)
        l_limits.addWidget(self.edit_endtime, 1, 3)
        
        l_limits.addWidget(QLabel("完成后:"), 2, 0)
        self.combo_complete = QComboBox(); self.combo_complete.addItems(["None", "Beep", "Shutdown", "Hibernate"])
        l_limits.addWidget(self.combo_complete, 2, 1)
        
        l_limits.addWidget(QLabel("启动延时:"), 2, 2)
        self.sp_delay = QSpinBox(); self.sp_delay.setSuffix(" s"); self.sp_delay.setRange(0, 9999)
        l_limits.addWidget(self.sp_delay, 2, 3)
        
        grp_limits.setContentLayout(l_limits)
        row2.addWidget(grp_limits)
        settings_layout.addLayout(row2)
        
        row3 = QHBoxLayout()
        
        grp_trigger = CollapsibleBox("🎨 颜色触发")
        l_trigger = QHBoxLayout()
        self.chk_color = QCheckBox("启用")
        self.chk_color.toggled.connect(lambda c: [self.lbl_color.setEnabled(c), self.btn_pick_color.setEnabled(c)])
        l_trigger.addWidget(self.chk_color)
        self.lbl_color = QLabel("未设置"); self.lbl_color.setStyleSheet("color: gray; font-weight:bold")
        l_trigger.addWidget(self.lbl_color)
        self.btn_pick_color = QPushButton("取色"); self.btn_pick_color.setEnabled(False)
        self.btn_pick_color.clicked.connect(self.pick_trigger_color)
        l_trigger.addWidget(self.btn_pick_color)
        grp_trigger.setContentLayout(l_trigger)
        row3.addWidget(grp_trigger)
        
        grp_notify = CollapsibleBox("🔔 消息推送")
        l_notify = QHBoxLayout()
        self.chk_notify = QCheckBox("启用")
        l_notify.addWidget(self.chk_notify)
        self.cb_notify_type = QComboBox(); self.cb_notify_type.addItems(["ServerChan", "Discord", "Bark", "DingTalk", "Feishu", "Custom"])
        l_notify.addWidget(self.cb_notify_type)
        self.ed_notify_url = QLineEdit(); self.ed_notify_url.setPlaceholderText("Webhook URL / Key")
        l_notify.addWidget(self.ed_notify_url)
        grp_notify.setContentLayout(l_notify)
        row3.addWidget(grp_notify)
        
        settings_layout.addLayout(row3)
        self.main_layout.addLayout(settings_layout)
        
        QTimer.singleShot(100, self.scan_ports)
        
        layout_preset = QHBoxLayout()
        self.cb_presets = QComboBox()
        layout_preset.addWidget(self.cb_presets, 1)
        
        btn_save = QPushButton("💾 保存预设")
        btn_save.setToolTip("保存到预设列表 (presets.json)")
        btn_save.clicked.connect(self.save_preset)
        layout_preset.addWidget(btn_save)
        
        btn_export = QPushButton("📤 导出文件")
        btn_export.setToolTip("导出为独立的 .json 文件 (可被子程序调用)")
        btn_export.clicked.connect(self.export_subroutine_file)
        layout_preset.addWidget(btn_export)
        
        btn_load = QPushButton("📂 读取预设")
        btn_load.clicked.connect(self.load_preset)
        layout_preset.addWidget(btn_load)
        
        btn_del = QPushButton("🗑️ 删除")
        btn_del.setStyleSheet("color: #FF5252; border-color: #FF5252;")
        btn_del.clicked.connect(self.delete_preset)
        layout_preset.addWidget(btn_del)
        
        self.main_layout.addLayout(layout_preset)

        self.refresh_presets()
        self.main_layout.addWidget(self.text_log)
        
        self.lbl_stats = QLabel("统计: 成功 0 | 失败 0  ||  系统监视: 初始化...")
        self.lbl_stats.setStyleSheet("background: #1E1E1E; color: #00E676; padding: 8px; border-radius: 4px; font-weight: bold; border: 1px solid #333333;")
        self.main_layout.addWidget(self.lbl_stats)

    def _init_control_panel(self):
        grp_ctrl = QGroupBox("🎮 控制中心")
        layout_ctrl = QVBoxLayout()
        
        layout_hk = QHBoxLayout()
        layout_hk.addWidget(QLabel("启动热键:"))
        self.btn_hk_start = QPushButton(self.format_key_string(self.hotkey_string_start))
        self.btn_hk_start.clicked.connect(lambda: self.start_key_recording('start'))
        layout_hk.addWidget(self.btn_hk_start)
        
        layout_hk.addWidget(QLabel("停止热键:"))
        self.btn_hk_stop = QPushButton(self.format_key_string(self.hotkey_string_stop))
        self.btn_hk_stop.clicked.connect(lambda: self.start_key_recording('stop'))
        layout_hk.addWidget(self.btn_hk_stop)
        layout_ctrl.addLayout(layout_hk)
        
        layout_btns = QHBoxLayout()
        self.btn_start = QPushButton("▶ 开始运行")
        self.btn_start.setObjectName("btn_start") 
        self.btn_start.clicked.connect(self.start_run)
        self.btn_start.setCursor(Qt.CursorShape.PointingHandCursor)
        
        self.btn_stop = QPushButton("⏹ 停止运行")
        self.btn_stop.setObjectName("btn_stop") 
        self.btn_stop.clicked.connect(self.stop_run)
        self.btn_stop.setEnabled(False)
        self.btn_stop.setCursor(Qt.CursorShape.PointingHandCursor)
        
        layout_btns.addWidget(self.btn_start)
        layout_btns.addWidget(self.btn_stop)
        layout_ctrl.addLayout(layout_btns)
        
        grp_ctrl.setLayout(layout_ctrl)
        self.main_layout.addWidget(grp_ctrl)

    def update_worker_stats(self, s, f): self.stat_success = s; self.stat_fail = f; self.refresh_status_bar()
    def update_monitor_labels(self, cpu, mem): self.stat_cpu = cpu; self.stat_mem = mem; self.refresh_status_bar()
    def refresh_status_bar(self): self.lbl_stats.setText(f"统计: 成功 {self.stat_success} | 失败 {self.stat_fail}  ||  CPU: {self.stat_cpu:.1f}% | MEM: {self.stat_mem:.1f}%")

    def toggle_theme(self, force_dark=False, force_light=False):
        if force_light:
            self.is_dark_theme = False
        elif force_dark:
            self.is_dark_theme = True
        else:
            self.is_dark_theme = not self.is_dark_theme
            
        app = QApplication.instance()
        if self.is_dark_theme: app.setStyleSheet(ModernDarkTheme.STYLESHEET)
        else: app.setStyleSheet(""); app.setStyle("Fusion")

    def pick_trigger_color(self):
        self.text_log.append("<font color='#FFD700'>⚠️ 请在3秒内移动鼠标到目标颜色位置...</font>")
        self.btn_pick_color.setEnabled(False)
        QTimer.singleShot(3000, self._perform_color_pick)

    def _perform_color_pick(self):
        try:
            x, y = pyautogui.position()
            with mss.mss() as sct:
                monitor = {'top': y, 'left': x, 'width': 1, 'height': 1}; img = sct.grab(monitor); pix = img.pixel(0, 0)
                self.trigger_color_rgb = pix; self.trigger_position = (x, y)
                self.lbl_color.setText(f"RGB:{pix}"); self.lbl_color.setStyleSheet(f"color:rgb{pix}; font-weight:bold")
                self.text_log.append(f"<font color='#00E676'>✅ 颜色锁定: {pix} 坐标: {x},{y}</font>")
        except Exception as e: 
            self.text_log.append(f"<font color='red'>❌ 取色失败: {e}</font>")
        finally:
            self.btn_pick_color.setEnabled(True)

    def init_hotkeys(self):
        self.signal_hotkey_start.connect(self.start_run); self.signal_hotkey_stop.connect(self.stop_run); self.signal_hotkey_record.connect(self.finish_key_recording)
        def on_press(k):
            ks = str(k).replace("'", "")
            if self.recording_key_mode: self.signal_hotkey_record.emit(ks); return
            if ks == self.hotkey_string_start and not (self.worker_thread and self.worker_thread.isRunning()): self.signal_hotkey_start.emit()
            elif ks == self.hotkey_string_stop and (self.worker_thread and self.worker_thread.isRunning()): self.signal_hotkey_stop.emit()
        self.keyboard_listener = keyboard.Listener(on_press=on_press); self.keyboard_listener.start()

    def start_key_recording(self, mode): self.recording_key_mode = mode; self.text_log.append(f"⌨️ 请按下任意键设置 {mode} 快捷键...")
    def finish_key_recording(self, key_str):
        if self.recording_key_mode == 'start': self.hotkey_string_start = key_str; self.btn_hk_start.setText(self.format_key_string(key_str))
        elif self.recording_key_mode == 'stop': self.hotkey_string_stop = key_str; self.btn_hk_stop.setText(self.format_key_string(key_str))
        self.recording_key_mode = None; self.text_log.append(f"✅ 快捷键已更新: {self.format_key_string(key_str)}")
    def format_key_string(self, k): return k.replace("Key.", "").upper()

    def collect_config(self):
        cfg = AppConfig()
        cfg.human_mode = self.chk_human.isChecked(); cfg.use_gauss = self.chk_gauss.isChecked()
        cfg.jitter = self.spin_jitter.value(); cfg.perf_mode = self.chk_perf.isChecked()
        cfg.scan_interval = self.spin_scan.value()
        cfg.color_trigger = self.chk_color.isChecked(); cfg.color_rgb = self.trigger_color_rgb; cfg.color_pos = self.trigger_position
        cfg.count = self.sp_count.value(); cfg.start_delay = self.sp_delay.value(); cfg.completion_action = self.combo_complete.currentText()
        cfg.schedule_enabled = self.chk_schedule.isChecked(); cfg.schedule_val = self.edit_schedule.time().toString("HH:mm:ss")
        cfg.duration_enabled = self.chk_duration.isChecked(); cfg.duration_limit = self.sp_duration.value()
        cfg.time_limit_enabled = self.chk_endtime.isChecked(); cfg.time_limit_val = self.edit_endtime.time().toString("HH:mm:ss")
        cfg.target_window_title = self.edit_win_title.text().strip()
        cfg.target_window_title = self.edit_win_title.text().strip()
        cfg.input_method = self.cb_input.currentText()
        cfg.win32_silent_mode = self.chk_silent.isChecked()
        cfg.adb_device_id = self.cb_adb_device.currentText()
        
        port_data = self.cb_port.currentData()
        cfg.serial_port = port_data if port_data else self.cb_port.currentText()
        cfg.notify_enabled = self.chk_notify.isChecked(); cfg.notify_type = self.cb_notify_type.currentText(); cfg.notify_url = self.ed_notify_url.text().strip()
        
        idx = self.tab_widget.currentIndex()
        if idx == 0:
            cfg.mode = 'classic'
            for k, v in self.tab_classic.get_config().items(): 
                if hasattr(cfg, k): setattr(cfg, k, v)
        elif idx == 1:
            cfg.mode = 'vision'
            v_conf = self.tab_vision.get_config()
            cfg.vision_steps = v_conf['vision_steps']; cfg.search_region = v_conf['search_region']
            cfg.debug_mode = v_conf.get('debug_mode', False)
            cfg.extra_enabled = v_conf['extra_enabled']; cfg.extra_x_start = v_conf['extra_x_start']; cfg.extra_x_end = v_conf['extra_x_end']
            cfg.extra_y_start = v_conf['extra_y_start']; cfg.extra_y_end = v_conf['extra_y_end']
            cfg.extra_interval_min = v_conf['extra_interval_min']; cfg.extra_interval_max = v_conf['extra_interval_max']
            cfg.extra_btn = v_conf['extra_btn']; cfg.extra_count = v_conf['extra_count']
            cfg.vision_stop_expr = v_conf.get('vision_stop_expr', '')
        elif idx == 2:
            cfg.mode = 'vision'
            v_conf = self.tab_vision.get_config()
            cfg.vision_steps = v_conf['vision_steps']; cfg.search_region = v_conf['search_region']
        elif idx == 3:
            cfg.mode = 'macro'; cfg.macro_data = self.tab_macro.get_config()
        return cfg

    def start_run(self):
        if self.worker_thread and self.worker_thread.isRunning(): return
        if self.chk_color.isChecked() and not self.trigger_color_rgb: QMessageBox.warning(self, "提示", "请先点击'取色'设置颜色触发点"); return
        self.stat_success = 0; self.stat_fail = 0; self.refresh_status_bar()
        cfg = self.collect_config()
        
        if cfg.input_method == 'hardware':
            if not cfg.serial_port or cfg.serial_port.strip() == '':
                QMessageBox.warning(self, "错误", "硬件模式需要设置串口！\n\n请点击 '🔄' 扫描按钮查看可用端口，\n或切换到 Win32 模式。")
                return
            from core.hardware import HardwareDriver
            ok, msg = HardwareDriver.initialize(cfg.serial_port)
            if not ok:
                reply = QMessageBox.warning(self, "硬件连接失败", f"无法连接到 {cfg.serial_port}\n\n错误: {msg}\n\n是否切换到 Win32 模式？", QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No)
                if reply == QMessageBox.StandardButton.Yes: self.text_log.append("<font color='orange'>⚠️ 已切换到 Win32 模式</font>"); return
                else: return
        
        errors = cfg.validate()
        if errors:
            QMessageBox.warning(self, "配置错误", "\n".join(errors))
            self.btn_start.setEnabled(True); self.btn_stop.setEnabled(False)
            return

        self.worker_thread = AutomationWorkerThread(cfg)
        self.worker_thread.signal_log.connect(self.text_log.append)
        self.worker_thread.signal_stats.connect(self.update_worker_stats)
        self.worker_thread.signal_finished.connect(self.stop_run)
        
        if hasattr(self.tab_vision, 'connect_worker'):
            self.tab_vision.connect_worker(self.worker_thread)

        self.worker_thread.start()
        self.btn_start.setEnabled(False); self.btn_stop.setEnabled(True)
        self.tab_widget.setEnabled(False); self.mini_window.update_status(True)

    def stop_run(self):
        if self.worker_thread: self.worker_thread.stop(); self.worker_thread.wait()
        self.btn_start.setEnabled(True); self.btn_stop.setEnabled(False)
        self.tab_widget.setEnabled(True); self.mini_window.update_status(False)

    def refresh_presets(self):
        curr = self.cb_presets.currentText(); self.preset_manager.reload(); self.cb_presets.blockSignals(True); self.cb_presets.clear(); self.cb_presets.addItem("加载预设...")
        for k in self.preset_manager.get_preset_names(): self.cb_presets.addItem(k)
        idx = self.cb_presets.findText(curr); 
        if idx >= 0: self.cb_presets.setCurrentIndex(idx)
        self.cb_presets.blockSignals(False)

    def save_preset(self):
        name, ok = QInputDialog.getText(self, "保存", "预设名称:")
        if ok and name:
            if hasattr(self.tab_vision, 'sync_ui_data'): self.tab_vision.sync_ui_data()
            cfg = self.collect_config(); self.preset_manager.add_preset(name, asdict(cfg))
            self.refresh_presets(); idx = self.cb_presets.findText(name)
            if idx >= 0: self.cb_presets.setCurrentIndex(idx)
            self.text_log.append(f"<font color='#4CAF50'>💾 预设已保存: {name}</font>")

    def export_subroutine_file(self):
        if hasattr(self.tab_vision, 'sync_ui_data'): self.tab_vision.sync_ui_data()
        file_path, _ = QFileDialog.getSaveFileName(self, "导出子程序", "", "JSON Files (*.json)")
        if not file_path: return
        cfg = self.collect_config(); data = asdict(cfg)
        try:
            with open(file_path, 'w', encoding='utf-8') as f: json.dump(data, f, indent=4, ensure_ascii=False)
            self.text_log.append(f"<font color='#4CAF50'>📤 已导出独立文件: {file_path}</font>")
        except Exception as e: self.text_log.append(f"<font color='red'>❌ 导出失败: {e}</font>")

    def load_config_to_ui(self, data):
        try:
            self.chk_human.setChecked(data.get('human_mode', False)); self.chk_gauss.setChecked(data.get('use_gauss', False))
            self.spin_jitter.setValue(data.get('jitter', 3)); self.chk_perf.setChecked(data.get('perf_mode', False))
            self.spin_scan.setValue(data.get('scan_interval', 0.5))
            self.edit_win_title.setText(data.get('target_window_title', ''))
            
            im = data.get('input_method', 'win32')
            idx = self.cb_input.findText(im)
            if idx >= 0: self.cb_input.setCurrentIndex(idx)
            
            self.chk_silent.setChecked(data.get('win32_silent_mode', False))
            self.cb_adb_device.setCurrentText(data.get('adb_device_id', ''))
            self.cb_port.setCurrentText(data.get('serial_port', 'COM1'))

            self.chk_notify.setChecked(data.get('notify_enabled', False)); self.ed_notify_url.setText(data.get('notify_url', ''))
            n_idx = self.cb_notify_type.findText(data.get('notify_type', 'ServerChan'))
            if n_idx >= 0: self.cb_notify_type.setCurrentIndex(n_idx)
            
            self.chk_color.setChecked(data.get('color_trigger', False)); rgb = data.get('color_rgb')
            if rgb: 
                self.trigger_color_rgb = tuple(rgb); self.lbl_color.setText(f"RGB:{self.trigger_color_rgb}"); self.lbl_color.setStyleSheet(f"color:rgb{self.trigger_color_rgb}; font-weight:bold")
            else:
                self.trigger_color_rgb = None; self.lbl_color.setText("未设置"); self.lbl_color.setStyleSheet("color:gray")
            self.sp_count.setValue(data.get('count', 0)); self.sp_delay.setValue(data.get('start_delay', 0))
            act_idx = self.combo_complete.findText(data.get('completion_action', 'None'))
            if act_idx >= 0: self.combo_complete.setCurrentIndex(act_idx)
            self.chk_schedule.setChecked(data.get('schedule_enabled', False))
            if data.get('schedule_val'): self.edit_schedule.setTime(QTime.fromString(data.get('schedule_val'), "HH:mm:ss"))
            self.chk_duration.setChecked(data.get('duration_enabled', False)); self.sp_duration.setValue(data.get('duration_limit', 60))
            self.chk_endtime.setChecked(data.get('time_limit_enabled', False))
            if data.get('time_limit_val'): self.edit_endtime.setTime(QTime.fromString(data.get('time_limit_val'), "HH:mm:ss"))
            
            self.tab_classic.load_config(data); self.tab_vision.load_config(data); self.tab_macro.load_config(data.get('macro_data', []))
            mode = data.get('mode', 'classic')
            if mode == 'classic': self.tab_widget.setCurrentIndex(0)
            elif mode == 'vision': self.tab_widget.setCurrentIndex(1)
            elif mode == 'macro': self.tab_widget.setCurrentIndex(3)
            
            if self.tab_widget.currentIndex() == 2: self.tab_flow.refresh_graph()
        except Exception as e: self.text_log.append(f"<font color='red'>❌ 加载失败: {e}</font>")

    def load_preset(self):
        name = self.cb_presets.currentText()
        if name == "加载预设...": return
        data = self.preset_manager.get_preset(name)
        if not data: return
        self.load_config_to_ui(data)
        self.text_log.append(f"<font color='#2196F3'>📂 已加载预设: {name}</font>")

    def on_input_method_changed(self, index):
        method = self.cb_input.currentText()
        self.chk_silent.setEnabled(method == 'win32')
        if method != 'win32': self.chk_silent.setChecked(False)
        self.cw_port.setVisible(method == 'hardware')
        self.cw_adb.setVisible(method == 'adb')
        if method == 'adb': self.refresh_adb_devices()

    def refresh_adb_devices(self):
        self.cb_adb_device.clear(); self.cb_adb_device.addItem("扫描中..."); self.cb_adb_device.setEnabled(False)
        self.adb_scan_thread = AdbScanThread(self.adb_manager)
        self.adb_scan_thread.scan_finished.connect(self.on_adb_scan_finished)
        self.adb_scan_thread.start()

    def on_adb_scan_finished(self, devices):
        self.cb_adb_device.clear(); self.cb_adb_device.setEnabled(True)
        if devices: self.cb_adb_device.addItems(devices)
        else: self.cb_adb_device.addItem("无设备")

    def manual_adb_connect(self):
        text, ok = QInputDialog.getText(self, "手动连接 ADB", "请输入设备地址 (例如 127.0.0.1:5555):")
        if ok and text:
            if self.adb_manager.connect(text.strip()):
                QMessageBox.information(self, "成功", f"已连接到 {text}"); self.refresh_adb_devices()
            else: QMessageBox.warning(self, "失败", f"无法连接到 {text}")

    def delete_preset(self):
        name = self.cb_presets.currentText()
        if name != "加载预设...": self.preset_manager.delete_preset(name); self.refresh_presets(); self.text_log.append(f"<font color='red'>🗑️ 已删除预设: {name}</font>")

    def switch_to_mini(self): self.hide(); self.mini_window.show(); self.mini_window.move(self.x()+50, self.y()+50)
    def restore_from_mini(self): self.mini_window.hide(); self.showNormal(); self.activateWindow()
    def toggle_start_stop(self): self.stop_run() if self.worker_thread and self.worker_thread.isRunning() else self.start_run()
    
    def init_tray(self):
        self.tray = QSystemTrayIcon(self); self.tray.setIcon(self.style().standardIcon(QStyle.StandardPixmap.SP_ComputerIcon))
        m = QMenu(); m.addAction("显示主界面", self.showNormal); m.addAction("退出程序", self.quit_app)
        self.tray.setContextMenu(m)
        self.tray.activated.connect(lambda r: self.showNormal() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()
    def quit_app(self):
        self.stop_run(); self.monitor_thread.stop()
        if hasattr(self, 'keyboard_listener'): self.keyboard_listener.stop()
        QApplication.quit()
    def closeEvent(self, e): self.quit_app()
    def changeEvent(self, event):
        if event.type() == QEvent.Type.WindowStateChange and (self.windowState() & Qt.WindowState.WindowMinimized):
            event.ignore(); self.hide(); self.tray.showMessage("提示", "程序已最小化到托盘后台运行...", QSystemTrayIcon.MessageIcon.Information, 1000)
        super().changeEvent(event)

    def scan_ports(self):
        from core.hardware import HardwareDriver
        import logging
        logging.info("Starting port scan...")
        try: ports_info = HardwareDriver.get_ports_info()
        except Exception as e: logging.error(f"Port scan failed: {e}"); ports_info = []
        current = self.cb_port.currentText(); self.cb_port.clear()
        
        if ports_info:
            for info in ports_info:
                display_text = f"{info['device']} - {info['description']}"
                self.cb_port.addItem(display_text, info['device'])
            
            found_current = False
            for i in range(self.cb_port.count()):
                if self.cb_port.itemData(i) == current: 
                    self.cb_port.setCurrentIndex(i); found_current = True; break
            if not found_current and self.cb_port.count() > 0: self.cb_port.setCurrentIndex(0)
            
            self.text_log.append("<font color='#4CAF50'>📡 已扫描到以下串口设备:</font>")
            for info in ports_info:
                self.text_log.append(f"  • <b>{info['device']}</b>: {info['description']}")
                if info['manufacturer'] and info['manufacturer'] != 'Unknown': self.text_log.append(f"    制造商: {info['manufacturer']}")
            logging.info(f"Port scan finished. Found {len(ports_info)} devices.")
        else:
            self.cb_port.addItem("COM1", "COM1"); self.text_log.append("<font color='orange'>⚠️ 未检测到串口设备</font>")