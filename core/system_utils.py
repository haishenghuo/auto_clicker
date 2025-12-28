import ctypes
import logging

# Windows API Constants
ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001
ES_DISPLAY_REQUIRED = 0x00000002

class KeepAwakeManager:
    """
    Prevents the system from entering sleep or turning off the display.
    Uses Windows SetThreadExecutionState API.
    """
    
    @staticmethod
    def prevent_sleep(display_required=True):
        """
        Prevents system sleep.
        :param display_required: If True, also prevents display from turning off.
        """
        try:
            flags = ES_CONTINUOUS | ES_SYSTEM_REQUIRED
            if display_required:
                flags |= ES_DISPLAY_REQUIRED
            
            ctypes.windll.kernel32.SetThreadExecutionState(flags)
            logging.info(f"[Power] System sleep prevented (Display: {'On' if display_required else 'Off'}).")
        except Exception as e:
            logging.error(f"[Power] Failed to set execution state: {e}")

    @staticmethod
    def allow_sleep():
        """
        Restores default system power behavior (allows sleep).
        """
        try:
            ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS)
            logging.info("[Power] System sleep allowed (Default state restored).")
        except Exception as e:
            logging.error(f"[Power] Failed to restore execution state: {e}")
