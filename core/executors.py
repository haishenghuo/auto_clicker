
import time
import random
import os
import cv2
import re
import numpy as np
import hashlib
import logging
import json
import math
from abc import ABC, abstractmethod
from config.models import VisionStep
from core.utils import safe_imread
from core.services import OCRService

class BaseExecutor(ABC):
    def __init__(self, worker_context):
        self.ctx = worker_context
        self.cfg = worker_context.config
    @abstractmethod
    def execute_loop(self): pass

class ClassicExecutor(BaseExecutor):
    def execute_loop(self):
        x = random.randint(self.cfg.x_start, self.cfg.x_end)
        y = random.randint(self.cfg.y_start, self.cfg.y_end)
        self.ctx.execute_action(self.cfg.classic_btn, x, y, self.cfg.jitter)
        self.ctx.increment_count()
        self.ctx.update_stats(True)
        mw = self.ctx.get_random_interval(self.cfg.interval_min, self.cfg.interval_max)
        self.ctx.log_throttled(f"✅ #{self.ctx.current_count} 点击 ({x},{y})")
        if not self.ctx.smart_sleep(mw): return
        self.ctx.execute_extra_clicks(force_run=True)

class MacroExecutor(BaseExecutor):
    def execute_loop(self):
        if not self.cfg.macro_data:
            self.ctx.log_throttled("⚠️ 脚本为空"); time.sleep(1); return
        for i, step in enumerate(self.cfg.macro_data):
            if not self.ctx.is_running: break
            if step['type'] == 'click': self.ctx.execute_action('left', step['x'], step['y'], self.cfg.jitter)
            elif step['type'] == 'wait': self.ctx.smart_sleep(step['val'])
            time.sleep(0.05)
        self.ctx.increment_count(); self.ctx.update_stats(True)

