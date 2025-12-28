#--- START OF FILE gui/tabs/vision_tab.py ---
import os
import logging
import win32gui
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, 
    QTableWidget, QTableWidgetItem, QHeaderView, QComboBox, 
    QSpinBox, QDoubleSpinBox, QCheckBox, QLineEdit, QGroupBox, 
    QMenu, QAbstractItemView, QFileDialog, QMessageBox, QColorDialog,
    QDialog, QFormLayout, QDialogButtonBox, QPlainTextEdit, QFrame
)
from PyQt6.QtCore import Qt, pyqtSlot, pyqtSignal
from PyQt6.QtGui import QColor, QAction, QBrush, QKeySequence, QShortcut, QUndoStack, QUndoCommand, QFont
from config.models import VisionStep
from gui.widgets import RegionPreviewWindow
from gui.overlay import DebugOverlay

# ==========================================
# 0. 撤销/重做命令类
# ==========================================
class VisionStateCommand(QUndoCommand):
    def __init__(self, tab, old_state, new_state, description):
        super().__init__(description)
        self.tab = tab
        self.old_state = old_state
        self.new_state = new_state
    def redo(self): self.tab.restore_snapshot(self.new_state)
    def undo(self): self.tab.restore_snapshot(self.old_state)

# ==========================================
# 1. 变量编辑器对话框
# ==========================================
class VariableEditorDialog(QDialog):
    def __init__(self, raw_string="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("🔧 变量配置"); self.setFixedWidth(350)
        parts = raw_string.split('|')
        self.assign = parts[0] if len(parts) > 0 else ""; self.count = parts[1] if len(parts) > 1 else ""
        self.op = parts[2] if len(parts) > 2 else "="; self.val = parts[3] if len(parts) > 3 else ""
        layout = QVBoxLayout(self)
        grp_assign = QGroupBox("🧮 赋值与运算"); f_assign = QFormLayout()
        self.ed_assign = QLineEdit(self.assign); self.ed_assign.setPlaceholderText("例如: round"); f_assign.addRow("变量名:", self.ed_assign)
        l_op = QHBoxLayout(); self.cb_op = QComboBox(); self.cb_op.addItems(["=", "+=", "-=", "*=", "/="]); self.cb_op.setCurrentText(self.op if self.op else "=")
        self.ed_val = QLineEdit(self.val); self.ed_val.setPlaceholderText("数值 或 变量名"); l_op.addWidget(self.cb_op); l_op.addWidget(self.ed_val)
        f_assign.addRow("操作:", l_op); grp_assign.setLayout(f_assign); layout.addWidget(grp_assign)
        grp_count = QGroupBox("🔢 独立计数器 (可选)"); f_count = QFormLayout()
        self.ed_count = QLineEdit(self.count); self.ed_count.setPlaceholderText("例如: total_kill"); f_count.addRow("计数变量:", self.ed_count)
        grp_count.setLayout(f_count); layout.addWidget(grp_count)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept); btns.rejected.connect(self.reject); layout.addWidget(btns)
    def get_result(self):
        a = self.ed_assign.text().strip(); c = self.ed_count.text().strip(); o = self.cb_op.currentText(); v = self.ed_val.text().strip()
        if a and not v and o == "=" and not c: return a
        return f"{a}|{c}|{o}|{v}"

# ==========================================
# 2. Python 代码编辑器
# ==========================================
class CodeEditorDialog(QDialog):
    def __init__(self, code="", parent=None):
        super().__init__(parent)
        self.setWindowTitle("🐍 Python 代码编辑")
        self.resize(500, 400)
        layout = QVBoxLayout(self)
        self.editor = QPlainTextEdit()
        self.editor.setPlainText(code)
        font = QFont("Consolas", 10); font.setStyleHint(QFont.StyleHint.Monospace)
        self.editor.setFont(font)
        self.editor.setPlaceholderText("# 在此输入 Python 代码\n# 可用变量: vars['name'], log('msg'), click(x,y), sleep(s)")
        layout.addWidget(self.editor)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept); btns.rejected.connect(self.reject); layout.addWidget(btns)
    def get_code(self): return self.editor.toPlainText()

