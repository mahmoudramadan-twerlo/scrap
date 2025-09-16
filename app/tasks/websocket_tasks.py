# app/tasks/websocket_tasks.py
from app.core.celery_app import celery_app
from app.api.routes.websockets import connection_manager
import asyncio
import json
from datetime import datetime

@celery_app.task(bind=True)
def notify_task_progress(self, task_id: str, progress_data: dict):
    """Celery task to notify WebSocket clients of task progress"""
    try:
        # Use Redis pub/sub to notify WebSocket connections
        import redis
        r = redis.from_url("redis://localhost:6379/0")
        
        message = {
            "task_id": task_id,
            "progress": progress_data,
            "celery_task_id": self.request.id,
            "timestamp": progress_data.get("timestamp")
        }
        
        r.publish("task_updates", json.dumps(message))
        
    except Exception as e:
        print(f"Error notifying WebSocket clients: {e}")

@celery_app.task
def notify_system_alert(alert_type: str, message: str, severity: str = "info"):
    """Notify all dashboard connections of system alerts"""
    try:
        import redis
        r = redis.from_url("redis://localhost:6379/0")
        
        alert_data = {
            "type": alert_type,
            "message": message,
            "severity": severity,
            "timestamp": datetime.now().isoformat()
        }
        
        r.publish("system_alerts", json.dumps(alert_data))
        
    except Exception as e:
        print(f"Error sending system alert: {e}")
