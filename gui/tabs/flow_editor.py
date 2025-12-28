import os
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QGraphicsView, QGraphicsScene, 
    QGraphicsRectItem, QGraphicsTextItem, QGraphicsPathItem,
    QGraphicsItem, QPushButton, QHBoxLayout
)
from PyQt6.QtCore import Qt, QRectF, QPointF
from PyQt6.QtGui import QPen, QColor, QBrush, QPainterPath, QFont, QPainter

class StepNodeItem(QGraphicsRectItem):
    """ 流程图中的单个步骤节点 """
    def __init__(self, step_idx, step_data, x, y):
        super().__init__(0, 0, 180, 95) # 节点尺寸
        self.setPos(x, y)
        self.setFlags(QGraphicsItem.GraphicsItemFlag.ItemIsMovable | QGraphicsItem.GraphicsItemFlag.ItemIsSelectable)
        
        # 根据类型设置颜色
        if step_data.type == 'image':
            color = QColor("#1565C0") # 深蓝
            label = "🖼️ 找图"
        elif step_data.type == 'ocr':
            color = QColor("#6A1B9A") # 紫色
            label = "📝 OCR"
        elif step_data.type == 'subroutine':
            color = QColor("#EF6C00") # 橙色
            label = "🔄 子程序"
        elif step_data.type == 'color':
            color = QColor("#C62828") # 红色
            label = "🎨 找色"
        else:
            color = QColor("#2E7D32") # 绿色 (点击/等待/变量)
            label = f"⚙️ {step_data.type.capitalize()}"
            
        self.setBrush(QBrush(color))
        self.setPen(QPen(Qt.GlobalColor.white, 1))
        
        # 标题: 序号 + 标签/类型
        display_label = step_data.label if step_data.label else label
        title = QGraphicsTextItem(f"#{step_idx + 1} {display_label}", self)
        title.setDefaultTextColor(Qt.GlobalColor.white)
        font = QFont("Segoe UI", 9); font.setBold(True)
        title.setFont(font)
        title.setPos(5, 5)
        
        # 描述文本
        desc_str = ""
        if step_data.type == 'image':
            desc_str = os.path.basename(str(step_data.path)) if step_data.path else "无图片"
        elif step_data.type == 'subroutine':
            desc_str = os.path.basename(str(step_data.path)) if step_data.path else "无文件"
        elif step_data.type == 'ocr':
            desc_str = step_data.ocr_text if step_data.ocr_text else "OCR"
        elif step_data.type == 'color':
            desc_str = step_data.ocr_text if step_data.ocr_text else "Color"
        elif step_data.type in ['click', 'swipe']:
            desc_str = f"({step_data.x1},{step_data.y1})"
        elif step_data.type == 'var':
            desc_str = f"{step_data.assign_var} {step_data.var_op} {step_data.var_val}"
            
        if len(desc_str) > 20: desc_str = desc_str[:17] + "..."
        desc = QGraphicsTextItem(desc_str, self)
        desc.setDefaultTextColor(QColor("#E0E0E0"))
        desc.setFont(QFont("Segoe UI", 8))
        desc.setPos(5, 30)
        
        # 动作描述
        action_map = {'click': '点击', 'condition': '条件', 'jump': '跳转', 'wait': '等待', 'var_op': '变量'}
        act_text = action_map.get(step_data.action, step_data.action)
        if step_data.jump_label:
            act_text += f" -> {step_data.jump_label}"
        
        act_item = QGraphicsTextItem(act_text, self)
        act_item.setDefaultTextColor(QColor("#B0BEC5"))
        act_item.setFont(QFont("Segoe UI", 7))
        act_item.setPos(5, 55)

        # 失败跳转提示
        if step_data.jump_fail_label:
            fail_item = QGraphicsTextItem(f"超时 -> {step_data.jump_fail_label}", self)
            fail_item.setDefaultTextColor(QColor("#FFCDD2")) # 浅红
            fail_item.setFont(QFont("Segoe UI", 7))
            fail_item.setPos(5, 72)

