import win32gui
import win32api
import win32con
from typing import Any
import win32api
import win32con
import random
import time
from typing import Optional, Union
from core.utils import hybrid_sleep
from core.hardware import HardwareDriver
from core.adb_manager import AdbManager

class Win32InputHelper:
    @staticmethod
    def make_lparam(x: int, y: int) -> int:
        return (y << 16) | (x & 0xFFFF)

    @staticmethod
    def click_in_background(screen_x: int, screen_y: int, button: str = 'left', clicks: int = 1, hwnd: Optional[int] = None, silent: bool = False) -> bool:
        """ 
        [V5.2 修复版] 
        移除了不稳定的 ctypes 调用，改用纯 win32gui。
        优化了坐标系转换流程，确保点击准确性。
        """
        # 1. 确定初始目标 (Top Level)
        target_hwnd = hwnd
        if not target_hwnd:
            target_hwnd = win32gui.WindowFromPoint((screen_x, screen_y))
        
        if not target_hwnd or not win32gui.IsWindow(target_hwnd):
            return False

        # 2. 尝试寻找更深层的子窗口 (Render Window)
        # 2. 尝试寻找更深层的子窗口 (Render Window)
        # [Silent Mode Logic Update]
        # 即使是静默模式，也需要寻找正确的子窗口 (Render Window)，否则点击父窗口可能无效。
        # "抢夺焦点"的问题主要由 WM_SETCURSOR / WM_MOUSEMOVE 引起，而不是由查找子窗口引起。
        # 因此，恢复子窗口查找，但在发送消息时跳过光标移动 (已在下方实现)。
        try:
            # 将屏幕坐标转为父窗口客户区坐标
            pt_client = win32gui.ScreenToClient(target_hwnd, (screen_x, screen_y))
            # 查找子窗口 (CWP_ALL = 0, CWP_SKIPINVISIBLE = 1)
            child = win32gui.ChildWindowFromPointEx(target_hwnd, pt_client, 1)
            
            if child and win32gui.IsWindow(child) and child != target_hwnd:
                target_hwnd = child
        except:
            # 如果查找子窗口出错，保持原目标不变，确保至少能点击父窗口
            pass

        # 3. 最终坐标计算：屏幕绝对坐标 -> 目标窗口客户区坐标
        # 无论 target_hwnd 是父窗口还是子窗口，这步转换都是通用的
        try:
            final_client_point = win32gui.ScreenToClient(target_hwnd, (screen_x, screen_y))
            final_x, final_y = final_client_point
        except:
            return False

        # 4. 构造消息参数
        lparam = Win32InputHelper.make_lparam(final_x, final_y)
        
        if button == 'right':
            msg_down = win32con.WM_RBUTTONDOWN
            msg_up = win32con.WM_RBUTTONUP
            wparam = win32con.MK_RBUTTON
        elif button == 'middle':
            msg_down = win32con.WM_MBUTTONDOWN
            msg_up = win32con.WM_MBUTTONUP
            wparam = win32con.MK_MBUTTON
        else: # left
            msg_down = win32con.WM_LBUTTONDOWN
            msg_up = win32con.WM_LBUTTONUP
            wparam = win32con.MK_LBUTTON

        # 5. 发送消息序列
        for _ in range(clicks):
            try:
                # 模拟鼠标悬停 (防检测 + 激活焦点)
                if not silent:
                    win32api.PostMessage(target_hwnd, win32con.WM_SETCURSOR, target_hwnd, win32con.HTCLIENT)
                    win32api.PostMessage(target_hwnd, win32con.WM_MOUSEMOVE, 0, lparam)
                
                # 按下
                win32api.PostMessage(target_hwnd, msg_down, wparam, lparam)
                
                # 随机按压时间
                hybrid_sleep(random.uniform(0.05, 0.10))
                
                # 抬起 (WPARAM 通常为 0)
                win32api.PostMessage(target_hwnd, msg_up, 0, lparam)
                
                hybrid_sleep(0.05)
            except Exception:
                return False
        return True

