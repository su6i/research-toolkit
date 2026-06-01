import os
import yaml
from dotenv import load_dotenv

class ConfigLoader:
    def __init__(self, config_path="config.yaml", env_path=".env"):
        self.config_path = config_path
        self.env_path = env_path
        self._config = {}
        self.load()

    def load(self):
        # Load environment variables
        load_dotenv(self.env_path)
        
        # Load YAML config
        if os.path.exists(self.config_path):
            with open(self.config_path, 'r', encoding='utf-8') as f:
                self._config = yaml.safe_load(f)
        else:
            print(f"Warning: Config file {self.config_path} not found.")

    @property
    def professors(self):
        return self._config.get('professors', [])

    @property
    def sites(self):
        return self._config.get('sites', [])
        
    @property
    def ai_settings(self):
        return self._config.get('ai', {})

    @property
    def tts_settings(self):
        return self._config.get('tts', {})
        
    def get(self, key, default=None):
        return self._config.get(key, default)

    def add_professor(self, name: str, affiliations: list = None, orcid: str = None, url: str = None, **kwargs):
        """
        Adds a new professor to the config and saves it to disk.
        """
        if 'professors' not in self._config:
            self._config['professors'] = []
            
        new_prof = {
            "name": name,
            "affiliations": affiliations or [],
            "orcid": orcid or "",
            "url": url or ""
        }
        
        # Merge extra fields like email, github, etc.
        new_prof.update(kwargs)
        
        # Avoid nulls if coming from AI
        for k, v in new_prof.items():
            if v is None: new_prof[k] = ""
        
        self._config['professors'].append(new_prof)
        
        with open(self.config_path, 'w', encoding='utf-8') as f:
            yaml.dump(self._config, f, allow_unicode=True, sort_keys=False)
        
        print(f"✅ Professor '{name}' added to config.")
