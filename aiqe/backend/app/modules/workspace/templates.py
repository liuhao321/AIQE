from pathlib import Path
from app.modules.workspace.presets import get_preset_folders

def apply_template(root: str, template: str = 'standard'):
    base=Path(root)
    for folder in get_preset_folders():
        (base / folder).mkdir(parents=True, exist_ok=True)
    return base