class FlowEditorTab(QWidget):
    def __init__(self, main_window):
        super().__init__()
        self.main = main_window
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        h_tools = QHBoxLayout()
        btn_refresh = QPushButton("🔄 刷新流程图")
        btn_refresh.clicked.connect(self.refresh_graph)
        h_tools.addWidget(btn_refresh)
        h_tools.addStretch()
        layout.addLayout(h_tools)
        
        self.scene = QGraphicsScene()
        self.view = QGraphicsView(self.scene)
        self.view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.view.setStyleSheet("background: #1e1e1e; border: 1px solid #3e3e3e;")
        layout.addWidget(self.view)

    def refresh_graph(self):
        self.scene.clear()
        
        # [修复] 通过 get_config 获取数据，而不是访问不存在的属性
        try:
            if not hasattr(self.main, 'tab_vision'): return
            config_data = self.main.tab_vision.get_config()
            steps = config_data.get('vision_steps', [])
        except Exception as e:
            print(f"Flow refresh error: {e}")
            return
        
        if not steps: return
        
        nodes = []
        label_map = {} # 标签名 -> 节点索引
        
        # 布局参数
        start_x, start_y = 50, 50
        current_x, current_y = start_x, start_y
        node_w, node_h = 180, 95
        spacing_x, spacing_y = 250, 160
        cols = 4
        
        # 1. 创建节点并建立标签映射
        for i, step in enumerate(steps):
            if step.label:
                label_map[step.label] = i
            
            node = StepNodeItem(i, step, current_x, current_y)
            self.scene.addItem(node)
            nodes.append((node, step))
            
            # 简单的网格布局
            current_x += spacing_x
            if (i + 1) % cols == 0:
                current_x = start_x
                current_y += spacing_y
        
        # 2. 绘制连线
        for i, (node, step) in enumerate(nodes):
            # 顺序连线 (虚线，表示自然执行流)
            if i < len(nodes) - 1:
                self.draw_link(node, nodes[i+1][0], QColor("#616161"), style=Qt.PenStyle.DotLine)
            
            # 成功跳转/条件满足 (绿色实线)
            if (step.action == 'jump' or step.action == 'condition') and step.jump_label:
                target_idx = label_map.get(step.jump_label)
                if target_idx is not None and target_idx < len(nodes):
                    self.draw_link(node, nodes[target_idx][0], QColor("#00E676"), width=2, offset=10)
            
            # 失败/超时跳转 (红色实线)
            if step.jump_fail_label:
                fail_idx = label_map.get(step.jump_fail_label)
                if fail_idx is not None and fail_idx < len(nodes):
                    self.draw_link(node, nodes[fail_idx][0], QColor("#FF5252"), width=2, offset=-10)

    def draw_link(self, start_node, end_node, color, width=1, style=Qt.PenStyle.SolidLine, offset=0):
        start_pos = start_node.pos()
        end_pos = end_node.pos()
        rect_w, rect_h = 180, 95
        
        # 起点：节点底部中心
        start_p = QPointF(start_pos.x() + rect_w/2 + offset, start_pos.y() + rect_h)
        # 终点：节点顶部中心
        end_p = QPointF(end_pos.x() + rect_w/2 + offset, end_pos.y())
        
        path = QPainterPath()
        path.moveTo(start_p)
        
        # 如果是向后跳转（闭环），绘制大弧线
        if end_pos.y() < start_pos.y(): 
            ctrl1 = QPointF(start_pos.x() + rect_w + 60, start_pos.y() + 50)
            ctrl2 = QPointF(end_pos.x() + rect_w + 60, end_pos.y() - 50)
            path.cubicTo(ctrl1, ctrl2, end_p)
        else:
            # 正常向下流转，S形曲线
            ctrl1 = QPointF(start_p.x(), start_p.y() + 50)
            ctrl2 = QPointF(end_p.x(), end_p.y() - 50)
            path.cubicTo(ctrl1, ctrl2, end_p)
        
        item = QGraphicsPathItem(path)
        item.setPen(QPen(color, width, style))
        item.setZValue(-1) # 放在节点下层
        self.scene.addItem(item)