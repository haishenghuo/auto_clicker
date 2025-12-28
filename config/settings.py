import os
import json
from .models import AppConfig, VisionStep

class SettingsManager:
    def __init__(self, file_path="presets.json"):
        self.file_path = file_path
        self.data = self.load_data()

    def load_data(self):
        if os.path.exists(self.file_path):
            try:
                with open(self.file_path, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception:
                pass
        return {}

    def save_preset(self, name, config: AppConfig):
        self.data[name] = config.to_dict()
        try:
            with open(self.file_path, 'w', encoding='utf-8') as f:
                json.dump(self.data, f, indent=2, ensure_ascii=False)
            return True
        except Exception as e:
            print(f"Save failed: {e}")
            return False

    def get_preset_names(self):
        return sorted(list(self.data.keys()))

    def get_preset_data(self, name):
        return self.data.get(name)
    
    def delete_preset(self, name):
        if name in self.data:
            del self.data[name]
            try:
                with open(self.file_path, 'w', encoding='utf-8') as f:
                    json.dump(self.data, f, indent=2, ensure_ascii=False)
            except: pass