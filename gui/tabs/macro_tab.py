import time
import pyautogui
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, 
    QTableWidget, QTableWidgetItem, QHeaderView, QInputDialog, QApplication
)

class MacroTab(QWidget):
    def __init__(self, main_window_logger=None):
        super().__init__()
        self.logger = main_window_logger
        self.macro_steps_data = []
        self.init_ui()

    def log(self, msg):
        if self.logger: self.logger.append(msg)

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["动作", "参数", "操作"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table)
        
        ctrl_layout = QHBoxLayout()
        b1 = QPushButton("+ 点击"); b1.clicked.connect(self.add_click_action)
        b2 = QPushButton("+ 等待"); b2.clicked.connect(self.add_wait_action)
        b3 = QPushButton("清空"); b3.clicked.connect(self.clear_actions)
        ctrl_layout.addWidget(b1); ctrl_layout.addWidget(b2); ctrl_layout.addWidget(b3)
        layout.addLayout(ctrl_layout)

    def add_click_action(self):
        self.log("3秒后记录鼠标位置..."); QApplication.processEvents(); time.sleep(3)
        x, y = pyautogui.position()
        self.add_row("click", f"{x}, {y}", {'type':'click', 'x':x, 'y':y})
        self.log(f"已记录点击: {x}, {y}")

    def add_wait_action(self):
        val, ok = QInputDialog.getDouble(self, "等待", "秒:", 1.0, 0.1, 3600, 1)
        if ok: self.add_row("wait", f"{val}s", {'type': 'wait', 'val': val})

    def add_row(self, name, param, data):
        r = self.table.rowCount(); self.table.insertRow(r)
        self.table.setItem(r, 0, QTableWidgetItem(name))
        self.table.setItem(r, 1, QTableWidgetItem(param))
        
        btn = QPushButton("删")
        btn.clicked.connect(lambda: self.delete_row(btn))
        self.table.setCellWidget(r, 2, btn)
        
        self.macro_steps_data.append(data)

    def delete_row(self, btn):
        idx = self.table.indexAt(btn.pos())
        if idx.isValid():
            r = idx.row()
            self.table.removeRow(r)
            if r < len(self.macro_steps_data):
                self.macro_steps_data.pop(r)

    def clear_actions(self):
        self.table.setRowCount(0)
        self.macro_steps_data.clear()

    # --- 数据接口 ---
    def get_config(self):
        return self.macro_steps_data

    def load_config(self, data_list: list):
        self.clear_actions()
        for m in data_list:
            if m['type'] == 'click':
                self.add_row("click", f"{m['x']}, {m['y']}", m)
            elif m['type'] == 'wait':
                self.add_row("wait", f"{m['val']}s", m)