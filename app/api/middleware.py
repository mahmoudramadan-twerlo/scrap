# app/api/middleware.py
from fastapi import Request, HTTPException
import time
from collections import defaultdict
import asyncio

class AsyncRateLimitMiddleware:
    def __init__(self, calls: int = 100, period: int = 3600):
        self.calls = calls
        self.period = period
        self.requests = defaultdict(list)
        self.lock = asyncio.Lock()
    
    async def __call__(self, request: Request, call_next):
        client_ip = request.client.host
        current_time = time.time()
        
        async with self.lock:
            # Clean old requests
            self.requests[client_ip] = [
                req_time for req_time in self.requests[client_ip]
                if current_time - req_time < self.period
            ]
            
            # Check rate limit
            if len(self.requests[client_ip]) >= self.calls:
                raise HTTPException(status_code=429, detail="Rate limit exceeded")
            
            self.requests[client_ip].append(current_time)
        
        response = await call_next(request)
        return response