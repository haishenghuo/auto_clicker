import subprocess
import re
from typing import List, Tuple, Optional
import logging

import os
import sys

class AdbManager:
    def __init__(self, adb_path: str = "adb"):
        self.adb_path = adb_path
        # Auto-detect adb.exe in current directory or app directory
        if self.adb_path == "adb":
            if os.path.exists("adb.exe"):
                self.adb_path = os.path.abspath("adb.exe")
            else:
                app_dir = os.path.dirname(os.path.abspath(sys.argv[0]))
                adb_in_app = os.path.join(app_dir, "adb.exe")
                if os.path.exists(adb_in_app):
                    self.adb_path = adb_in_app
        
        logging.info(f"ADB Manager initialized. Path: {self.adb_path}")

    def _run_cmd(self, args: List[str]) -> str:
        """ 运行 ADB 命令并返回输出 """
        cmd = [self.adb_path] + args
        adb_dir = os.path.dirname(self.adb_path) if self.adb_path else None
        
        try:
            # CREATE_NO_WINDOW = 0x08000000 (Windows only) to hide console window
            startupinfo = subprocess.STARTUPINFO()
            startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            
            # logging.debug(f"Executing ADB command: {' '.join(cmd)}")
            
            result = subprocess.run(
                cmd, 
                capture_output=True, 
                text=True, 
                encoding='utf-8',
                startupinfo=startupinfo,
                cwd=adb_dir, # Ensure CWD is set to ADB directory for DLL loading
                check=True
            )
            return result.stdout.strip()
        except subprocess.CalledProcessError as e:
            logging.error(f"ADB Error (Exit Code {e.returncode}):")
            logging.error(f"  Command: {' '.join(cmd)}")
            logging.error(f"  Stdout: {e.stdout}")
            logging.error(f"  Stderr: {e.stderr}")
            return ""
        except FileNotFoundError:
            logging.error(f"ADB executable not found at: {self.adb_path}. Please ensure adb.exe is in the application directory or system PATH.")
            return ""
        except Exception as e:
            logging.error(f"ADB Execution Error: {e}")
            import traceback
            logging.error(traceback.format_exc())
            return ""

    def list_devices(self) -> List[str]:
        """ 获取已连接的设备列表 """
        # 自动尝试连接常见模拟器端口
        self.auto_connect()
        
        output = self._run_cmd(["devices"])
        logging.info(f"ADB Devices Output:\n{output}")
        
        devices = []
        for line in output.split('\n')[1:]: # Skip header
            if line.strip():
                parts = line.split('\t')
                if len(parts) >= 2 and parts[1] == 'device':
                    devices.append(parts[0])
        return devices

    def auto_connect(self):
        """ 尝试自动连接常见的模拟器端口 """
        common_ports = [
            5555,  # MuMu Pro / MuMu 6/x
            16384, # MuMu 12
            62001, # Nox (夜神)
            5555,  # BlueStacks / Generic
            21503, # MEMU (逍遥)
        ]
        for port in common_ports:
            # 不等待连接结果，快速尝试
            # logging.info(f"Trying to connect to 127.0.0.1:{port}...")
            self._run_cmd(["connect", f"127.0.0.1:{port}"])

    def connect(self, device_id: str) -> bool:
        """ 连接指定设备 (IP:Port) """
        if not device_id: return False
        
        # 尝试运行 connect 命令
        result = self._run_cmd(["connect", device_id])
        logging.info(f"ADB Connect {device_id}: {result}")
        
        # 再次检查是否在列表中
        devices = self.list_devices()
        return device_id in devices

    def get_resolution(self, device_id: str) -> Optional[Tuple[int, int]]:
        """ 获取设备分辨率 (width, height) """
        output = self._run_cmd(["-s", device_id, "shell", "wm", "size"])
        # Output format: "Physical size: 1920x1080"
        match = re.search(r"(\d+)x(\d+)", output)
        if match:
            return int(match.group(1)), int(match.group(2))
        return None

    def tap(self, device_id: str, x: int, y: int) -> bool:
        """ 发送点击指令 """
        # input tap x y
        self._run_cmd(["-s", device_id, "shell", "input", "tap", str(x), str(y)])
        return True