# ==========================================
# 3. 支持拖拽的表格 (关键修复点)
# ==========================================
class DraggableTableWidget(QTableWidget):
    rowsMoved = pyqtSignal(int, int) 
    def __init__(self):
        super().__init__()
        self.setDragEnabled(True); self.setAcceptDrops(True); self.setViewportMargins(0, 0, 0, 0)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove); self.setDragDropOverwriteMode(False)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    def dropEvent(self, event):
        if not event.source() == self: return
        source_rows = sorted(set(item.row() for item in self.selectedItems()))
        if not source_rows: return
        source_row = source_rows[0]; target_index = self.indexAt(event.position().toPoint())
        target_row = target_index.row()
        if target_row == -1: target_row = self.rowCount() - 1 
        if source_row != target_row: self.rowsMoved.emit(source_row, target_row); event.accept()
        else: event.ignore()

# ==========================================
# 4. 主界面类 VisionTab
# ==========================================
class VisionTab(QWidget):
    # 类型映射
    TYPE_MAP = {
        "图片匹配": "image", "文字识别": "ocr", "区域点击": "click", 
        "强制等待": "wait", "变量操作": "var", "鼠标滑动": "swipe",
        "调用子程序": "subroutine", "颜色匹配": "color",
        "🐍 Python代码": "code", "🔷 逻辑块(Start)": "block_start", "🔻 逻辑块(End)": "block_end", "🔀 Else": "else"
    }
    TYPE_MAP_REV = {v: k for k, v in TYPE_MAP.items()}
    ACT_MAP = {
        "点击目标": "click", "条件跳转": "condition", "成功跳转": "jump", 
        "读取内容": "read_store", "搜索记忆": "find_stored", 
        "执行等待": "wait", "变量运算": "var_op",
        "IF 判断": "if", "While 循环": "loop", "End IF": "end_if", "End Loop": "end_loop"
    }
    ACT_MAP_REV = {v: k for k, v in ACT_MAP.items()}

    def __init__(self, main_window_logger=None, snipping_tool=None):
        super().__init__()
        self.logger = main_window_logger
        self.snipping_tool = snipping_tool
        self.search_region = None
        self.editing_row = None 
        self.undo_stack = QUndoStack(self)
        self.is_restoring = False

        self.COL_EN = 0; self.COL_LABEL = 1; self.COL_TYPE = 2; self.COL_TARGET = 3; self.COL_ACT = 4; self.COL_REG = 5; self.COL_OFF = 6; self.COL_CONF = 7; self.COL_TO = 8; self.COL_WAIT = 9; self.COL_POST = 10; self.COL_JUMP = 11; self.COL_FAIL = 12; self.COL_VAR = 13; self.COL_COND = 14; self.COL_EXTRA = 15; self.COL_OP = 16
        
        self.overlay = DebugOverlay()
        self.spy_window = None
        
        self.init_ui()
        
        if self.snipping_tool:
            self.snipping_tool.signal_snip_finished.connect(self.on_snip_image_finished)
            self.snipping_tool.signal_region_selected.connect(self.on_region_selected)

    def init_ui(self):
        layout = QVBoxLayout(self)
        top_bar = QHBoxLayout()
        btn_reg = QPushButton("🔳 设定全局搜索区域"); btn_reg.clicked.connect(lambda: self.snipping_tool.start_snip('global_region'))
        top_bar.addWidget(btn_reg); self.lbl_region_info = QLabel("范围: 全屏"); top_bar.addWidget(self.lbl_region_info)
        
        # UI 探测器按钮
        btn_spy = QPushButton("🕵️ UI 探测")
        btn_spy.setToolTip("打开 UI 探测器 (Spy Tool)")
        btn_spy.clicked.connect(self.open_spy_tool)
        top_bar.addWidget(btn_spy)
        
        self.chk_debug = QCheckBox("👁️ 开启调试显示"); top_bar.addWidget(self.chk_debug)
        top_bar.addStretch()
        
        self.btn_undo = QPushButton("↩️"); self.btn_undo.setFixedWidth(40); self.btn_undo.clicked.connect(self.undo_stack.undo); self.btn_undo.setEnabled(False)
        self.btn_redo = QPushButton("↪️"); self.btn_redo.setFixedWidth(40); self.btn_redo.clicked.connect(self.undo_stack.redo); self.btn_redo.setEnabled(False)
        self.undo_stack.canUndoChanged.connect(self.btn_undo.setEnabled); self.undo_stack.canRedoChanged.connect(self.btn_redo.setEnabled)
        top_bar.addWidget(self.btn_undo); top_bar.addWidget(self.btn_redo)
        
        btn_add = QPushButton("➕ 添加步骤"); btn_add.clicked.connect(lambda: self.record_action(lambda: self.add_blank_step(), "添加步骤"))
        top_bar.addWidget(btn_add)
        layout.addLayout(top_bar)

        self.table = DraggableTableWidget()
        headers = ["启用", "标签", "类型", "内容", "动作", "范围", "偏移", "置信", "超时", "等待", "休眠", "成功跳转", "失败跳转", "变量", "条件", "额外", "操作"]
        self.table.setColumnCount(len(headers)); self.table.setHorizontalHeaderLabels(headers)
        self.table.rowsMoved.connect(self.on_rows_moved_by_drag)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.show_context_menu)
        self.table.itemDoubleClicked.connect(self.on_table_item_double_clicked)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        self.table.horizontalHeader().setSectionResizeMode(self.COL_TARGET, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)

        self.shortcut_undo = QShortcut(QKeySequence("Ctrl+Z"), self); self.shortcut_undo.activated.connect(self.undo_stack.undo)
        self.shortcut_redo = QShortcut(QKeySequence("Ctrl+Shift+Z"), self); self.shortcut_redo.activated.connect(self.undo_stack.redo)
        self.shortcut_del = QShortcut(QKeySequence("Delete"), self.table); self.shortcut_del.activated.connect(lambda: self.record_action(self.delete_current_row, "删除步骤"))
        self.shortcut_dup = QShortcut(QKeySequence("Ctrl+D"), self.table); self.shortcut_dup.activated.connect(lambda: self.record_action(self.copy_step, "复制步骤"))

        grp_global = QGroupBox("视觉逻辑全局设置")
        l_ex = QVBoxLayout(grp_global); h1 = QHBoxLayout()
        self.chk_ex_en = QCheckBox("启用全局额外点击"); h1.addWidget(self.chk_ex_en)
        self.ed_stop_expr = QLineEdit(); self.ed_stop_expr.setPlaceholderText("全局停止表达式 (例如: round >= 100)"); h1.addWidget(QLabel("全局停止:")); h1.addWidget(self.ed_stop_expr); l_ex.addLayout(h1)
        h2 = QHBoxLayout(); self.sp_ex_x1 = QSpinBox(); self.sp_ex_x2 = QSpinBox(); self.sp_ex_y1 = QSpinBox(); self.sp_ex_y2 = QSpinBox()
        for s in [self.sp_ex_x1, self.sp_ex_x2, self.sp_ex_y1, self.sp_ex_y2]: s.setRange(-9999, 9999)
        h2.addWidget(QLabel("额外点击 X:")); h2.addWidget(self.sp_ex_x1); h2.addWidget(self.sp_ex_x2); h2.addWidget(QLabel(" Y:")); h2.addWidget(self.sp_ex_y1); h2.addWidget(self.sp_ex_y2); l_ex.addLayout(h2)
        h3 = QHBoxLayout(); self.sp_ex_int_min = QDoubleSpinBox(); self.sp_ex_int_max = QDoubleSpinBox(); self.sp_ex_int_min.setValue(1.0); self.sp_ex_int_max.setValue(2.0); self.cb_ex_btn = QComboBox(); self.cb_ex_btn.addItems(["left", "right"]); self.sp_ex_cnt = QSpinBox(); self.sp_ex_cnt.setValue(1)
        h3.addWidget(QLabel("间隔:")); h3.addWidget(self.sp_ex_int_min); h3.addWidget(self.sp_ex_int_max); h3.addWidget(QLabel(" 按键:")); h3.addWidget(self.cb_ex_btn); h3.addWidget(QLabel(" 次数:")); h3.addWidget(self.sp_ex_cnt)
        l_ex.addLayout(h3); layout.addWidget(grp_global)

    def open_spy_tool(self):
        # 延迟导入以避免循环依赖
        from gui.spy_tool import UISpyWindow
        if not self.spy_window: self.spy_window = UISpyWindow()
        self.spy_window.show(); self.spy_window.raise_(); self.spy_window.activateWindow()

    def create_snapshot(self): return [self.get_row_vision_step(r) for r in range(self.table.rowCount())]
    def restore_snapshot(self, steps):
        self.is_restoring = True; self.table.setRowCount(0)
        for step in steps: self.add_blank_step(step)
        self.is_restoring = False
    def record_action(self, func, description="操作"):
        if self.is_restoring: func(); return
        old_state = self.create_snapshot(); func(); new_state = self.create_snapshot()
        if old_state != new_state: self.undo_stack.push(VisionStateCommand(self, old_state, new_state, description))

    def connect_worker(self, worker):
        try: worker.signal_draw_debug.connect(self.on_debug_signal); self.logger.append("✅ 调试信号已连接")
        except: pass
    @pyqtSlot(int, int, int, int, str)
    def on_debug_signal(self, x, y, w, h, color_hex):
        if self.chk_debug.isChecked(): 
            c = QColor(color_hex) if QColor(color_hex).isValid() else Qt.GlobalColor.green
            self.overlay.show_rect(x, y, w, h, c)

    def on_rows_moved_by_drag(self, source, target):
        def move_logic():
            step_data = self.get_row_vision_step(source); self.table.blockSignals(True)
            self.table.removeRow(source); self.table.insertRow(target); self.update_row_from_step(target, step_data); self.table.selectRow(target); self.table.blockSignals(False)
        self.record_action(move_logic, "拖拽排序")

    @pyqtSlot(QTableWidgetItem)
    def on_table_item_double_clicked(self, item):
        row = item.row(); col = item.column(); self.table.selectRow(row)
        def update_item_text(new_text): item.setText(new_text)
        cb_type = self.table.cellWidget(row, self.COL_TYPE).findChild(QComboBox)
        if not cb_type: return
        t_en = self.TYPE_MAP.get(cb_type.currentText())

        if col == self.COL_VAR:
            current_val = item.text(); dlg = VariableEditorDialog(current_val, self)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                new_val = dlg.get_result()
                if current_val != new_val: self.record_action(lambda: update_item_text(new_val), "修改变量")
            return

        if col == self.COL_TARGET:
            if t_en == 'code': 
                dlg = CodeEditorDialog(item.text(), self)
                if dlg.exec() == QDialog.DialogCode.Accepted:
                    new_code = dlg.get_code()
                    if item.text() != new_code: self.record_action(lambda: update_item_text(new_code), "修改代码")
            elif t_en == 'image':
                msg = QMessageBox(self); msg.setWindowTitle("设置图片"); msg.setText("选择方式：")
                btn_file = msg.addButton("📂 文件", QMessageBox.ButtonRole.AcceptRole)
                btn_snip = msg.addButton("✂️ 截图", QMessageBox.ButtonRole.ActionRole)
                msg.addButton("取消", QMessageBox.ButtonRole.RejectRole); msg.exec()
                if msg.clickedButton() == btn_file:
                    fp, _ = QFileDialog.getOpenFileName(self, "选图", "", "Images (*.png *.jpg *.bmp)")
                    if fp and fp != item.text(): self.record_action(lambda: update_item_text(fp), "选择图片")
                elif msg.clickedButton() == btn_snip:
                    self.editing_row = row; self.snipping_tool.start_snip()
            elif t_en in ['click', 'swipe', 'color']: self.snipping_tool.start_snip('step_region')
            elif t_en == 'subroutine':
                fp, _ = QFileDialog.getOpenFileName(self, "选择子程序", "", "JSON (*.json)")
                if fp: self.record_action(lambda: update_item_text(fp), "选择子程序")
        
        elif col == self.COL_REG:
            if t_en in ['image', 'ocr']: self.snipping_tool.start_snip('step_region')

    def add_blank_step(self, step=None):
        r = self.table.rowCount(); self.table.insertRow(r)
        if not step: step = VisionStep()
        self.update_row_from_step(r, step)

    def _set_cell_widget(self, r, c, w):
        container = QWidget(); l = QHBoxLayout(container); l.setContentsMargins(2,2,2,2); l.setAlignment(Qt.AlignmentFlag.AlignCenter); l.addWidget(w); self.table.setCellWidget(r, c, container)

    def on_row_type_changed(self, r):
        cb_t = self.table.cellWidget(r, self.COL_TYPE).findChild(QComboBox)
        if not cb_t: return
        t_en = self.TYPE_MAP.get(cb_t.currentText()); act_cb = self.table.cellWidget(r, self.COL_ACT).findChild(QComboBox)
        v_ws = [self.table.cellWidget(r, self.COL_OFF), self.table.cellWidget(r, self.COL_CONF), self.table.cellWidget(r, self.COL_TO)]
        for w in v_ws + [self.table.cellWidget(r, self.COL_WAIT), act_cb]: w.setEnabled(True)
        
        if t_en == 'block_start':
            act_cb.clear(); act_cb.addItems(["IF 判断", "While 循环"]); act_cb.setEnabled(True)
            for w in v_ws: w.setEnabled(False) 
        elif t_en == 'block_end':
            act_cb.clear(); act_cb.addItems(["End IF", "End Loop"]); act_cb.setEnabled(True)
            for w in v_ws: w.setEnabled(False)
        elif t_en == 'else':
            act_cb.clear(); act_cb.addItem("Else"); act_cb.setEnabled(False)
            for w in v_ws: w.setEnabled(False)
        elif t_en == 'code':
            act_cb.setEnabled(False)
            for w in v_ws: w.setEnabled(False)
        elif t_en == 'var':
            act_cb.clear(); act_cb.addItem("变量运算"); act_cb.setEnabled(False)
            for w in v_ws + [self.table.cellWidget(r, self.COL_WAIT)]: w.setEnabled(False)
        elif t_en == 'wait':
            act_cb.clear(); act_cb.addItem("执行等待"); act_cb.setEnabled(False)
            for w in v_ws: w.setEnabled(False)
        elif t_en in ['click', 'swipe']:
            act_cb.clear(); act_cb.addItem("点击目标"); act_cb.setEnabled(False)
            for w in [self.table.cellWidget(r, self.COL_CONF), self.table.cellWidget(r, self.COL_TO)]: w.setEnabled(False)
        elif t_en == 'subroutine':
            act_cb.setEnabled(False); 
            for w in v_ws: w.setEnabled(False)
        elif t_en == 'color':
            self.table.cellWidget(r, self.COL_OFF).setEnabled(False)
        else: # image / ocr
            if act_cb.count() < 3: # 恢复默认 Action 列表
                act_cb.clear(); act_cb.addItems(list(self.ACT_MAP.keys()))

    def get_row_vision_step(self, r) -> VisionStep:
        try:
            s = VisionStep()
            s.enabled = self.table.cellWidget(r, self.COL_EN).findChild(QCheckBox).isChecked()
            s.label = self.table.item(r, self.COL_LABEL).text().strip() 
            t_cn = self.table.cellWidget(r, self.COL_TYPE).findChild(QComboBox).currentText()
            s.type = self.TYPE_MAP.get(t_cn, 'image')
            
            tgt = self.table.item(r, self.COL_TARGET).text() if self.table.item(r, self.COL_TARGET) else ""
            if s.type == 'code': s.code = tgt 
            elif s.type in ['image', 'subroutine']: s.path = tgt
            elif s.type == 'ocr': s.ocr_text = tgt
            elif s.type in ['click', 'swipe', 'color']:
                 if '-' in tgt: p1, p2 = tgt.split('-'); s.x1, s.y1 = map(int, p1.split(',')); s.x2, s.y2 = map(int, p2.split(','))
                 elif ',' in tgt: s.x1, s.y1 = map(int, tgt.split(','))
            
            s.action = self.ACT_MAP.get(self.table.cellWidget(r, self.COL_ACT).findChild(QComboBox).currentText(), 'click')
            reg_txt = self.table.item(r, self.COL_REG).text() if self.table.item(r, self.COL_REG) else ""
            if reg_txt: s.region = [int(x) for x in reg_txt.split(',')]
            off_w = self.table.cellWidget(r, self.COL_OFF); s.offset_x = off_w.findChildren(QSpinBox)[0].value(); s.offset_y = off_w.findChildren(QSpinBox)[1].value()
            s.conf = self.table.cellWidget(r, self.COL_CONF).findChild(QDoubleSpinBox).value(); s.timeout = self.table.cellWidget(r, self.COL_TO).findChild(QSpinBox).value()
            wait_w = self.table.cellWidget(r, self.COL_WAIT); s.wait_min = wait_w.findChildren(QDoubleSpinBox)[0].value(); s.wait_max = wait_w.findChildren(QDoubleSpinBox)[1].value()
            s.post_wait = self.table.cellWidget(r, self.COL_POST).findChild(QDoubleSpinBox).value()
            s.jump_label = self.table.item(r, self.COL_JUMP).text() if self.table.item(r, self.COL_JUMP) else ""
            s.jump_fail_label = self.table.item(r, self.COL_FAIL).text() if self.table.item(r, self.COL_FAIL) else ""
            
            var_text = self.table.item(r, self.COL_VAR).text() if self.table.item(r, self.COL_VAR) else ""
            v = var_text.split('|')
            s.assign_var = v[0] if len(v) > 0 else ""
            s.count_var = v[1] if len(v) > 1 else ""
            s.var_op = v[2] if len(v) > 2 and v[2] else "=" 
            s.var_val = v[3] if len(v) > 3 else ""

            if s.type == 'color' and not s.ocr_text:
                if s.assign_var and s.assign_var.startswith('#'): s.ocr_text = s.assign_var

            s.condition_expr = self.table.item(r, self.COL_COND).text() if self.table.item(r, self.COL_COND) else ""; s.extra = self.table.cellWidget(r, self.COL_EXTRA).findChild(QCheckBox).isChecked()
            return s
        except: return VisionStep()

    def update_row_from_step(self, r, step: VisionStep):
        chk = QCheckBox(); chk.setChecked(step.enabled); self._set_cell_widget(r, self.COL_EN, chk)
        self.table.setItem(r, self.COL_LABEL, QTableWidgetItem(step.label))
        cb_t = QComboBox(); cb_t.addItems(list(self.TYPE_MAP.keys())); cb_t.setCurrentText(self.TYPE_MAP_REV.get(step.type, "图片匹配"))
        cb_t.currentTextChanged.connect(lambda: self.on_row_type_changed(r)); self._set_cell_widget(r, self.COL_TYPE, cb_t)
        
        txt = step.code if step.type == 'code' else (step.path if step.type in ['image', 'subroutine'] else (step.ocr_text or ""))
        if step.type in ['click', 'swipe']: txt = f"{step.x1},{step.y1}-{step.x2},{step.y2}"
        elif step.type == 'color': txt = f"{step.x1},{step.y1}"
        
        self.table.setItem(r, self.COL_TARGET, QTableWidgetItem(str(txt)))
        
        cb_a = QComboBox(); 
        if step.type == 'block_start': cb_a.addItems(["IF 判断", "While 循环"])
        elif step.type == 'block_end': cb_a.addItems(["End IF", "End Loop"])
        else: cb_a.addItems(list(self.ACT_MAP.keys()))
        
        cb_a.setCurrentText(self.ACT_MAP_REV.get(step.action, "点击目标")); self._set_cell_widget(r, self.COL_ACT, cb_a)
        
        self.table.setItem(r, self.COL_REG, QTableWidgetItem(",".join(map(str, step.region)) if step.region else ""))
        off_w = QWidget(); off_l = QHBoxLayout(off_w); off_l.setContentsMargins(0,0,0,0); sx = QSpinBox(); sx.setRange(-2000, 2000); sx.setValue(step.offset_x); sy = QSpinBox(); sy.setRange(-2000, 2000); sy.setValue(step.offset_y); off_l.addWidget(sx); off_l.addWidget(sy); self._set_cell_widget(r, self.COL_OFF, off_w)
        sf = QDoubleSpinBox(); sf.setRange(0, 1); sf.setSingleStep(0.05); sf.setValue(step.conf); self._set_cell_widget(r, self.COL_CONF, sf)
        st = QSpinBox(); st.setRange(0, 999); st.setValue(int(step.timeout)); self._set_cell_widget(r, self.COL_TO, st)
        wt = QWidget(); wl = QHBoxLayout(wt); wl.setContentsMargins(0,0,0,0); w1 = QDoubleSpinBox(); w1.setValue(step.wait_min); w2 = QDoubleSpinBox(); w2.setValue(step.wait_max); wl.addWidget(w1); wl.addWidget(w2); self._set_cell_widget(r, self.COL_WAIT, wt)
        sp = QDoubleSpinBox(); sp.setValue(step.post_wait); self._set_cell_widget(r, self.COL_POST, sp)
        self.table.setItem(r, self.COL_JUMP, QTableWidgetItem(step.jump_label)); 
        self.table.setItem(r, self.COL_FAIL, QTableWidgetItem(step.jump_fail_label)); 
        
        var_str = step.assign_var
        has_complex = bool(step.count_var) or (step.var_op and step.var_op != '=') or bool(step.var_val)
        if has_complex: var_str = f"{step.assign_var}|{step.count_var}|{step.var_op}|{step.var_val}".strip('|')
        self.table.setItem(r, self.COL_VAR, QTableWidgetItem(var_str))

        self.table.setItem(r, self.COL_COND, QTableWidgetItem(step.condition_expr)); ce = QCheckBox(); ce.setChecked(step.extra); self._set_cell_widget(r, self.COL_EXTRA, ce)
        btn = QPushButton("×"); btn.setFixedSize(25, 25); btn.clicked.connect(lambda: self.record_action(self.delete_current_row, "删除步骤")); self._set_cell_widget(r, self.COL_OP, btn)
        self.on_row_type_changed(r)

    def show_context_menu(self, pos):
        idx = self.table.indexAt(pos)
        if not idx.isValid(): return
        menu = QMenu(); u = QAction("⬆️ 上移", self); u.triggered.connect(lambda: self.record_action(self.move_up, "上移"))
        d = QAction("⬇️ 下移", self); d.triggered.connect(lambda: self.record_action(self.move_down, "下移"))
        c = QAction("📋 复制", self); c.triggered.connect(lambda: self.record_action(self.copy_step, "复制"))
        s = QAction("⇄ 交换起终点", self); s.triggered.connect(lambda: self.record_action(lambda: self.swap_coords(idx.row()), "交换坐标"))
        menu.addAction(u); menu.addAction(d); menu.addSeparator(); menu.addAction(c); menu.addAction(s)
        menu.exec(self.table.viewport().mapToGlobal(pos))

    def delete_current_row(self):
        r = self.table.currentRow()
        if r >= 0: self.table.removeRow(r)

    def swap_coords(self, r):
        txt = self.table.item(r, self.COL_TARGET).text()
        if '-' in txt:
            try: p1, p2 = txt.split('-'); self.table.item(r, self.COL_TARGET).setText(f"{p2}-{p1}")
            except: pass

    def move_up(self):
        r = self.table.currentRow(); 
        if r > 0: d1, d2 = self.get_row_vision_step(r), self.get_row_vision_step(r-1); self.update_row_from_step(r-1, d1); self.update_row_from_step(r, d2); self.table.selectRow(r-1)

    def move_down(self):
        r = self.table.currentRow(); 
        if 0 <= r < self.table.rowCount() - 1: d1, d2 = self.get_row_vision_step(r), self.get_row_vision_step(r+1); self.update_row_from_step(r+1, d1); self.update_row_from_step(r, d2); self.table.selectRow(r+1)

    def copy_step(self):
        r = self.table.currentRow(); 
        if r >= 0: self.add_blank_step(self.get_row_vision_step(r))

    def on_snip_image_finished(self, path): 
        def action():
            if self.editing_row is not None:
                try:
                    self.window().showNormal()
                    if path: 
                        self.table.item(self.editing_row, self.COL_TARGET).setText(path)
                        self.table.item(self.editing_row, self.COL_LABEL).setText(os.path.basename(path))
                except: pass
                self.editing_row = None
            else:
                if path: self.add_blank_step(VisionStep(type='image', path=path, label=os.path.basename(path)))
        self.record_action(action, "截图设置")

    def on_region_selected(self, x1, y1, x2, y2):
        if self.snipping_tool.mode == 'global_region':
            nx1, ny1, nx2, ny2 = min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)
            self.search_region = [nx1, ny1, nx2, ny2]; self.lbl_region_info.setText(f"范围: {self.search_region}")
        else:
            if self.editing_row is not None: self.editing_row = None; return
            r = self.table.currentRow()
            if r >= 0:
                def update_region():
                    cb = self.table.cellWidget(r, self.COL_TYPE).findChild(QComboBox)
                    t_en = self.TYPE_MAP.get(cb.currentText()) if cb else ""
                    if t_en in ['click', 'swipe']:
                        self.table.item(r, self.COL_TARGET).setText(f"{x1},{y1}-{x2},{y2}")
                        self.table.setItem(r, self.COL_REG, QTableWidgetItem("")) 
                    elif t_en == 'color':
                        self.table.item(r, self.COL_TARGET).setText(f"{x1},{y1}")
                        color = QColorDialog.getColor()
                        if color.isValid():
                            self.table.item(r, self.COL_LABEL).setText(color.name())
                            self.table.setItem(r, self.COL_VAR, QTableWidgetItem(f"{color.name()}|||"))
                    else:
                        nx1, ny1, nx2, ny2 = min(x1, x2), min(y1, y2), max(x1, x2), max(y1, y2)
                        self.table.setItem(r, self.COL_REG, QTableWidgetItem(f"{nx1},{ny1},{nx2},{ny2}"))
                self.record_action(update_region, "设置区域")

    def get_config(self):
        steps = [self.get_row_vision_step(r) for r in range(self.table.rowCount())]
        return {
            'vision_steps': steps, 'search_region': self.search_region, 
            'debug_mode': self.chk_debug.isChecked(),
            'extra_enabled': self.chk_ex_en.isChecked(), 
            'extra_x_start': self.sp_ex_x1.value(), 'extra_x_end': self.sp_ex_x2.value(), 'extra_y_start': self.sp_ex_y1.value(), 'extra_y_end': self.sp_ex_y2.value(), 
            'extra_interval_min': self.sp_ex_int_min.value(), 'extra_interval_max': self.sp_ex_int_max.value(), 'extra_btn': self.cb_ex_btn.currentText(), 'extra_count': self.sp_ex_cnt.value(),
            'vision_stop_expr': self.ed_stop_expr.text()
        }

    def load_config(self, data):
        self.undo_stack.clear()
        self.table.setRowCount(0); self.search_region = data.get('search_region')
        if self.search_region: self.lbl_region_info.setText(f"范围: {self.search_region}")
        self.chk_debug.setChecked(data.get('debug_mode', False))
        self.chk_ex_en.setChecked(data.get('extra_enabled', False))
        self.sp_ex_x1.setValue(data.get('extra_x_start', 0)); self.sp_ex_x2.setValue(data.get('extra_x_end', 0)); self.sp_ex_y1.setValue(data.get('extra_y_start', 0)); self.sp_ex_y2.setValue(data.get('extra_y_end', 0))
        self.sp_ex_int_min.setValue(data.get('extra_interval_min', 1.0)); self.sp_ex_int_max.setValue(data.get('extra_interval_max', 2.0)); self.cb_ex_btn.setCurrentText(data.get('extra_btn', 'left')); self.sp_ex_cnt.setValue(data.get('extra_count', 1)); self.ed_stop_expr.setText(data.get('vision_stop_expr', ''))
        for s in data.get('vision_steps', []):
            try:
                valid_keys = VisionStep.__dataclass_fields__.keys()
                filtered = {k: v for k, v in s.items() if k in valid_keys} if isinstance(s, dict) else s.__dict__
                self.add_blank_step(VisionStep(**filtered))
            except: pass