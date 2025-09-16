# app/api/routes/websockets.py
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, HTTPException
from fastapi.websockets import WebSocketState
import asyncio
import json
import logging
from typing import Dict, Set, List, Optional
from datetime import datetime
import redis.asyncio as redis
from app.services.redis_service import RedisService
from app.core.celery_app import celery_app
from celery.result import AsyncResult
import weakref

logger = logging.getLogger(__name__)

router = APIRouter()

class ConnectionManager:
    """Manages WebSocket connections for real-time updates"""
    
    def __init__(self):
        # Active connections grouped by type
        self.task_connections: Dict[str, Set[WebSocket]] = {}  # task_id -> websockets
        self.global_connections: Set[WebSocket] = set()  # Global dashboard connections
        self.user_connections: Dict[str, Set[WebSocket]] = {}  # user_id -> websockets
        
        # Connection metadata
        self.connection_metadata: Dict[WebSocket, Dict] = weakref.WeakKeyDictionary()
        
        # Redis for pub/sub
        self.redis_client = None
        self.pubsub_task = None
    
    async def start_redis_pubsub(self):
        """Initialize Redis pub/sub for cross-worker communication"""
        try:
            self.redis_client = redis.from_url("redis://localhost:6379/0")
            pubsub = self.redis_client.pubsub()
            
            # Subscribe to relevant channels
            await pubsub.subscribe(
                "task_updates",
                "system_alerts", 
                "scraping_stats",
                "celery_events"
            )
            
            # Start background task to handle pub/sub messages
            self.pubsub_task = asyncio.create_task(self._handle_pubsub_messages(pubsub))
            logger.info("Redis pub/sub initialized")
            
        except Exception as e:
            logger.error(f"Failed to initialize Redis pub/sub: {e}")
    
    async def _handle_pubsub_messages(self, pubsub):
        """Background task to handle Redis pub/sub messages"""
        try:
            async for message in pubsub.listen():
                if message["type"] == "message":
                    await self._broadcast_pubsub_message(message)
        except Exception as e:
            logger.error(f"Error in pub/sub handler: {e}")
    
    async def _broadcast_pubsub_message(self, message):
        """Broadcast pub/sub message to relevant WebSocket connections"""
        try:
            channel = message["channel"].decode()
            data = json.loads(message["data"].decode())
            
            if channel == "task_updates":
                task_id = data.get("task_id")
                if task_id:
                    await self.broadcast_to_task(task_id, data)
            
            elif channel in ["system_alerts", "scraping_stats", "celery_events"]:
                await self.broadcast_to_global(data)
                
        except Exception as e:
            logger.error(f"Error broadcasting pub/sub message: {e}")
    
    async def connect_to_task(self, websocket: WebSocket, task_id: str, user_id: str = None):
        """Connect WebSocket to specific task updates"""
        await websocket.accept()
        
        if task_id not in self.task_connections:
            self.task_connections[task_id] = set()
        
        self.task_connections[task_id].add(websocket)
        
        # Store metadata
        self.connection_metadata[websocket] = {
            "type": "task",
            "task_id": task_id,
            "user_id": user_id,
            "connected_at": datetime.now().isoformat(),
            "last_ping": datetime.now()
        }
        
        logger.info(f"WebSocket connected to task {task_id}")
        
        # Send initial task status
        await self._send_initial_task_status(websocket, task_id)
    
    async def connect_global(self, websocket: WebSocket, user_id: str = None):
        """Connect WebSocket to global dashboard updates"""
        await websocket.accept()
        
        self.global_connections.add(websocket)
        
        # Store metadata
        self.connection_metadata[websocket] = {
            "type": "global",
            "user_id": user_id,
            "connected_at": datetime.now().isoformat(),
            "last_ping": datetime.now()
        }
        
        logger.info("WebSocket connected to global dashboard")
        
        # Send initial dashboard data
        await self._send_initial_dashboard_data(websocket)
    
    async def disconnect(self, websocket: WebSocket):
        """Disconnect WebSocket and cleanup"""
        metadata = self.connection_metadata.get(websocket, {})
        connection_type = metadata.get("type")
        
        if connection_type == "task":
            task_id = metadata.get("task_id")
            if task_id and task_id in self.task_connections:
                self.task_connections[task_id].discard(websocket)
                if not self.task_connections[task_id]:
                    del self.task_connections[task_id]
        
        elif connection_type == "global":
            self.global_connections.discard(websocket)
        
        # Clean up metadata
        self.connection_metadata.pop(websocket, None)
        
        logger.info(f"WebSocket disconnected: {connection_type}")
    
    async def broadcast_to_task(self, task_id: str, data: dict):
        """Broadcast message to all connections listening to specific task"""
        if task_id not in self.task_connections:
            return
        
        message = {
            "type": "task_update",
            "task_id": task_id,
            "timestamp": datetime.now().isoformat(),
            "data": data
        }
        
        # Create list to avoid modification during iteration
        connections = list(self.task_connections[task_id])
        
        for websocket in connections:
            try:
                if websocket.client_state == WebSocketState.CONNECTED:
                    await websocket.send_json(message)
                else:
                    # Remove disconnected websocket
                    self.task_connections[task_id].discard(websocket)
            except Exception as e:
                logger.error(f"Error sending to task websocket: {e}")
                self.task_connections[task_id].discard(websocket)
    
    async def broadcast_to_global(self, data: dict):
        """Broadcast message to all global dashboard connections"""
        message = {
            "type": "global_update",
            "timestamp": datetime.now().isoformat(),
            "data": data
        }
        
        # Create list to avoid modification during iteration
        connections = list(self.global_connections)
        
        for websocket in connections:
            try:
                if websocket.client_state == WebSocketState.CONNECTED:
                    await websocket.send_json(message)
                else:
                    self.global_connections.discard(websocket)
            except Exception as e:
                logger.error(f"Error sending to global websocket: {e}")
                self.global_connections.discard(websocket)
    
    async def send_to_websocket(self, websocket: WebSocket, data: dict):
        """Send data to specific WebSocket connection"""
        try:
            if websocket.client_state == WebSocketState.CONNECTED:
                await websocket.send_json(data)
                return True
        except Exception as e:
            logger.error(f"Error sending to websocket: {e}")
            await self.disconnect(websocket)
        return False
    
    async def _send_initial_task_status(self, websocket: WebSocket, task_id: str):
        """Send initial task status when client connects"""
        try:
            redis_service = RedisService()
            task_status = redis_service.get_task_status(task_id)
            
            if not task_status:
                # Fallback to Celery result
                result = AsyncResult(task_id, app=celery_app)
                task_status = {
                    "task_id": task_id,
                    "status": result.state.lower(),
                    "progress": result.info if isinstance(result.info, dict) else {},
                }
            
            await websocket.send_json({
                "type": "initial_status",
                "task_id": task_id,
                "data": task_status
            })
            
        except Exception as e:
            logger.error(f"Error sending initial task status: {e}")
    
    async def _send_initial_dashboard_data(self, websocket: WebSocket):
        """Send initial dashboard data when client connects"""
        try:
            redis_service = RedisService()
            
            # Get basic stats
            all_tasks = redis_service.get_all_task_statuses()
            
            stats = {
                "total_tasks": len(all_tasks),
                "active_connections": len(self.global_connections) + sum(len(conns) for conns in self.task_connections.values()),
                "running_tasks": len([t for t in all_tasks if t.get("status") == "running"]),
                "queued_tasks": len([t for t in all_tasks if t.get("status") == "queued"]),
                "completed_tasks": len([t for t in all_tasks if t.get("status") == "completed"]),
                "failed_tasks": len([t for t in all_tasks if t.get("status") == "failed"])
            }
            
            await websocket.send_json({
                "type": "initial_dashboard",
                "data": stats
            })
            
        except Exception as e:
            logger.error(f"Error sending initial dashboard data: {e}")
    
    async def get_connection_stats(self) -> dict:
        """Get statistics about current connections"""
        return {
            "task_connections": {task_id: len(conns) for task_id, conns in self.task_connections.items()},
            "global_connections": len(self.global_connections),
            "total_connections": len(self.global_connections) + sum(len(conns) for conns in self.task_connections.values())
        }
    
    async def cleanup(self):
        """Cleanup resources"""
        if self.pubsub_task:
            self.pubsub_task.cancel()
        
        if self.redis_client:
            await self.redis_client.close()

