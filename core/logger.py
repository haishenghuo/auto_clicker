import logging
import os
import sys
from logging.handlers import RotatingFileHandler
from datetime import datetime

class LoggerSetup:
    _instance = None

    @staticmethod
    def get_logger(name="AutoClicker"):
        if LoggerSetup._instance is None:
            LoggerSetup()
        return logging.getLogger(name)

    def __init__(self):
        if LoggerSetup._instance is not None:
            return
            
        LoggerSetup._instance = self
        
        # Create logs directory
        log_dir = "logs"
        if not os.path.exists(log_dir):
            os.makedirs(log_dir)
            
        # Log filename with date
        current_date = datetime.now().strftime("%Y-%m-%d")
        log_file = os.path.join(log_dir, f"autoclicker_{current_date}.log")
        
        # Configure root logger
        logger = logging.getLogger()
        logger.setLevel(logging.INFO)
        
        # File Handler (Rotating)
        # Max 1MB per file, keep last 5 files
        file_handler = RotatingFileHandler(
            log_file, 
            maxBytes=1024*1024, 
            backupCount=5, 
            encoding='utf-8'
        )
        file_formatter = logging.Formatter(
            '[%(asctime)s] [%(levelname)s] [%(module)s] %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        file_handler.setFormatter(file_formatter)
        logger.addHandler(file_handler)
        
        # Console Handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_formatter = logging.Formatter(
            '[%(levelname)s] %(message)s'
        )
        console_handler.setFormatter(console_formatter)
        logger.addHandler(console_handler)
        
        logging.info("="*50)
        logging.info(f"Logger initialized. Log file: {log_file}")
        logging.info("="*50)

def log_exception(exc_type, exc_value, exc_traceback):
    """ Global exception handler """
    if issubclass(exc_type, KeyboardInterrupt):
        sys.__excepthook__(exc_type, exc_value, exc_traceback)
        return
        
    logging.critical("Uncaught exception:", exc_info=(exc_type, exc_value, exc_traceback))

