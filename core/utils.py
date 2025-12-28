import os
import ctypes
import time
import numpy as np
import cv2
import random
import math

def is_user_admin():
    try:
        return ctypes.windll.shell32.IsUserAnAdmin()
    except Exception:
        return False

def safe_imread(file_path, flags=cv2.IMREAD_COLOR):
    if not os.path.exists(file_path):
        return None
    try:
        if os.path.getsize(file_path) == 0:
            return None
        raw_data = np.fromfile(file_path, dtype=np.uint8)
        img = cv2.imdecode(raw_data, flags)
        return img
    except Exception as e:
        print(f"读取图片失败: {file_path}, {e}")
        return None

def hybrid_sleep(seconds):
    if seconds <= 0: return
    end_time = time.perf_counter() + seconds
    if seconds > 0.015:
        time.sleep(seconds - 0.01)
    while time.perf_counter() < end_time:
        pass

def set_high_priority():
    try:
        import win32process
        import win32api
        import win32con
        pid = win32api.GetCurrentProcessId()
        handle = win32api.OpenProcess(win32con.PROCESS_ALL_ACCESS, True, pid)
        win32process.SetPriorityClass(handle, win32process.HIGH_PRIORITY_CLASS)
    except Exception:
        pass

# ==========================================
# [新增] 贝塞尔曲线轨迹生成算法
# ==========================================
def generate_bezier_path(start_x, start_y, end_x, end_y, duration):
    """
    生成仿真的贝塞尔曲线鼠标轨迹
    """
    dist = math.hypot(end_x - start_x, end_y - start_y)
    
    # 根据距离动态调整控制点数量，距离越远弧度越随机
    control_points_count = 2
    points = []
    
    # 起点
    points.append((start_x, start_y))
    
    # 生成随机控制点，模拟人手的不稳定性
    # 控制点分布在起点和终点连线的法线方向随机偏移
    for i in range(1, control_points_count + 1):
        t = i / (control_points_count + 1)
        # 线性插值点
        lerp_x = start_x + (end_x - start_x) * t
        lerp_y = start_y + (end_y - start_y) * t
        
        # 随机偏移 (距离越远，允许的偏移越大)
        offset = dist * 0.2  # 偏移幅度 20%
        rx = random.uniform(-offset, offset)
        ry = random.uniform(-offset, offset)
        
        points.append((lerp_x + rx, lerp_y + ry))
        
    # 终点
    points.append((end_x, end_y))
    
    # 贝塞尔计算函数
    def bezier(t, p):
        n = len(p) - 1
        x, y = 0, 0
        for i, (px, py) in enumerate(p):
            binom = math.comb(n, i)
            term = binom * ((1 - t) ** (n - i)) * (t ** i)
            x += term * px
            y += term * py
        return x, y

    # 生成轨迹点
    # 步数取决于持续时间，每秒约 60-100 个点
    steps = int(max(duration * 100, 10))
    path = []
    
    for i in range(steps + 1):
        # 使用 ease-out 时间函数，模拟快-慢的移动节奏
        t = i / steps
        t_eased = 1 - pow(1 - t, 3) # Cubic Ease Out
        
        x, y = bezier(t_eased, points)
        path.append((int(x), int(y)))
        
    return path

def get_all_windows():
    """ 获取所有可见窗口的标题 """
    titles = []
    def enum_window_callback(hwnd, _):
        if win32gui.IsWindowVisible(hwnd):
            title = win32gui.GetWindowText(hwnd)
            if title:
                titles.append(title)
    try:
        import win32gui
        win32gui.EnumWindows(enum_window_callback, None)
    except ImportError:
        pass
    return titles