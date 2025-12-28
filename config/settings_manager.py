import os
import json
import shutil

class SettingsPresetManager:
    """
    预设管理器。
    负责加载和保存用户配置到 JSON 文件。
    [优化] 实现了原子写入，防止文件损坏。
    """
    def __init__(self, filename="presets.json"):
        self.file_path = filename
        self.data = self.load_data()

    def load_data(self):
        """ 加载 JSON 数据 """
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Failed to load presets: {e}")
                # 如果文件损坏，返回空字典，但不覆盖原文件，给用户手动修复的机会
                return {}
        return {}

    def save_data(self):
        """ 
        原子保存数据。
        1. 写入临时文件。
        2. 成功后重命名覆盖原文件。
        """
        temp_file = f"{self.file_path}.tmp"
        try:
            # 1. 写入临时文件
            with open(temp_file, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, indent=4, ensure_ascii=False)
                f.flush()
                os.fsync(f.fileno()) # 强制刷入磁盘
            
            # 2. 替换原文件 (原子操作)
            os.replace(temp_file, self.file_path)
            return True
            
        except Exception as e:
            print(f"Failed to save presets: {e}")
            if os.path.exists(temp_file):
                try:
                    os.remove(temp_file)
                except: pass
            return False

    def add_preset(self, name, content):
        """ 添加或更新预设 """
        self.data[name] = content
        return self.save_data()

    def delete_preset(self, name):
        """ 删除预设 """
        if name in self.data:
            del self.data[name]
            self.save_data()

    def get_preset(self, name):
        """ 获取指定预设内容 """
        return self.data.get(name)

    def get_preset_names(self):
        """ 获取所有预设名称列表 (排序) """
        return sorted(list(self.data.keys())) 

    def reload(self):
        """ 重新从磁盘加载 """
        self.data = self.load_data()