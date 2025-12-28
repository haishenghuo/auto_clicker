class OCRService:
    _instance = None
    _engine = None
    _available = False
    _error_msg = ""

    @classmethod
    def initialize(cls):
        try:
            from rapidocr_onnxruntime import RapidOCR
            cls._engine = RapidOCR(text_score=0.5)
            cls._available = True
        except ImportError as e:
            cls._error_msg = f"ImportError: {e}"
            cls._available = False
        except Exception as e:
            cls._error_msg = f"Error: {e}"
            cls._available = False

    @classmethod
    def get_engine(cls):
        if cls._engine is None and not cls._error_msg:
            cls.initialize()
        return cls._engine

    @classmethod
    def is_available(cls):
        return cls._available
    
    @classmethod
    def get_error(cls):
        return cls._error_msg