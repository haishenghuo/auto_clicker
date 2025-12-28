import serial
import time

class HardwareDriver:
    _ser = None

    @classmethod
    def initialize(cls, port='COM1', baudrate=115200):
        """Initialize hardware serial connection with timeout"""
        try:
            if cls._ser and cls._ser.is_open:
                cls._ser.close()
            # Set write_timeout to prevent blocking
            cls._ser = serial.Serial(
                port=port, 
                baudrate=baudrate, 
                timeout=0.1,  # Read timeout
                write_timeout=0.5  # Write timeout to prevent blocking
            )
            return True, f"Connected to {port}"
        except serial.SerialException as e:
            return False, f"SerialException: {str(e)}"
        except Exception as e:
            return False, f"Error: {str(e)}"

    @classmethod
    def move(cls, x, y):
        """Move mouse to position via hardware with timeout protection"""
        if not cls._ser or not cls._ser.is_open:
            return False
            
        try:
            cmd = f"M,{int(x)},{int(y)}\n"
            # Non-blocking write with timeout
            cls._ser.write(cmd.encode('utf-8'))
            cls._ser.flush()
            return True
        except serial.SerialTimeoutException:
            import logging
            logging.warning("Hardware move timeout - device not responding")
            return False
        except Exception as e:
            import logging
            logging.error(f"Hardware move error: {e}")
            return False

    @classmethod
    def click(cls, btn='left'):
        """Send click command via hardware with timeout protection"""
        if not cls._ser or not cls._ser.is_open:
            return False
            
        try:
            b_code = 'L' if btn == 'left' else 'R'
            cmd = f"C,{b_code}\n"
            # Non-blocking write with timeout
            cls._ser.write(cmd.encode('utf-8'))
            cls._ser.flush()
            return True
        except serial.SerialTimeoutException:
            import logging
            logging.warning("Hardware click timeout - device not responding")
            return False
        except Exception as e:
            import logging
            logging.error(f"Hardware click error: {e}")
            return False
        
    @classmethod
    def close(cls):
        if cls._ser:
            try: cls._ser.close()
            except Exception as e:
                import logging
                logging.warning(f"Error closing serial port: {e}")

    @staticmethod
    def get_available_ports():
        """ 获取可用串口列表 """
        try:
            import serial.tools.list_ports
            ports = serial.tools.list_ports.comports()
            return [p.device for p in ports]
        except Exception as e:
            import logging
            logging.error(f"Failed to list ports: {e}")
            return []
    
    @staticmethod
    def get_ports_info():
        """ 获取详细的串口信息 """
        try:
            import serial.tools.list_ports
            ports = serial.tools.list_ports.comports()
            info_list = []
            for p in ports:
                info = {
                    'device': p.device,
                    'description': p.description,
                    'hwid': p.hwid,
                    'manufacturer': getattr(p, 'manufacturer', 'Unknown')
                }
                info_list.append(info)
            return info_list
        except Exception as e:
            import logging
            logging.error(f"Failed to get port info: {e}")
            return []