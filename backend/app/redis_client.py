from __future__ import annotations

import time

import redis

from app.config import get_settings

QUEUE_KEY = "dashboard:jobs:queue"
ACTION_CHANNEL_PREFIX = "dashboard:action:"
ACTION_RESULT_PREFIX = "dashboard:action:result:"


def get_redis() -> redis.Redis:
    return redis.Redis.from_url(get_settings().redis_url, decode_responses=True)


def enqueue_job(job_id: str) -> None:
    get_redis().lpush(QUEUE_KEY, job_id)


def blocking_dequeue(timeout: int = 5) -> str | None:
    item = get_redis().brpop(QUEUE_KEY, timeout=timeout)
    if not item:
        return None
    return item[1]


def publish_action_update(action_id: str, payload: str) -> None:
    r = get_redis()
    # Persist briefly so a late subscriber still sees the result.
    r.setex(f"{ACTION_RESULT_PREFIX}{action_id}", 60 * 30, payload)
    r.publish(f"{ACTION_CHANNEL_PREFIX}{action_id}", payload)


def wait_for_action(action_id: str, timeout_seconds: int) -> str | None:
    r = get_redis()
    result_key = f"{ACTION_RESULT_PREFIX}{action_id}"
    existing = r.get(result_key)
    if existing:
        return existing

    pubsub = r.pubsub(ignore_subscribe_messages=True)
    channel = f"{ACTION_CHANNEL_PREFIX}{action_id}"
    pubsub.subscribe(channel)
    deadline = time.time() + timeout_seconds
    try:
        while time.time() < deadline:
            existing = r.get(result_key)
            if existing:
                return existing
            remaining = max(0.1, deadline - time.time())
            message = pubsub.get_message(timeout=min(1.0, remaining))
            if message and message.get("type") == "message":
                data = message.get("data")
                return data if isinstance(data, str) else None
        return r.get(result_key)
    finally:
        try:
            pubsub.unsubscribe(channel)
            pubsub.close()
        except Exception:  # noqa: BLE001
            pass
