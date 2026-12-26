"""PPU WhatsApp FAQ bot — Meta Cloud API + assignment-compatible Twilio."""
import hashlib
import hmac
import logging
import os
import time
from collections import OrderedDict
from contextlib import asynccontextmanager
from pathlib import Path
import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from twilio.twiml.messaging_response import MessagingResponse
from twilio.request_validator import RequestValidator
from faq import answer_question, initialize

load_dotenv()
ROOT = Path(__file__).resolve().parent
log = logging.getLogger("uvicorn.error")
seen = OrderedDict()

@asynccontextmanager
async def lifespan(app):
    app.state.ix = initialize()
    yield

app = FastAPI(title="PPU WhatsApp FAQ Bot", version="1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=ROOT / "static"), name="static")

def reply(request, question):
    return answer_question(request.app.state.ix, question)

@app.get("/", include_in_schema=False)
def home():
    return FileResponse(ROOT / "static" / "index.html")

@app.get("/health")
def health():
    return {"status": "ok", "service": "ppu-whatsapp-faq"}

class Question(BaseModel):
    question: str = Field(min_length=1, max_length=1000)

@app.post("/api/chat")
def chat(payload: Question, request: Request):
    return reply(request, payload.question)

@app.get("/whatsapp-webhook", response_class=PlainTextResponse)
def verify_meta(request: Request):
    """Meta's webhook challenge, not a WhatsApp message."""
    p = request.query_params
    secret = os.getenv("META_VERIFY_TOKEN", "")
    supplied = p.get("hub.verify_token", "")
    if (secret and p.get("hub.mode") == "subscribe" and
            hmac.compare_digest(supplied, secret) and p.get("hub.challenge") is not None):
        return p["hub.challenge"]
    raise HTTPException(403, "Verification failed")

@app.post("/whatsapp-webhook")
async def whatsapp_webhook(request: Request):
    """One endpoint accepts Twilio form fields or Meta JSON events."""
    content_type = request.headers.get("content-type", "").lower()
    if "application/json" in content_type:
        return await meta_event(request)
    if "application/x-www-form-urlencoded" not in content_type and "multipart/form-data" not in content_type:
        raise HTTPException(415, "Expected Twilio form or Meta JSON")
    form = await request.form()
    # Required assignment fields: Body and From. Never persist phone numbers.
    body = str(form.get("Body", "")).strip()
    sender = str(form.get("From", "")).strip()
    if not sender:
        raise HTTPException(400, "From is required")
    auth_token = os.getenv("TWILIO_AUTH_TOKEN", "")
    if auth_token:
        url = os.getenv("TWILIO_WEBHOOK_URL") or str(request.url)
        signature = request.headers.get("X-Twilio-Signature", "")
        if not RequestValidator(auth_token).validate(url, form, signature):
            raise HTTPException(403, "Invalid Twilio signature")
    message = reply(request, body)["answer"] if body else "Please send a text question. يرجى إرسال سؤال نصي."
    twiml = MessagingResponse()
    twiml.message(message)
    return Response(content=str(twiml), media_type="application/xml")

async def send_meta_message(recipient, text):
    token = os.getenv("META_ACCESS_TOKEN", "")
    phone_id = os.getenv("META_PHONE_NUMBER_ID", "")
    version = os.getenv("META_GRAPH_VERSION", "v25.0")
    if not token or not phone_id:
        raise HTTPException(503, "Meta settings are missing")
    url = f"https://graph.facebook.com/{version}/{phone_id}/messages"
    async with httpx.AsyncClient(timeout=8.0) as client:
        try:
            res = await client.post(url, headers={"Authorization": f"Bearer {token}"},
                json={"messaging_product": "whatsapp", "recipient_type": "individual",
                      "to": recipient, "type": "text", "text": {"body": text, "preview_url": False}})
        except httpx.RequestError:
            log.warning("Meta request failed")
            raise HTTPException(502, "WhatsApp delivery failed")
    if not res.is_success:
        # No tokens, message contents or student numbers in logs.
        try:
            code = res.json().get("error", {}).get("code", "unknown")
        except ValueError:
            code = "unknown"
        log.warning("Meta rejected delivery: HTTP %s, Graph code %s", res.status_code, code)
        raise HTTPException(502, "WhatsApp delivery failed")

async def meta_event(request):
    raw = await request.body()
    secret = os.getenv("META_APP_SECRET", "")
    if not secret:
        raise HTTPException(503, "META_APP_SECRET is required")
    expected = "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(request.headers.get("X-Hub-Signature-256", ""), expected):
        raise HTTPException(403, "Invalid Meta signature")
    try:
        data = await request.json()
    except ValueError:
        raise HTTPException(400, "Invalid JSON")
    if not isinstance(data, dict) or data.get("object") != "whatsapp_business_account":
        return {"status": "ignored"}
    now = time.monotonic()
    while seen and (now - next(iter(seen.values())) > 86400 or len(seen) > 5000):
        seen.popitem(last=False)
    for entry in data.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})
            # Status-only webhooks must not trigger a reply.
            if not value.get("messages"):
                continue
            if value.get("metadata", {}).get("phone_number_id") != os.getenv("META_PHONE_NUMBER_ID"):
                continue
            for msg in value["messages"]:
                sender = msg.get("from")
                msg_id = msg.get("id")
                if not sender or not msg_id or msg_id in seen:
                    continue
                if msg.get("type") == "text":
                    text = msg.get("text", {}).get("body", "")
                    answer = reply(request, text)["answer"]
                else:
                    answer = "يرجى إرسال سؤال نصي. Please send a text question."
                await send_meta_message(sender, answer)
                seen[msg_id] = time.monotonic()
    return {"status": "ok"}
