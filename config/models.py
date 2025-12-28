
from dataclasses import dataclass, field
from typing import List, Optional, Tuple, Dict, Any

@dataclass
class VisionStep:
    """ 视觉步骤数据模型 """
    enabled: bool = True
    label: str = ""
    # 新增类型: code (Python代码), block_start (If/Loop), block_end (EndIf/EndLoop), else
    type: str = 'image' 
    
    # 内容
    path: Optional[str] = None     
    ocr_text: Optional[str] = None 
    code: str = ""                 # [新增] 存储 Python 代码块
    
    # 动作 (Action) 扩展：
    # if, while, loop_start, end_if, end_loop, break, continue
    action: str = 'click'          
    key_action: str = 'left'
    jump_label: str = ""           
    jump_fail_label: str = ""      
    
    # 判定参数
    region: Optional[List[int]] = None
    conf: float = 0.8
    timeout: float = 5.0
    use_regex: bool = False
    
    # 坐标与偏移
    offset_x: int = 0
    offset_y: int = 0
    
    # 时间控制
    wait_min: float = 0.5
    wait_max: float = 1.0
    post_wait: float = 0.0
    
    # 变量与逻辑
    condition_expr: str = "" # 用于 If/While 的条件
    assign_var: str = ""
    count_var: str = ""
    var_op: str = "="
    var_val: str = "0"
    
    # 区域点击专用
    x1: int = 0; x2: int = 0; y1: int = 0; y2: int = 0
    min_int: float = 1.0; max_int: float = 1.5
    count: int = 1; btn: str = 'left'
    
    extra: bool = False
    
    # 兼容字段
    jump_to: int = 0
    jump_else: int = 0

@dataclass
class AppConfig:
    """ 全局配置数据模型 """
    mode: str = 'classic'
    debug_mode: bool = False
    
    human_mode: bool = False
    use_gauss: bool = False
    jitter: int = 3
    perf_mode: bool = False
    scan_interval: float = 0.5
    
    # 视觉核心
    vision_steps: List[VisionStep] = field(default_factory=list)
    search_region: Optional[List[int]] = None
    vision_stop_expr: str = "" 
    
    # 额外点击
    extra_enabled: bool = False
    extra_x_start: int = 0; extra_x_end: int = 0
    extra_y_start: int = 0; extra_y_end: int = 0
    extra_interval_min: float = 1.0; extra_interval_max: float = 1.5
    extra_btn: str = 'left'; extra_count: int = 1
    
    # 经典模式
    x_start: int = 0; x_end: int = 0; y_start: int = 0; y_end: int = 0
    interval_min: float = 0.1; interval_max: float = 0.5
    classic_btn: str = 'left'; classic_clicks: int = 1
    
    # 系统与硬件
    input_method: str = 'win32'
    win32_silent_mode: bool = False 
    target_window_title: str = ''
    adb_device_id: str = ''
    serial_port: str = "COM3"
    
    macro_data: List[dict] = field(default_factory=list)
    
    # 计划任务
    count: int = 0
    duration_enabled: bool = False
    duration_limit: int = 0
    time_limit_enabled: bool = False
    time_limit_val: str = ""
    schedule_enabled: bool = False
    schedule_val: str = ""
    completion_action: str = "Do Nothing"
    
    # 触发器
    color_trigger: bool = False
    color_pos: Tuple[int, int] = (0, 0)
    color_rgb: Tuple[int, int, int] = (0, 0, 0)
    
    notify_enabled: bool = False
    notify_title: str = ""
    notify_content: str = ""
    start_delay: int = 0

    def validate(self) -> List[str]:
        errors = []
        if self.mode == 'classic' and self.interval_min > self.interval_max:
            errors.append("经典模式: 最小间隔不能大于最大间隔")
        return errors