class InputController:
    _adb_manager = AdbManager()

    @staticmethod
    def execute_click(config: Any, screen_x: int, screen_y: int, btn: str = 'left', hwnd: Optional[int] = None, extra_log: str = "") -> bool:
        """
        screen_x, screen_y: 屏幕绝对坐标
        """
        # 1. 硬件模式 (必须前台)
        if config.input_method == 'hardware':
            import logging
            log_msg = f"[Hardware Click] x={screen_x}, y={screen_y}, btn={btn}"
            if extra_log: log_msg += f", {extra_log}"
            logging.info(log_msg)
            
            # Hardware operations now have built-in timeout protection
            if not HardwareDriver.move(screen_x, screen_y):
                logging.warning("Hardware move failed or timed out")
                return False
            
            if not HardwareDriver.click(btn):
                logging.warning("Hardware click failed or timed out")
                return False
                
            if not HardwareDriver.click(btn):
                logging.warning("Hardware click failed or timed out")
                return False
                
            return True

        # 2. ADB 模式
        elif config.input_method == 'adb':
            import logging
            if not config.adb_device_id:
                logging.warning("ADB Click skipped: No device ID selected")
                return False
                
            # Coordinate Mapping: Screen -> Window Client -> ADB Device
            if not hwnd or not win32gui.IsWindow(hwnd):
                # Try to find window if hwnd not provided (though worker usually provides it)
                if config.target_window_title:
                    hwnd = win32gui.FindWindow(None, config.target_window_title)
            
            if not hwnd or not win32gui.IsWindow(hwnd):
                logging.warning("ADB Click failed: Target window not found for coordinate mapping")
                return False

            try:
                # [Optimization] Find the deepest child window (Render Window) at the coordinates
                # This ensures we map relative to the game screen, excluding sidebars/toolbars.
                pt_client_parent = win32gui.ScreenToClient(hwnd, (screen_x, screen_y))
                child = win32gui.ChildWindowFromPointEx(hwnd, pt_client_parent, 1) # CWP_SKIPINVISIBLE
                
                if child and win32gui.IsWindow(child) and child != hwnd:
                    # Verify the child is valid and use it
                    logging.info(f"[ADB Debug] Found child window: {hex(child)} (Class: {win32gui.GetClassName(child)})")
                    hwnd = child
                else:
                    logging.info(f"[ADB Debug] No child window found at ({screen_x}, {screen_y}). Using parent: {hex(hwnd)}")

                # 1. Screen -> Client (of the potentially new hwnd)
                client_point = win32gui.ScreenToClient(hwnd, (screen_x, screen_y))
                cx, cy = client_point
                
                # 2. Get Client Size
                left, top, right, bottom = win32gui.GetClientRect(hwnd)
                cw, ch = right - left, bottom - top
                logging.info(f"[ADB Debug] Mapping using HWND {hex(hwnd)} ClientRect: {cw}x{ch}")
                
                if cw <= 0 or ch <= 0: return False
                
                # 3. Get Device Resolution
                # Cache resolution could be an optimization, but for now fetch it
                res = InputController._adb_manager.get_resolution(config.adb_device_id)
                if not res:
                    logging.warning("ADB Click failed: Could not get device resolution")
                    return False
                dw, dh = res
                
                # [Orientation Correction]
                # If Window is Landscape (W > H) but Device is Portrait (W < H), swap Device W/H.
                # This handles cases where the emulator rotates the screen but 'wm size' reports physical resolution.
                is_window_landscape = cw > ch
                is_device_landscape = dw > dh
                
                if is_window_landscape != is_device_landscape:
                    dw, dh = dh, dw
                    logging.info(f"[ADB Debug] Orientation Mismatch detected. Swapped Device Resolution to: {dw}x{dh}")
                
                # 4. Map Coordinates
                ax = int(cx * dw / cw)
                ay = int(cy * dh / ch)
                
                log_msg = f"[ADB Debug] Window({cw}x{ch}) -> Device({dw}x{dh}). Ratio: {dw/cw:.2f}, {dh/ch:.2f}"
                logging.info(log_msg)
                
                log_msg = f"[ADB Click] Screen({screen_x},{screen_y}) -> Client({cx},{cy}) -> ADB({ax},{ay}) on {config.adb_device_id}"
                if extra_log: log_msg += f", {extra_log}"
                logging.info(log_msg)
                
                return InputController._adb_manager.tap(config.adb_device_id, ax, ay)
                
            except Exception as e:
                logging.error(f"ADB Mapping Error: {e}")
                return False
            
        # 3. Win32 模式 (支持后台)
        else:
            import logging
            log_msg = f"[Win32 Click] x={screen_x}, y={screen_y}, btn={btn}, hwnd={hwnd}"
            if config.win32_silent_mode: log_msg += " (Silent)"
            if extra_log: log_msg += f", {extra_log}"
            logging.info(log_msg)
            return Win32InputHelper.click_in_background(screen_x, screen_y, btn, 1, hwnd, silent=config.win32_silent_mode)