class VisionExecutor(BaseExecutor):
    def __init__(self, worker_context, steps=None):
        super().__init__(worker_context)
        self.steps = steps if steps is not None else self.cfg.vision_steps
        self.image_cache = {}
        self.last_screen_hash = {}
        self.last_ocr_raw_data = {}
        self.step_last_pos = {} 
        self.structure_map = {} # 存储 If/Else/Loop 的跳转关系
        self._preload_resources()
        self._build_structure_map() # [核心] 预编译结构化逻辑

    def _preload_resources(self):
        for s in self.steps:
            if s.enabled and s.type == 'image' and s.path and os.path.exists(s.path):
                img = safe_imread(s.path)
                if img is not None: self.image_cache[s.path] = np.ascontiguousarray(img)

    def _build_structure_map(self):
        """ 预扫描步骤，构建结构化跳转表 (处理嵌套 If/Loop) """
        stack = []
        for i, step in enumerate(self.steps):
            if not step.enabled: continue
            
            # --- 逻辑块开始 ---
            if step.type == 'block_start':
                stack.append((i, step.action)) # (index, type='if'/'loop')
            
            # --- Else 分支 ---
            elif step.type == 'else':
                if not stack or stack[-1][1] != 'if':
                    continue # 孤立的 Else，忽略
                if_idx, _ = stack[-1]
                # 记录: IF 失败 -> 跳转到 Else
                # 注意：Else 实际上是 IF 的失败跳转点，但我们需要等待 END_IF 才能确定 ELSE 应该跳去哪里
                # 这里暂时在 map 中标记: structure_map[if_idx] = i (else_idx)
                self.structure_map[if_idx] = i
                # 更新栈顶为 Else，以便 EndIf 知道要处理它
                stack[-1] = (i, 'else')

            # --- 逻辑块结束 ---
            elif step.type == 'block_end':
                if not stack: continue
                start_idx, start_type = stack.pop()
                
                if step.action == 'end_if':
                    if start_type == 'if':
                        # 简单的 If..EndIf：If 失败直接跳到 EndIf 后面
                        self.structure_map[start_idx] = i 
                    elif start_type == 'else':
                        # If..Else..EndIf
                        # 1. 找到 Else 对应的 If (这一步在运行时做比较难，不如这里存好)
                        # 实际上，上面的 structure_map[if_idx] = else_idx 已经存了
                        # 这里只需要记录: Else 执行完 -> 跳到 EndIf 后面
                        self.structure_map[start_idx] = i
                        
                elif step.action == 'end_loop':
                    if start_type == 'loop':
                        # Loop End -> 跳回 Loop Start
                        self.structure_map[i] = start_idx
                        # Loop Start 失败 -> 跳到 Loop End 后面
                        self.structure_map[start_idx] = i

    def _calculate_adaptive_interval(self, fail_count, base_interval, region):
        adaptive = base_interval
        if fail_count > 20: adaptive = 2.0
        elif fail_count > 5: adaptive = 1.0
        if self.ctx.is_screen_static(region, threshold=10.0): adaptive = max(adaptive, 1.5)
        else: adaptive = min(adaptive, 0.5)
        return adaptive

    def execute_loop(self):
        if not self.steps: time.sleep(1); return
        
        label_map = {s.label: i for i, s in enumerate(self.steps) if s.label}
        step_idx = 0
        
        while step_idx < len(self.steps) and self.ctx.is_running:
            step = self.steps[step_idx]
            step_name = step.label if step.label else f"行 {step_idx + 1}"
            if hasattr(self.ctx, 'signal_highlight_row'): self.ctx.signal_highlight_row.emit(step_idx)

            # 检查步骤是否启用
            if not step.enabled:
                step_idx += 1; continue

            # ==============================
            # [新增] 1. Python 代码执行
            # ==============================
            if step.type == 'code':
                self.ctx.log_throttled(f"🐍 [{step_name}] 执行代码")
                self._handle_python_code(step)
                if self._check_global_stop(): return
                step_idx += 1; continue

            # ==============================
            # [新增] 2. 结构化逻辑控制 (If/Loop)
            # ==============================
            if step.type == 'block_start':
                condition_met = self.ctx._eval_condition(step.condition_expr)
                
                if step.action == 'if':
                    self.ctx.log_throttled(f"🤔 [{step_name}] IF判断: {step.condition_expr} -> {condition_met}")
                    if condition_met:
                        step_idx += 1 # 进入 IF 块
                    else:
                        # 跳转到 Else 或 EndIf
                        target = self.structure_map.get(step_idx, step_idx) # 如果没匹配到，就原地不动(容错)
                        step_idx = target + 1 if target != step_idx else step_idx + 1
                    continue
                
                elif step.action == 'loop':
                    self.ctx.log_throttled(f"🔄 [{step_name}] WHILE循环: {step.condition_expr} -> {condition_met}")
                    if condition_met:
                        step_idx += 1 # 进入 Loop
                    else:
                        # 跳出循环，去 EndLoop 后面
                        target = self.structure_map.get(step_idx, step_idx)
                        step_idx = target + 1
                    continue

            elif step.type == 'else':
                # 能执行到 Else 这一行，说明上面的 IF 是成立并执行完了
                # 所以 Else 块应该被跳过，直接去 EndIf 后面
                target = self.structure_map.get(step_idx, step_idx)
                step_idx = target + 1
                continue

            elif step.type == 'block_end':
                if step.action == 'end_loop':
                    # 回到 Loop Start 重新判断
                    target = self.structure_map.get(step_idx, step_idx)
                    step_idx = target
                else:
                    step_idx += 1
                continue
            # ==============================

            # 3. 前置条件检查 (旧版单行条件)
            if not self.ctx._eval_condition(step.condition_expr):
                step_idx += 1; continue

            # --- 直接动作类 ---
            if step.type == 'wait':
                self.ctx.log_throttled(f"⏳ [{step_name}] 等待 {step.wait_min}s")
                self.ctx.smart_sleep(step.wait_min)
                step_idx += 1; continue
            
            if step.type == 'var' or step.action == 'var_op':
                self._handle_var_op(step, step_name)
                if self._check_global_stop(): return
                step_idx += 1; continue

            if step.type == 'click':
                self.ctx.log_throttled(f"🖱️ [{step_name}] 区域点击")
                self._handle_click_step(step)
                self._update_step_variable(step)
                if self._check_global_stop(): return
                step_idx += 1; continue

            if step.type == 'swipe':
                self.ctx.log_throttled(f"↔️ [{step_name}] 拖拽滑动")
                self._handle_swipe_step(step)
                self._update_step_variable(step)
                if self._check_global_stop(): return
                step_idx += 1; continue

            # --- 特殊逻辑：子程序 ---
            if step.type == 'subroutine':
                self.ctx.log_throttled(f"🔄 [{step_name}] 调用子程序: {step.path}")
                self._handle_subroutine(step)
                step_idx += 1; continue

            # --- 搜索匹配类 (Image, OCR, Color) ---
            found_loc = None
            found_rect = None 
            start_search_time = time.time()
            fail_seq = 0
            self.ctx.log_throttled(f"🔍 [{step_name}] 匹配中...")
            
            search_area = step.region or self.cfg.search_region
            if search_area and hasattr(self.ctx, 'signal_draw_debug'):
                x, y, x2, y2 = search_area
                self.ctx.signal_draw_debug.emit(x, y, x2-x, y2-y, "#00FFFF")

            while self.ctx.is_running:
                if step.type == 'image': 
                    found_loc, found_rect = self._search_image(step, step_idx)
                elif step.type == 'ocr': 
                    found_loc, found_rect = self._handle_ocr_search(step, step_idx)
                    if step.action == 'read_store': break 
                elif step.type == 'color':
                    found_loc, found_rect = self._search_color(step)

                if found_loc or (time.time() - start_search_time) > step.timeout:
                    break
                
                fail_seq += 1
                iv = self._calculate_adaptive_interval(fail_seq, self.cfg.scan_interval, step.region)
                if not self.ctx.smart_sleep(iv): break

            if found_loc:
                self.ctx.log_throttled(f"🎯 [{step_name}] 命中 @ {found_loc}")
                if found_rect and hasattr(self.ctx, 'signal_draw_debug'):
                    self.ctx.signal_draw_debug.emit(*found_rect, "#00FF00")

                self._update_step_variable(step)
                if self._check_global_stop(): return

                if step.action != 'condition':
                    self.ctx.smart_sleep(random.uniform(step.wait_min, step.wait_max))
                    self.ctx.execute_action(step.key_action, found_loc[0] + step.offset_x, found_loc[1] + step.offset_y, self.cfg.jitter)
                    if step.extra: self.ctx.execute_extra_clicks(force_run=True)
                
                if step.post_wait > 0: self.ctx.smart_sleep(step.post_wait)
                
                if step.action == 'jump' and step.jump_label in label_map:
                    step_idx = label_map[step.jump_label]; continue
                
                step_idx += 1
            else:
                if step.jump_fail_label and step.jump_fail_label in label_map:
                    self.ctx.log(f"⚠️ [{step_name}] 匹配超时，跳转至: {step.jump_fail_label}")
                    step_idx = label_map[step.jump_fail_label]
                    continue

                step_idx = step_idx + 2 if step.action == 'condition' else step_idx + 1

        if self.steps == self.cfg.vision_steps:
            self.ctx.increment_count()

    def _handle_python_code(self, step):
        """ [新增] 执行自定义 Python 代码 """
        if not step.code: return
        try:
            # 注入上下文变量
            # vars: 读写变量
            # log: 打印日志
            # click: 点击函数 click(x, y)
            # sleep: 等待 sleep(s)
            
            def safe_log(msg): self.ctx.log(str(msg))
            def safe_click(x, y): self.ctx.execute_action('left', x, y)
            def safe_sleep(s): time.sleep(s)
            
            context = {
                'vars': self.ctx.variables,
                'log': safe_log,
                'print': safe_log,
                'click': safe_click,
                'sleep': safe_sleep,
                'math': math,
                'random': random
            }
            
            exec(step.code, {"__builtins__": None}, context)
            
        except Exception as e:
            self.ctx.log(f"❌ 代码执行错误: {e}")

    def _update_step_variable(self, step):
        target_var = None
        if step.count_var: target_var = step.count_var
        elif step.assign_var and step.action not in ['read_store', 'var_op'] and step.type not in ['var']:
            target_var = step.assign_var
        
        if target_var:
            current_val = self.ctx.variables.get(target_var, 0)
            try: current_val = float(current_val)
            except: current_val = 0
            new_val = current_val + 1
            self.ctx.variables[target_var] = new_val
            self.ctx.log(f"🔢 变量计数: {target_var} = {int(new_val)}")

    def _check_global_stop(self):
        if self.cfg.vision_stop_expr and self.ctx._eval_condition(self.cfg.vision_stop_expr):
            self.ctx.stop_reason = "任务完成 (视觉停止条件)"; self.ctx.log("🛑 视觉全局停止条件触发")
            self.ctx.is_running = False
            return True
        return False

    def _handle_subroutine(self, step):
        if not step.path or not os.path.exists(step.path):
            self.ctx.log(f"❌ 子程序文件不存在: {step.path}"); return
        try:
            with open(step.path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            sub_steps = []
            for s in data.get('vision_steps', []):
                valid_keys = VisionStep.__dataclass_fields__.keys()
                filtered = {k: v for k, v in s.items() if k in valid_keys}
                sub_steps.append(VisionStep(**filtered))
            sub_executor = VisionExecutor(self.ctx, sub_steps)
            sub_executor.execute_loop()
        except Exception as e:
            self.ctx.log(f"❌ 执行子程序出错: {e}")

    def _handle_click_step(self, step):
        count = getattr(step, 'count', 1)
        for i in range(count):
            if not self.ctx.is_running: break
            tx = random.randint(min(step.x1, step.x2), max(step.x1, step.x2))
            ty = random.randint(min(step.y1, step.y2), max(step.y1, step.y2))
            self.ctx.smart_sleep(random.uniform(step.wait_min, step.wait_max))
            self.ctx.execute_action(getattr(step, 'btn', 'left'), tx, ty, self.cfg.jitter)
            if count > 1: time.sleep(0.1)
        if step.post_wait > 0: self.ctx.smart_sleep(step.post_wait)

    def _handle_swipe_step(self, step):
        self.ctx.smart_sleep(random.uniform(step.wait_min, step.wait_max))
        dist = int(((step.x1 - step.x2)**2 + (step.y1 - step.y2)**2)**0.5)
        self.ctx.log_throttled(f"  ↔️ 轨迹: ({step.x1}, {step.y1}) ➔ ({step.x2}, {step.y2})")
        try:
            if self.cfg.input_method == 'adb':
                from core.adb_manager import AdbManager
                AdbManager().swipe(self.cfg.adb_device_id, step.x1, step.y1, step.x2, step.y2, duration=800)
            elif self.cfg.input_method == 'win32':
                import win32api, win32con, win32gui
                hwnd = getattr(self.ctx, 'current_hwnd', None)
                if not hwnd:
                    from core.window_manager import WindowManager
                    hwnd = WindowManager.find_window(self.cfg.target_window_title)
                if hwnd:
                    try: win32gui.SetForegroundWindow(hwnd); time.sleep(0.05)
                    except: pass
                    def make_lp(x, y): return (int(y) << 16) | (int(x) & 0xFFFF)
                    win32api.SendMessage(hwnd, win32con.WM_LBUTTONDOWN, win32con.MK_LBUTTON, make_lp(step.x1, step.y1))
                    time.sleep(0.2) 
                    move_steps = max(20, int(dist / 15)) 
                    for i in range(1, move_steps + 1):
                        curr_x = int(step.x1 + (step.x2 - step.x1) * i / move_steps)
                        curr_y = int(step.y1 + (step.y2 - step.y1) * i / move_steps)
                        win32api.SendMessage(hwnd, win32con.WM_MOUSEMOVE, win32con.MK_LBUTTON, make_lp(curr_x, curr_y))
                        time.sleep(0.02)
                    time.sleep(0.1)
                    win32api.SendMessage(hwnd, win32con.WM_LBUTTONUP, 0, make_lp(step.x2, step.y2))
            elif self.cfg.input_method == 'hardware':
                from core.hardware import HardwareDriver
                HardwareDriver.drag(step.x1, step.y1, step.x2, step.y2)
        except Exception as e:
            self.ctx.log_throttled(f"❌ 滑动执行异常: {e}")
        if step.post_wait > 0: self.ctx.smart_sleep(step.post_wait)

    def _handle_var_op(self, step, step_name):
        try:
            var_name = step.assign_var
            if not var_name: return
            op, val_str = step.var_op, step.var_val
            val = float(val_str or 0); old_val = self.ctx.variables.get(var_name, 0)
            if op == '=': self.ctx.variables[var_name] = val
            elif op == '+=': self.ctx.variables[var_name] = old_val + val
            elif op == '-=': self.ctx.variables[var_name] = old_val - val
            self.ctx.log(f"🧮 [{step_name}] 变量更新: {var_name} ({old_val} -> {self.ctx.variables[var_name]})")
        except: pass

    def _handle_ocr_search(self, step, idx):
        if step.action == 'read_store':
            data, _ = self._get_ocr_data_with_cache(step.region, idx)
            content = " ".join([line[1] for line in data if line[2] > 0.6])
            if content and step.assign_var:
                num_match = re.search(r'[\d\.]+', content)
                val = float(num_match.group()) if num_match else content
                self.ctx.variables[step.assign_var] = val
                self.ctx.runtime_ocr_memory = content
                self.ctx.log(f"📖 OCR读取: {step.assign_var} = {val}")
            return None, None
        target = self.ctx.runtime_ocr_memory if step.action == 'find_stored' else step.ocr_text
        if not target: return None, None
        data, (ox, oy) = self._get_ocr_data_with_cache(step.region, idx)
        for line in data:
            if line[2] > 0.6:
                match = re.search(target, line[1]) if step.use_regex else (target in line[1])
                if match:
                    box = line[0]
                    cx, cy = int(ox + (box[0][0]+box[2][0])/2), int(oy + (box[0][1]+box[2][1])/2)
                    bx, by = int(ox + box[0][0]), int(oy + box[0][1])
                    bw, bh = int(box[2][0] - box[0][0]), int(box[2][1] - box[0][1])
                    return (cx, cy), (bx, by, bw, bh)
        return None, None

    def _get_ocr_data_with_cache(self, region, idx):
        img, offset = self.ctx.get_screen_slice_with_offset(region or self.cfg.search_region)
        if img is None: return [], (0, 0)
        curr_hash = hashlib.md5(cv2.resize(img, (50, 50))).hexdigest()
        if self.last_screen_hash.get(idx) == curr_hash: return self.last_ocr_raw_data.get(idx, []), offset
        engine = OCRService.get_engine()
        if not engine: return [], offset
        try:
            res, _ = engine(cv2.cvtColor(img, cv2.COLOR_BGRA2RGB))
            self.last_screen_hash[idx] = curr_hash; self.last_ocr_raw_data[idx] = res or []
            return self.last_ocr_raw_data[idx], offset
        except: return [], offset

    def _search_image(self, step, idx):
        template = self.image_cache.get(step.path)
        if template is None: return None, None
        th, tw = template.shape[:2]
        if idx in self.step_last_pos:
            lx, ly = self.step_last_pos[idx]; pad = 60
            local_region = (lx - pad, ly - pad, lx + tw + pad, ly + th + pad)
            img = self.ctx.get_screen_slice(local_region)
            if img is not None:
                sh, sw = img.shape[:2]
                if sh >= th and sw >= tw:
                    res = cv2.matchTemplate(cv2.cvtColor(img, cv2.COLOR_BGRA2BGR), template, cv2.TM_CCOEFF_NORMED)
                    _, mv, _, ml = cv2.minMaxLoc(res)
                    if mv >= step.conf: 
                        cx, cy = local_region[0] + ml[0] + tw // 2, local_region[1] + ml[1] + th // 2
                        rx, ry = local_region[0] + ml[0], local_region[1] + ml[1]
                        return (cx, cy), (rx, ry, tw, th)
        img, (ox, oy) = self.ctx.get_screen_slice_with_offset(step.region or self.cfg.search_region)
        if img is None: return None, None
        sh, sw = img.shape[:2]
        if sh < th or sw < tw: return None, None
        res = cv2.matchTemplate(cv2.cvtColor(img, cv2.COLOR_BGRA2BGR), template, cv2.TM_CCOEFF_NORMED)
        _, max_v, _, max_l = cv2.minMaxLoc(res)
        if max_v >= step.conf:
            cx, cy = ox + max_l[0] + tw // 2, oy + max_l[1] + th // 2
            rx, ry = ox + max_l[0], oy + max_l[1]
            self.step_last_pos[idx] = (cx, cy)
            return (cx, cy), (rx, ry, tw, th)
        return None, None

    def _search_color(self, step):
        try:
            if step.x1 == 0 and step.y1 == 0 and step.path and "," in step.path:
                 parts = step.path.split(',')
                 tx, ty = int(parts[0]), int(parts[1])
            else:
                 tx, ty = step.x1, step.y1
            target_rgb = (0,0,0)
            color_str = step.ocr_text or ""
            if color_str.startswith('#'):
                c = color_str.lstrip('#')
                if len(c) == 6:
                    target_rgb = tuple(int(c[i:i+2], 16) for i in (0, 2, 4))
            elif ',' in color_str:
                target_rgb = tuple(map(int, color_str.split(',')))
            if not self.ctx.sct: self.ctx.sct = __import__('mss').mss()
            monitor = {'top': ty, 'left': tx, 'width': 1, 'height': 1}
            pix = self.ctx.sct.grab(monitor).pixel(0, 0) 
            diff = sum(abs(p - t) for p, t in zip(pix, target_rgb))
            tolerance = (1.0 - step.conf) * 255 * 3 
            if diff <= tolerance:
                return (tx, ty), (tx-5, ty-5, 10, 10)
        except Exception: pass
        return None, None