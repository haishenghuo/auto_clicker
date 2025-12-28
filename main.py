import sys
import ctypes
import os
import logging
from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import QSharedMemory

# 尝试导入核心模块，如果失败则提示
try:
    from core.utils import is_user_admin, set_high_priority
    from core.logger import LoggerSetup, log_exception
except ImportError as e:
    QMessageBox.critical(None, "Startup Error", f"Missing core modules: {e}")
    sys.exit(1)

# ==========================================
# 1. Windows 多媒体定时器精度设置
#    提高 sleep() 的精度，对自动化脚本非常重要
# ==========================================
try:
    # 设置精度为 1ms
    ctypes.windll.winmm.timeBeginPeriod(1)
except Exception:
    pass

# ==========================================
# 2. DPI 感知设置 (关键：防止坐标偏移)
#    强制使用 Per-Monitor V2 模式，并禁用 Qt 的自动缩放
# ==========================================
try:
    # SetProcessDpiAwareness(2) -> PROCESS_PER_MONITOR_DPI_AWARE_V2
    ctypes.windll.shcore.SetProcessDpiAwareness(2)
except Exception:
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except: pass

# 强制禁用 Qt 的高 DPI 缩放，确保 1 逻辑像素 = 1 物理像素
os.environ["QT_ENABLE_HIGHDPI_SCALING"] = "0"
os.environ["QT_SCALE_FACTOR"] = "1"
os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "0"

# ==========================================
# 3. 任务栏图标分组修复 (Windows)
#    让程序拥有独立的任务栏图标，而不是显示为 Python
# ==========================================
try:
    myappid = 'mycompany.myproduct.subproduct.version' # 任意唯一字符串
    ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(myappid)
except:
    pass

def main():
    # 1. 检查管理员权限
    if not is_user_admin():
        # 尝试以管理员身份重新运行
        ctypes.windll.shell32.ShellExecuteW(None, "runas", sys.executable, " ".join(sys.argv), None, 1)
        sys.exit()

    # 2. 设置进程高优先级
    set_high_priority()
    
    # 3. 初始化日志系统
    LoggerSetup()
    sys.excepthook = log_exception
    
    # 4. 初始化 Qt 应用
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(True)

    # 5. [优化] 单实例检查 (防止重复打开)
    # 使用共享内存锁，如果已存在 key 则说明已有实例运行
    shared_memory = QSharedMemory("AutoClicker_Unique_Instance_Key")
    if not shared_memory.create(1):
        QMessageBox.warning(None, "警告", "程序已经在运行中！\n请检查任务栏或系统托盘。")
        sys.exit(0)

    try:
        # 延迟导入 UI，避免在环境设置完成前加载
        from gui.main_window import AutoClickerApplication
        
        window = AutoClickerApplication()
        window.show()
        
        exit_code = app.exec()
        
    except Exception as e:
        logging.critical(f"Critical Application Error: {e}", exc_info=True)
        QMessageBox.critical(None, "Critical Error", f"Application crashed:\n{e}\n\nCheck logs for details.")
        exit_code = 1
    finally:
        # 退出时恢复定时器精度
        try:
            ctypes.windll.winmm.timeEndPeriod(1)
        except:
            pass
            
    sys.exit(exit_code)

if __name__ == '__main__':
    main()