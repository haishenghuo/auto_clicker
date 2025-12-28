"""
PyInstaller runtime hook for pywin32
解决 pywintypes 和 pythoncom 在打包环境中无法导入的问题
"""
import sys
import os

# 只在冻结环境中执行
if getattr(sys, 'frozen', False):
    # 获取 PyInstaller 临时目录
    base_path = sys._MEIPASS
    
    # 方法 1: 添加 pywin32_system32 到 DLL 搜索路径
    pywin32_system32 = os.path.join(base_path, 'pywin32_system32')
    if os.path.exists(pywin32_system32):
        # 对于 Python 3.8+
        if hasattr(os, 'add_dll_directory'):
            os.add_dll_directory(pywin32_system32)
        # 添加到 PATH 环境变量
        os.environ['PATH'] = pywin32_system32 + os.pathsep + os.environ.get('PATH', '')
    
    # 方法 2: 手动加载 pywintypes 和 pythoncom DLL
    # 这是解决 PyInstaller + pywin32 问题的关键
    import importlib.util
    import glob
    
    # 查找 pywintypes DLL
    pywintypes_dll_pattern = os.path.join(base_path, 'pywintypes*.dll')
    pywintypes_dlls = glob.glob(pywintypes_dll_pattern)
    
    # 查找 pythoncom DLL  
    pythoncom_dll_pattern = os.path.join(base_path, 'pythoncom*.dll')
    pythoncom_dlls = glob.glob(pythoncom_dll_pattern)
    
    # 尝试加载 DLL
    if pywintypes_dlls or pythoncom_dlls:
        import ctypes
        for dll_path in pywintypes_dlls + pythoncom_dlls:
            try:
                ctypes.WinDLL(dll_path)
            except:
                pass
    
    # 方法 3: 预先导入 pywintypes 和 pythoncom
    # 使用 __import__ 强制加载
    try:
        # 设置 sys.path 包含临时目录
        if base_path not in sys.path:
            sys.path.insert(0, base_path)
        
        # 尝试导入
        __import__('pywintypes')
        __import__('pythoncom')
    except Exception as e:
        # 即使失败也继续，因为有些情况下间接导入仍然可以工作
        pass
