from fastapi import APIRouter
from pydantic import BaseModel
from typing import List, Dict, Any, Optional
import os

try:
    from dotenv import load_dotenv
    load_dotenv(os.path.join(os.path.dirname(__file__), "../../.env"))
    load_dotenv(os.path.join(os.getcwd(), ".env"))
except Exception:
    pass

router = APIRouter(prefix="/api/ai", tags=["ai-chat"])

class ChatRequest(BaseModel):
    message: str
    history: List[Dict[str, Any]] = []
    context: Dict[str, Any] = {}
    system_prompt: Optional[str] = None

def get_groq_key():
    key = os.getenv("VITAE_GROQ_API_KEY") or os.getenv("GROQ_API_KEY")
    if not key:
        try:
            for p in ["backend/.env", ".env", "../.env"]:
                if os.path.exists(p):
                    with open(p, encoding="utf-8") as f:
                        for line in f:
                            if "VITAE_GROQ_API_KEY" in line and "=" in line:
                                key = line.split("=", 1)[1].strip().strip('"').strip("'")
                                break
                if key:
                    break
        except Exception:
            pass
    return key

@router.post("/chat")
async def ai_chat(req: ChatRequest):
    api_key = get_groq_key()
    if not api_key or len(api_key) < 10 or "xxxx" in api_key:
        return {"reply": "مفتاح Groq مش موجود. تأكد إن VITAE_GROQ_API_KEY في backend/.env فيه المفتاح الحقيقي اللي بيبدأ بـ gsk_."}
    base_prompt = req.system_prompt or "أنت فيتا، مساعد ذكي يتكلم بلهجة مصرية ودودة."
    messages = [{"role": "system", "content": base_prompt}]
    for m in req.history[-20:]:
        role = m.get("role", "user")
        text = m.get("text", "") or m.get("content", "")
        if text:
            messages.append({"role": role if role in ["user", "assistant"] else "user", "content": text})
    messages.append({"role": "user", "content": req.message})
    try:
        import httpx
        async with httpx.AsyncClient(timeout=30) as client:
            r = await client.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json={
                    "model": "openai/gpt-oss-20b",
                    "messages": messages,
                    "temperature": 0.7,
                    "max_tokens": 1000,
                },
            )
            data = r.json()
            if "choices" in data:
                return {"reply": data["choices"][0]["message"]["content"]}
            return {"reply": f"مشكلة من Groq: {str(data)[:500]}"}
    except Exception as e:
        return {"reply": f"حصل مشكلة في الاتصال بـ Groq: {type(e).__name__} - {str(e)}"}