# Global connection manager instance
connection_manager = ConnectionManager()

# Dependency to get connection manager
async def get_connection_manager():
    if not connection_manager.redis_client:
        await connection_manager.start_redis_pubsub()
    return connection_manager

@router.websocket("/ws/tasks/{task_id}")
async def task_websocket(
    websocket: WebSocket, 
    task_id: str,
    user_id: Optional[str] = None,
    manager: ConnectionManager = Depends(get_connection_manager)
):
    """WebSocket endpoint for real-time task updates"""
    try:
        await manager.connect_to_task(websocket, task_id, user_id)
        
        # Keep connection alive and handle client messages
        while True:
            try:
                # Wait for messages from client (ping, etc.)
                data = await websocket.receive_json()
                
                if data.get("type") == "ping":
                    await websocket.send_json({
                        "type": "pong",
                        "timestamp": datetime.now().isoformat()
                    })
                    
                    # Update last ping time
                    if websocket in manager.connection_metadata:
                        manager.connection_metadata[websocket]["last_ping"] = datetime.now()
                
                elif data.get("type") == "get_status":
                    # Client requesting current status
                    await manager._send_initial_task_status(websocket, task_id)
                
            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.error(f"Error in task websocket loop: {e}")
                break
    
    except Exception as e:
        logger.error(f"Error in task websocket: {e}")
    finally:
        await manager.disconnect(websocket)

