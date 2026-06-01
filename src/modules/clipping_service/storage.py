import os
import json
import time

class ClipStorage:
    def __init__(self, base_dir="data/clips"):
        self.base_dir = base_dir
        self.active_project_file = ".active_project" # Hidden file in root to track state
        os.makedirs(self.base_dir, exist_ok=True)

    def get_active_project(self):
        if os.path.exists(self.active_project_file):
            with open(self.active_project_file, 'r') as f:
                return f.read().strip()
        return "default"

    def set_active_project(self, project_name: str):
        with open(self.active_project_file, 'w') as f:
            f.write(project_name)
        # Ensure project dir exists
        os.makedirs(os.path.join(self.base_dir, project_name), exist_ok=True)

    def save_clip(self, content: str, source_url: str = "", title: str = ""):
        project = self.get_active_project()
        project_dir = os.path.join(self.base_dir, project)
        os.makedirs(project_dir, exist_ok=True)
        
        timestamp = int(time.time())
        filename = f"clip_{timestamp}.json"
        
        data = {
            "title": title,
            "source": source_url,
            "content": content,
            "timestamp": timestamp,
            "project": project
        }
        
        with open(os.path.join(project_dir, filename), 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            
        return os.path.join(project_dir, filename)
