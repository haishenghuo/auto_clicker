
import threading
import time
import datetime
import random
import os
import gc
import cv2
import numpy as np
import mss
import winsound
import win32api
import win32gui
from pynput import keyboard
from PyQt6.QtCore import QThread, pyqtSignal
import logging
import json

try:
    import psutil
except ImportError:
    psutil = None

from core.utils import hybrid_sleep
from core.inputs import Win32InputHelper, InputController
from core.hardware import HardwareDriver
from core.window_manager import WindowManager
from core.executors import ClassicExecutor, VisionExecutor, MacroExecutor
from core.notifier import Notifier
from config.models import AppConfig, VisionStep
from core.system_utils import KeepAwakeManager

class AutomationWorkerThread(QThread):
    signal_log = pyqtSignal(str)
    signal_stats = pyqtSignal(int, int)
    signal_finished = pyqtSignal()
    
    # [修改] 调试信号增加颜色参数: x, y, w, h, color_hex
    signal_draw_debug = pyqtSignal(int, int, int, int, str)

    def __init__(self, config: AppConfig):
        super().__init__()
        self.config = config
        self.is_running = False
        self.is_paused = False
        self.stop_event = threading.Event()
        
        self.current_count = 0
        self.success_count = 0
        self.fail_count = 0
        self.log_buffer = []
        self.last_log_time = 0
        self.stop_reason = "任务自然结束"
        self.variables = {}
        
        self.sct = None
        self.current_frame_cache = None
        self.current_gray_cache = None
        self.vision_executor = None
        self.bound_hwnd = None
        self.bound_rect = None
        self.input_controller = InputController()
        self.keyboard_controller = keyboard.Controller()
        
        self.step_last_pos = {}
        self.prev_screen_gray_thumb = None
        self.runtime_ocr_memory = ""
        
        self.hardware_validated = False
        if self.config.input_method == 'hardware':
            if not self.config.serial_port or self.config.serial_port.strip() == '':
                self.signal_log.emit("⚠️ 错误: 硬件模式需要设置串口")
                self.hardware_validated = False
            else:
                self.hardware_validated = True

        if self.config.target_window_title:
            self.bind_window(self.config.target_window_title)
        
        self.signal_log.emit(f"🔧 输入模式: {self.config.input_method.upper()}")

        self.start_timestamp = time.time()
        self.end_time_limit = None
        self.start_time_schedule = None
        self._init_timers()

    def bind_window(self, title):
        hwnd = WindowManager.find_window(title)
        if hwnd:
            self.bound_hwnd = hwnd
            self.bound_rect = WindowManager.get_window_rect(hwnd)
            self.signal_log.emit(f"🔗 已绑定后台窗口: {title} (HWND: {hwnd})")
        else:
            self.signal_log.emit(f"⚠️ 未找到窗口: {title} (将使用全屏模式)")

    def _init_timers(self):
        if self.config.time_limit_enabled and self.config.time_limit_val:
            try:
                now = datetime.datetime.now()
                t = datetime.datetime.strptime(self.config.time_limit_val, "%H:%M:%S").time()
                self.end_time_limit = now.replace(hour=t.hour, minute=t.minute, second=t.second)
                if self.end_time_limit < now:
                    self.end_time_limit += datetime.timedelta(days=1)
            except Exception as e:
                logging.warning(f"Error parsing time limit: {e}")

        if self.config.schedule_enabled and self.config.schedule_val:
            try:
                now = datetime.datetime.now()
                t = datetime.datetime.strptime(self.config.schedule_val, "%H:%M:%S").time()
                self.start_time_schedule = now.replace(hour=t.hour, minute=t.minute, second=t.second)
                if self.start_time_schedule < now:
                    self.start_time_schedule += datetime.timedelta(days=1)
            except Exception as e:
                logging.warning(f"Error parsing schedule time: {e}")

    def increment_count(self): self.current_count += 1
    def update_stats(self, success):
        if success: self.success_count += 1
        else: self.fail_count += 1
        self.signal_stats.emit(self.success_count, self.fail_count)

    def log_throttled(self, message):
        self.log_buffer.append(message)
        if time.time() - self.last_log_time > 0.1 or len(self.log_buffer) >= 5:
            self.signal_log.emit("\n".join(self.log_buffer))
            self.log_buffer = []
            self.last_log_time = time.time()

    def log(self, message):
        self.signal_log.emit(message)

    def send_notification(self, title, content=""):
        if self.config.notify_enabled:
            Notifier.send(self.config, title, content)
            self.log_throttled(f"📨 已推送通知: {title}")

    def smart_sleep(self, duration):
        if self.log_buffer:
            self.signal_log.emit("\n".join(self.log_buffer))
            self.log_buffer = []
        if self.stop_event.wait(timeout=duration): return False
        return True

    def get_screen_slice_with_offset(self, region=None):
        if self.bound_hwnd:
            if not win32gui.IsWindow(self.bound_hwnd):
                self.bound_hwnd = None
                self.log_throttled("⚠️ 绑定窗口丢失，切换回全屏模式")
            else:
                rect = WindowManager.get_window_rect(self.bound_hwnd)
                if rect:
                    self.bound_rect = rect
                    bg_img = WindowManager.capture_background_window(self.bound_hwnd)
                    win_x, win_y = rect[0], rect[1]

                    if bg_img is not None:
                        self.current_frame_cache = bg_img
                        if region:
                            rx1, ry1, rx2, ry2 = region
                            x1 = max(0, rx1 - win_x)
                            y1 = max(0, ry1 - win_y)
                            x2 = max(0, rx2 - win_x)
                            y2 = max(0, ry2 - win_y)
                            h, w = bg_img.shape[:2]
                            x1, x2 = min(x1, w), min(x2, w)
                            y1, y2 = min(y1, h), min(y2, h)
                            if x2 <= x1 or y2 <= y1: return None, (0, 0)
                            return bg_img[y1:y2, x1:x2], (win_x + x1, win_y + y1)
                        return bg_img, (win_x, win_y)

        if not self.sct:
            try: self.sct = mss.mss()
            except Exception as e:
                logging.error(f"Failed to initialize MSS: {e}")
                return None, (0, 0)

        if self.current_frame_cache is None:
            try:
                if region:
                    rx1, ry1, rx2, ry2 = region
                    width = rx2 - rx1
                    height = ry2 - ry1
                    monitor = {"top": ry1, "left": rx1, "width": width, "height": height}
                    sct_img = self.sct.grab(monitor)
                    self.current_frame_cache = np.array(sct_img)
                    return self.current_frame_cache, (rx1, ry1)
                else:
                    monitor = self.sct.monitors[0]
                    sct_img = self.sct.grab(monitor)
                    self.current_frame_cache = np.array(sct_img)
                    return self.current_frame_cache, (0, 0)
            except Exception as e:
                logging.error(f"Screen capture failed: {e}")
                self.sct = None
                return None, (0, 0)
            
        if region:
            x1, y1, x2, y2 = region
            h, w = self.current_frame_cache.shape[:2]
            x1, y1 = max(0, x1), max(0, y1)
            x2, y2 = min(w, x2), min(h, y2)
            if x2 <= x1 or y2 <= y1: return None, (0, 0)
            return self.current_frame_cache[y1:y2, x1:x2], (x1, y1)
            
        return self.current_frame_cache, (0, 0)

    def get_screen_slice(self, region=None):
        img, _ = self.get_screen_slice_with_offset(region)
        return img

    def get_screen_gray(self, region=None):
        if region:
            img = self.get_screen_slice(region)
            if img is None: return None
            return cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
        if self.current_gray_cache is None:
            img, _ = self.get_screen_slice_with_offset(None)
            if img is None: return None
            self.current_gray_cache = cv2.cvtColor(img, cv2.COLOR_BGRA2GRAY)
        return self.current_gray_cache

    def invalidate_frame_cache(self):
        self.current_frame_cache = None
        self.current_gray_cache = None

    def is_screen_static(self, region=None, threshold=5.0):
        curr = self.get_screen_gray(region)
        if curr is None: return False
        curr = curr[::4, ::4]
        static = False
        if self.prev_screen_gray_thumb is not None:
            if self.prev_screen_gray_thumb.shape != curr.shape:
                self.prev_screen_gray_thumb = curr
                return False
            diff = cv2.absdiff(curr, self.prev_screen_gray_thumb)
            _, thresh_diff = cv2.threshold(diff, 10, 255, cv2.THRESH_BINARY)
            non_zero = cv2.countNonZero(thresh_diff)
            if non_zero / (curr.shape[0]*curr.shape[1]) < 0.005: static = True
        self.prev_screen_gray_thumb = curr
        return static

    def get_random_interval(self, low, high):
        if low >= high: return low
        if self.config.use_gauss: return max(low, min(high, random.gauss((low+high)/2, (high-low)/6)))
        return random.uniform(low, high)

    def execute_action(self, action_type, x, y, jitter=0, extra_log=""):
        self.invalidate_frame_cache()
        screen_x, screen_y = int(x), int(y)

        if action_type in ['left', 'right', 'middle']:
            if jitter > 0:
                screen_x += random.randint(-jitter, jitter)
                screen_y += random.randint(-jitter, jitter)
            if self.config.human_mode:
                if not self._move_mouse_human(screen_x, screen_y): return False
            return InputController.execute_click(self.config, screen_x, screen_y, btn=action_type, hwnd=self.bound_hwnd, extra_log=extra_log)
        
        elif action_type.startswith('Key:'):
            k_char = action_type.split(':')[1]
            try:
                self.keyboard_controller.press(k_char)
                time.sleep(0.05)
                self.keyboard_controller.release(k_char)
                return True
            except Exception as e:
                logging.warning(f"Key press failed: {e}")
        return False

    def _move_mouse_human(self, tx, ty):
        try: sx, sy = win32api.GetCursorPos()
        except: return False
        dist = ((tx - sx)**2 + (ty - sy)**2)**0.5
        duration = max(0.1, min(0.5, dist / 1500.0))
        from core.utils import generate_bezier_path
        points = generate_bezier_path(sx, sy, tx, ty, duration)
        interval = duration / len(points) if points else 0.01
        for x, y in points:
            if not self.is_running: return False
            if self.config.input_method == 'hardware': HardwareDriver.move(x, y)
            else:
                try: win32api.SetCursorPos((x, y))
                except: pass
            hybrid_sleep(interval)
        return True

    def execute_extra_clicks(self, force_run=False):
        if (force_run or self.config.extra_enabled) and self.config.extra_count > 0:
            for _ in range(self.config.extra_count):
                if not self.is_running: break
                ex = random.randint(self.config.extra_x_start, self.config.extra_x_end)
                ey = random.randint(self.config.extra_y_start, self.config.extra_y_end)
                self.execute_action(self.config.extra_btn, ex, ey, self.config.jitter)
                self.smart_sleep(self.get_random_interval(self.config.extra_interval_min, self.config.extra_interval_max))

    def _eval_condition(self, expr):
        import re 
        if not expr: return True
        try:
            match = re.match(r'^\s*([a-zA-Z_]\w*)\s*(>=|>|<=|<|==|!=)\s*(\-?\d+(\.\d+)?)\s*$', expr)
            if match:
                var_name, operator, value_str = match.group(1), match.group(2), match.group(3)
                var_value = self.variables.get(var_name, 0)
                if not isinstance(var_value, (int, float)):
                    try: var_value = float(var_value)
                    except: return False
                comp_value = float(value_str) 
                if operator == '>=': return var_value >= comp_value
                if operator == '>':  return var_value > comp_value
                if operator == '<=': return var_value <= comp_value
                if operator == '<':  return var_value < comp_value
                if operator == '==': return var_value == comp_value
                if operator == '!=': return var_value != comp_value
            class SafeDict(dict):
                def __missing__(self, key): return 0
            return eval(expr, {"__builtins__": None, "abs": abs, "len": len, "int": int, "float": float}, SafeDict(self.variables))
        except Exception: return False

    def _check_conditions(self):
        if self.config.mode == 'vision' and self.config.vision_stop_expr:
            if self._eval_condition(self.config.vision_stop_expr):
                self.stop_reason = "任务完成 (视觉停止条件)"; self.signal_log.emit("🛑 视觉全局停止条件触发"); return False
        if self.config.count > 0 and self.current_count >= self.config.count:
            self.stop_reason = "任务完成 (次数达成)"; self.signal_log.emit("✅ 次数达成"); return False
        if self.config.duration_enabled:
            if (time.time() - self.start_timestamp)/60 >= self.config.duration_limit:
                self.stop_reason = "任务完成 (时长到达)"; self.signal_log.emit("⏰ 时长结束"); return False
        if self.end_time_limit and datetime.datetime.now() >= self.end_time_limit:
            self.stop_reason = "任务完成 (截止时间到达)"; self.signal_log.emit("⏰ 截止时间到"); return False
        if self.config.color_trigger and self.config.color_rgb and self.config.color_pos:
            cx, cy = self.config.color_pos
            tr, tg, tb = self.config.color_rgb
            try:
                if not self.sct: self.sct = mss.mss()
                monitor = {'top': cy, 'left': cx, 'width': 1, 'height': 1}
                pix = self.sct.grab(monitor).pixel(0, 0)
                if not all(abs(c - t) <= 10 for c, t in zip(pix, (tr, tg, tb))):
                    self.log_throttled("👁️ 等待颜色...")
                    self.smart_sleep(0.5)
                    return True 
            except Exception as e: logging.warning(f"Color trigger check failed: {e}")
        return True

    def run(self):
        self.signal_log.emit(f"🚀 任务开始运行... Mode: {self.config.mode}")
        self.is_running = True
        KeepAwakeManager.prevent_sleep()
        try:
            if self.start_time_schedule:
                wait = (self.start_time_schedule - datetime.datetime.now()).total_seconds()
                if wait > 0:
                    self.signal_log.emit(f"⏳ 预约: {self.start_time_schedule.strftime('%H:%M:%S')}")
                    while wait > 0 and self.is_running: time.sleep(1); wait -= 1
            if self.config.start_delay > 0:
                 for i in range(self.config.start_delay, 0, -1):
                     if not self.is_running: return
                     self.signal_log.emit(f"⏳ 启动倒计时: {i}..."); time.sleep(1)
            if not self.bound_hwnd or self.config.color_trigger:
                try: self.sct = mss.mss()
                except Exception as e: logging.error(f"Failed to initialize MSS in run: {e}")
            
            executor = None
            if self.config.mode == 'classic': executor = ClassicExecutor(self)
            elif self.config.mode == 'macro': executor = MacroExecutor(self)
            elif self.config.mode == 'vision': executor = VisionExecutor(self)
            
            if not executor: 
                self.signal_log.emit("❌ 模式错误"); return
            
            if self.config.mode == 'vision': logging.info(f"Vision Steps: {len(self.config.vision_steps)}")

            while self.is_running:
                self.invalidate_frame_cache()
                if not self._check_conditions(): break
                executor.execute_loop()
                
        except Exception as e:
            self.stop_reason = f"程序报错: {e}"
            self.signal_log.emit(f"❌ 错误: {e}")
            import traceback; traceback.print_exc()
        finally:
            self.is_running = False
            KeepAwakeManager.allow_sleep()
            if self.sct: self.sct.close()
            HardwareDriver.close()
            gc.collect()
            current_time_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            final_msg = f"🛑 结束: {self.stop_reason} | 时间: {current_time_str}"
            self.signal_log.emit(final_msg)
            self.handle_completion()
            if self.log_buffer: self.signal_log.emit("\n".join(self.log_buffer)); self.log_buffer = []
            self.signal_finished.emit()

    def handle_completion(self):
        if "手动" in self.stop_reason or "报错" in self.stop_reason: return
        self.send_notification("✅ 任务已完成", f"原因: {self.stop_reason}")
        act = self.config.completion_action
        self.signal_log.emit(f"🔔 触发完成: {act}")
        try:
            if act == 'Beep': winsound.Beep(1000, 1000)
            elif act == 'Shutdown': os.system("shutdown /s /t 60")
            elif act == 'Hibernate': os.system("shutdown /h")
        except: pass
    def stop(self):
        self.stop_reason = "用户手动停止"
        self.is_running = False
        self.stop_event.set()

class SystemMonitorThread(QThread):
    signal_system_stats = pyqtSignal(float, float)
    def __init__(self): super().__init__(); self.is_running = True
    def run(self):
        if psutil is None: return 
        psutil.cpu_percent()
        while self.is_running:
            try:
                time.sleep(1)
                if not self.is_running: break
                cpu = psutil.cpu_percent(interval=None)
                mem = psutil.virtual_memory().percent
                self.signal_system_stats.emit(cpu, mem)
            except: time.sleep(1)
    def stop(self): self.is_running = False; self.wait()