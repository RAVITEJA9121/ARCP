from hashlib import sha256
import os

from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn


app = FastAPI(title="ARCP Smoke Test AI Server")


class ChatMessage(BaseModel):
    role: str
    content: str


class ChatCompletionRequest(BaseModel):
    model: str
    messages: list[ChatMessage]


class EmbeddingRequest(BaseModel):
    model: str
    input: str


def deterministic_embedding(text: str, dimensions: int = 16) -> list[float]:
    normalized = " ".join(text.lower().split())
    digest = sha256(normalized.encode("utf-8")).digest()
    values = []
    for index in range(dimensions):
        byte = digest[index % len(digest)]
        values.append(round((byte / 255) * 2 - 1, 6))
    return values


@app.post("/v1/chat/completions")
def chat_completions(request: ChatCompletionRequest) -> dict:
    prompt = request.messages[-1].content
    return {
        "id": "chatcmpl-smoke",
        "object": "chat.completion",
        "model": request.model,
        "choices": [{"index": 0, "message": {"role": "assistant", "content": f"Mock answer: {prompt}"}}],
    }


@app.post("/v1/embeddings")
def embeddings(request: EmbeddingRequest) -> dict:
    return {
        "object": "list",
        "model": request.model,
        "data": [{"index": 0, "object": "embedding", "embedding": deterministic_embedding(request.input)}],
    }


if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "9000")))

