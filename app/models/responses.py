# app/models/responses.py
from pydantic import BaseModel

class TaskResponse(BaseModel):
    task_id: str
    status: str
    message: str
    created_at: str

