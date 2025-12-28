import json

# Load current presets
with open('presets.json', 'r', encoding='utf-8') as f:
    data = json.load(f)

# Create simplified 困28 preset (pre-optimization)
simple_steps = [
    {
        "type": "image",
        "action": "click",
        "timeout": 2.0,
        "wait_min": 0.5,
        "wait_max": 1.0,
        "post_wait": 0.0,
        "extra": False,
        "region": None,
        "jump_to": 0,
        "jump_else": 0,
        "label": "",
        "jump_label": "",
        "assign_var": "",
        "condition_expr": "",
        "var_op": "",
        "var_val": "",
        "count_var": "",
        "offset_x": 0,
        "offset_y": 0,
        "path": "C:/Users/haishenghuo/Desktop/aotuclicker/dist/targets/困28.png",
        "conf": 0.8,
        "key_action": "left",
        "ocr_text": None,
        "use_regex": False,
        "x1": 0,
        "x2": 0,
        "y1": 0,
        "y2": 0,
        "min_int": 1.0,
        "max_int": 1.0,
        "count": 1,
        "btn": "left"
    },
    {
        "type": "image",
        "action": "click",
        "timeout": 5.0,
        "wait_min": 1.0,
        "wait_max": 2.0,
        "post_wait": 0.0,
        "extra": False,
        "region": None,
        "jump_to": 0,
        "jump_else": 0,
        "label": "",
        "jump_label": "",
        "assign_var": "",
        "condition_expr": "",
        "var_op": "",
        "var_val": "",
        "count_var": "",
        "offset_x": 0,
        "offset_y": 0,
        "path": "C:/Users/haishenghuo/Desktop/aotuclicker/dist/targets/🏷️[start_run]  探索.png",
        "conf": 0.8,
        "key_action": "left",
        "ocr_text": None,
        "use_regex": False,
        "x1": 0,
        "x2": 0,
        "y1": 0,
        "y2": 0,
        "min_int": 1.0,
        "max_int": 1.0,
        "count": 1,
        "btn": "left"
    },
    {
        "type": "image",
        "action": "click",
        "timeout": 5.0,
        "wait_min": 1.0,
        "wait_max": 2.0,
        "post_wait": 0.0,
        "extra": False,
        "region": None,
        "jump_to": 1,
        "jump_else": 0,
        "label": "",
        "jump_label": "",
        "assign_var": "",
        "condition_expr": "",
        "var_op": "",
        "var_val": "",
        "count_var": "",
        "offset_x": 0,
        "offset_y": 0,
        "path": "C:/Users/haishenghuo/Desktop/aotuclicker/dist/targets/日常结算.png",
        "conf": 0.8,
        "key_action": "left",
        "ocr_text": None,
        "use_regex": False,
        "x1": 0,
        "x2": 0,
        "y1": 0,
        "y2": 0,
        "min_int": 1.0,
        "max_int": 1.0,
        "count": 1,
        "btn": "left"
    }
]

# Replace 困28 steps
data['困28']['vision_steps'] = simple_steps

# Save back
with open('presets.json', 'w', encoding='utf-8') as f:
    json.dump(data, f, ensure_ascii=False, indent=4)

print(f"Reverted 困28 to simple 3-step configuration")
