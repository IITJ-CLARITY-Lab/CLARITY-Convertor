
import asyncio
import json
import logging
from typing import List
from fastapi import WebSocket, WebSocketDisconnect
import redis.asyncio as aioredis

logger = logging.getLogger(__name__)

class ConnectionManager:
    def __init__(self):
        self.active_connections: List[WebSocket] = []

    async def connect(self, websocket: WebSocket):
        await websocket.accept()
        self.active_connections.append(websocket)
        logger.info("WebSocket connected.")

    def disconnect(self, websocket: WebSocket):
        try:
            self.active_connections.remove(websocket)
            logger.info("WebSocket disconnected.")
        except ValueError:
            logger.debug("Attempted to disconnect a WebSocket that was not tracked.")

    async def send_json(self, websocket: WebSocket, message: dict):
        await websocket.send_json(message)

manager = ConnectionManager()

async def websocket_listener(websocket: WebSocket, session_id: str):
    """
    Listens to a Redis Pub/Sub channel and forwards messages to the WebSocket client.
    """
    redis_url = str(celery_app.conf.broker_url)
    try:
        redis = aioredis.from_url(redis_url, decode_responses=True)
        await redis.ping()
        pubsub = redis.pubsub()
        channel = f"conversion_status_{session_id}"
        await pubsub.subscribe(channel)
        logger.info(f"Subscribed to Redis channel: {channel}")
    except Exception as exc:
        logger.exception("Failed to subscribe to Redis channel for session %s", session_id)
        await manager.send_json(websocket, {"status": "error", "detail": "Real-time updates are unavailable. Please refresh later."})
        await websocket.close(code=1011)
        return

    try:
        while True:
            # Wait for a message from Redis
            message = await pubsub.get_message(ignore_subscribe_messages=True, timeout=None)
            if message:
                logger.info(f"Received message from Redis: {message['data']}")
                try:
                    data = json.loads(message['data'])
                    await manager.send_json(websocket, data)
                except (json.JSONDecodeError, TypeError) as e:
                    logger.error(f"Error processing message from Redis: {e}")
    except WebSocketDisconnect:
        logger.info(f"WebSocket for session {session_id} disconnected by client.")
    except asyncio.CancelledError:
         logger.info(f"Listener task for session {session_id} was cancelled.")
    finally:
        if 'pubsub' in locals():
            logger.info(f"Unsubscribing from {channel} and closing connection.")
            await pubsub.unsubscribe(channel)
            await pubsub.close()
        if 'redis' in locals():
            await redis.close()
        manager.disconnect(websocket)

# This is needed to avoid circular import issues
from .worker import celery_app