@router.websocket("/ws/dashboard")
async def dashboard_websocket(
    websocket: WebSocket,
    user_id: Optional[str] = None,
    manager: ConnectionManager = Depends(get_connection_manager)
):
    """WebSocket endpoint for real-time dashboard updates"""
    try:
        await manager.connect_global(websocket, user_id)
        
        # Keep connection alive and handle client messages
        while True:
            try:
                data = await websocket.receive_json()
                
                if data.get("type") == "ping":
                    await websocket.send_json({
                        "type": "pong", 
                        "timestamp": datetime.now().isoformat()
                    })
                    
                    # Update last ping time
                    if websocket in manager.connection_metadata:
                        manager.connection_metadata[websocket]["last_ping"] = datetime.now()
                
                elif data.get("type") == "get_stats":
                    # Client requesting current stats
                    await manager._send_initial_dashboard_data(websocket)
                
                elif data.get("type") == "subscribe_to_task":
                    # Client wants to also listen to specific task
                    task_id = data.get("task_id")
                    if task_id:
                        await manager.connect_to_task(websocket, task_id, user_id)
                
            except WebSocketDisconnect:
                break
            except Exception as e:
                logger.error(f"Error in dashboard websocket loop: {e}")
                break
    
    except Exception as e:
        logger.error(f"Error in dashboard websocket: {e}")
    finally:
        await manager.disconnect(websocket)

@router.websocket("/ws/logs/{task_id}")
async def logs_websocket(
    websocket: WebSocket,
    task_id: str,
    user_id: Optional[str] = None,
    manager: ConnectionManager = Depends(get_connection_manager)
):
    """WebSocket endpoint for real-time log streaming"""
    try:
        await websocket.accept()
        
        # Store connection metadata
        manager.connection_metadata[websocket] = {
            "type": "logs",
            "task_id": task_id,
            "user_id": user_id,
            "connected_at": datetime.now().isoformat()
        }
        
        # Stream logs for the specific task
        log_file_path = f"logs/task_{task_id}.log"
        
        try:
            # Send existing logs first
            try:
                with open(log_file_path, 'r') as f:
                    existing_logs = f.readlines()
                    for line in existing_logs[-100:]:  # Send last 100 lines
                        await websocket.send_json({
                            "type": "log_line",
                            "data": line.strip(),
                            "timestamp": datetime.now().isoformat()
                        })
            except FileNotFoundError:
                await websocket.send_json({
                    "type": "log_line", 
                    "data": f"Log file not found for task {task_id}",
                    "timestamp": datetime.now().isoformat()
                })
            
            # Keep connection alive and potentially stream new logs
            while True:
                data = await websocket.receive_json()
                
                if data.get("type") == "ping":
                    await websocket.send_json({
                        "type": "pong",
                        "timestamp": datetime.now().isoformat()
                    })
                
        except WebSocketDisconnect:
            pass
    
    except Exception as e:
        logger.error(f"Error in logs websocket: {e}")
    finally:
        manager.connection_metadata.pop(websocket, None)

# HTTP endpoints for WebSocket management

@router.get("/ws/stats")
async def get_websocket_stats(manager: ConnectionManager = Depends(get_connection_manager)):
    """Get WebSocket connection statistics"""
    stats = await manager.get_connection_stats()
    return {
        "connections": stats,
        "timestamp": datetime.now().isoformat()
    }

@router.post("/ws/broadcast/task/{task_id}")
async def broadcast_to_task(
    task_id: str,
    message: dict,
    manager: ConnectionManager = Depends(get_connection_manager)
):
    """Broadcast message to all WebSocket connections for a specific task"""
    await manager.broadcast_to_task(task_id, message)
    return {"status": "message_sent", "task_id": task_id}

@router.post("/ws/broadcast/global")
async def broadcast_global(
    message: dict,
    manager: ConnectionManager = Depends(get_connection_manager)
):
    """Broadcast message to all global dashboard WebSocket connections"""
    await manager.broadcast_to_global(message)
    return {"status": "message_sent", "type": "global"}
