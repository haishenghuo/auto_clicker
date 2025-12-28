import win32gui
import win32con
import win32ui
import ctypes
import numpy as np

class WindowManager:
    @staticmethod
    def find_window(title_part):
        """ 根据标题部分查找窗口句柄 """
        hwnd_found = None
        
        def callback(hwnd, extra):
            nonlocal hwnd_found
            if win32gui.IsWindowVisible(hwnd):
                title = win32gui.GetWindowText(hwnd)
                if title_part in title:
                    hwnd_found = hwnd
                    return False 
            return True
            
        try:
            win32gui.EnumWindows(callback, None)
        except Exception:
            pass
            
        return hwnd_found

    @staticmethod
    def get_window_rect(hwnd):
        """ 获取窗口的屏幕坐标 (left, top, width, height) """
        try:
            rect = win32gui.GetWindowRect(hwnd)
            x = rect[0]
            y = rect[1]
            w = rect[2] - x
            h = rect[3] - y
            return (x, y, w, h)
        except:
            return None

    @staticmethod
    def get_client_offset(hwnd):
        """ 
        [关键修复] 计算 (WindowCoords -> ClientCoords) 的转换偏移量。
        返回 (delta_x, delta_y)。
        例如：标题栏高度 30，左边框 8，则返回 (8, 30)。
        """
        try:
            # 1. 窗口在屏幕上的矩形 (含标题栏和边框)
            win_rect = win32gui.GetWindowRect(hwnd) # (left, top, right, bottom)
            win_x, win_y = win_rect[0], win_rect[1]
            
            # 2. 客户区左上角 (0,0) 在屏幕上的位置
            # ClientToScreen 把客户区坐标 (0,0) 转为 屏幕坐标
            point = win32gui.ClientToScreen(hwnd, (0, 0)) 
            client_screen_x, client_screen_y = point[0], point[1]
            
            # 3. 计算差值
            offset_x = client_screen_x - win_x
            offset_y = client_screen_y - win_y
            
            return offset_x, offset_y
        except Exception:
            return 0, 0

    @staticmethod
    def capture_background_window(hwnd):
        """ 后台截图 (PrintWindow) """
        try:
            left, top, right, bottom = win32gui.GetWindowRect(hwnd)
            w = right - left
            h = bottom - top
            
            if w <= 0 or h <= 0: return None

            hwndDC = win32gui.GetWindowDC(hwnd)
            mfcDC = win32ui.CreateDCFromHandle(hwndDC)
            saveDC = mfcDC.CreateCompatibleDC()
            
            saveBitMap = win32ui.CreateBitmap()
            saveBitMap.CreateCompatibleBitmap(mfcDC, w, h)
            saveDC.SelectObject(saveBitMap)
            
            # PW_RENDERFULLCONTENT = 2
            result = ctypes.windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 2)
            if result != 1:
                # Fallback
                result = ctypes.windll.user32.PrintWindow(hwnd, saveDC.GetSafeHdc(), 0)

            bmpinfo = saveBitMap.GetInfo()
            bmpstr = saveBitMap.GetBitmapBits(True)
            
            img = np.frombuffer(bmpstr, dtype='uint8')
            img.shape = (h, w, 4)
            
            win32gui.DeleteObject(saveBitMap.GetHandle())
            saveDC.DeleteDC()
            mfcDC.DeleteDC()
            win32gui.ReleaseDC(hwnd, hwndDC)
            
            return np.ascontiguousarray(img)

        except Exception as e:
            return None