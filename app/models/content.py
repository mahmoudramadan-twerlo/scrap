# app/models/content.py
from pydantic import BaseModel, Field

class ContentProcessingRequest(BaseModel):
    input_dir: str
    output_dir: str = "markdown_output"
    db_path: str = "vector_db"
    embedding_model: str = "all-MiniLM-L6-v2"
    # action: str = Field(..., regex="^(convert|vector-db|pipeline)$")
    action: str = Field(..., pattern="^(convert|vector-db|pipeline)$")

class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    db_path: str = "vector_db"
    n_results: int = Field(5, ge=1, le=20)
    detailed: bool = False
