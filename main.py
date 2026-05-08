import os
import hmac
import hashlib
import base64
import requests
from fastapi import FastAPI, Request, HTTPException
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()

DIFY_API_KEY = os.getenv("DIFY_API_KEY")
DIFY_API_URL = os.getenv("DIFY_API_URL", "https://api.dify.ai/v1/chat-messages")
LINE_CHANNEL_SECRET = os.getenv("LINE_CHANNEL_SECRET")
LINE_CHANNEL_ACCESS_TOKEN = os.getenv("LINE_CHANNEL_ACCESS_TOKEN")


def verify_line_signature(body: bytes, signature: str) -> bool:
    """LINEからの正しいリクエストか検証する"""
    if not LINE_CHANNEL_SECRET or not signature:
        return False

    hash_digest = hmac.new(
        LINE_CHANNEL_SECRET.encode("utf-8"),
        body,
        hashlib.sha256
    ).digest()

    expected_signature = base64.b64encode(hash_digest).decode("utf-8")
    return hmac.compare_digest(expected_signature, signature)


def call_dify(user_message: str, user_id: str) -> str:
    """Dify APIへ質問を送り、回答を取得する"""
    headers = {
        "Authorization": f"Bearer {DIFY_API_KEY}",
        "Content-Type": "application/json",
    }

    payload = {
        "inputs": {},
        "query": user_message,
        "response_mode": "blocking",
        "conversation_id": "",
        "user": user_id,
    }

    try:
        response = requests.post(
            DIFY_API_URL,
            headers=headers,
            json=payload,
            timeout=60
        )
        response.raise_for_status()
        data = response.json()

        return data.get("answer", "すみません、回答を取得できませんでした。")

    except requests.exceptions.RequestException as e:
        print("Dify API error:", e)
        return "すみません、AIの回答取得中にエラーが発生しました。"


def reply_to_line(reply_token: str, text: str):
    """LINEへ返信する"""
    url = "https://api.line.me/v2/bot/message/reply"

    headers = {
        "Authorization": f"Bearer {LINE_CHANNEL_ACCESS_TOKEN}",
        "Content-Type": "application/json",
    }

    # LINEは1メッセージ5000文字までなので念のためカット
    text = text[:4900]

    payload = {
        "replyToken": reply_token,
        "messages": [
            {
                "type": "text",
                "text": text
            }
        ]
    }

    response = requests.post(url, headers=headers, json=payload, timeout=30)
    response.raise_for_status()


@app.get("/")
def root():
    return {
        "message": "LINE Dify Chatbot is running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "ok"
    }


@app.post("/webhook")
async def line_webhook(request: Request):
    body = await request.body()
    print(body)
    
    signature = request.headers.get("X-Line-Signature")

    # if not verify_line_signature(body, signature):
    #   raise HTTPException(status_code=400, detail="Invalid signature")

    data = await request.json()
    events = data.get("events", [])

    for event in events:
        if event.get("type") != "message":
            continue

        message = event.get("message", {})
        if message.get("type") != "text":
            continue

        user_message = message.get("text", "")
        reply_token = event.get("replyToken", "")
        user_id = event.get("source", {}).get("userId", "line-user")

        ai_answer = call_dify(user_message, user_id)
        reply_to_line(reply_token, ai_answer)
  
    return {"status": "ok"}

