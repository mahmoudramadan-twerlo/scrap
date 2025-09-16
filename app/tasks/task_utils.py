# app/tasks/task_utils.py
import sys
from pathlib import Path

# Ensure app modules can be imported in Celery workers
app_root = Path(__file__).parent.parent
if str(app_root) not in sys.path:
    sys.path.insert(0, str(app_root))