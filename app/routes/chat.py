"""The customer help chatbot: a customer's own conversation, and a reply to each message. The reply
itself — safety rule, retrieval, Gemini, fallback — is built in app.ml.chat."""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import require_role
from app.ml import chat
from app.models import ChatMessage, ChatSender, Role, User
from app.schemas import ChatIn, ChatMessageOut

router = APIRouter(prefix="/api/chat", tags=["chat"])

# Enough for a real fault description; keeps a pasted essay out of every later prompt.
MAX_MESSAGE_LENGTH = 1000
# What the chat window shows on opening.
SHOWN_MESSAGES = 50


@router.get("", response_model=list[ChatMessageOut])
def get_conversation(user: User = Depends(require_role(Role.CUSTOMER)), db: Session = Depends(get_db)):
    return chat.history(db, user, SHOWN_MESSAGES)


@router.post("", response_model=list[ChatMessageOut])
def send_message(body: ChatIn, user: User = Depends(require_role(Role.CUSTOMER)), db: Session = Depends(get_db)):
    """Saves the customer's message and the assistant's reply, and returns both."""
    message = body.message.strip()
    if not message:
        raise HTTPException(status_code=400, detail="Type a message.")
    if len(message) > MAX_MESSAGE_LENGTH:
        raise HTTPException(status_code=400, detail=f"Keep a message under {MAX_MESSAGE_LENGTH} characters.")

    answer = chat.reply(db, user, message)
    sent = ChatMessage(user_id=user.id, sender=ChatSender.CUSTOMER, text=message)
    db.add(sent)
    db.flush()  # so the customer's message gets the lower id and stays first in the history
    replied = ChatMessage(
        user_id=user.id,
        sender=ChatSender.ASSISTANT,
        text=answer.text,
        source=answer.source,
        suggested_complaint=answer.suggested_complaint,
    )
    db.add(replied)
    db.commit()
    db.refresh(sent)
    db.refresh(replied)
    return [sent, replied]


@router.delete("", status_code=204)
def clear_conversation(user: User = Depends(require_role(Role.CUSTOMER)), db: Session = Depends(get_db)):
    """Starts a new conversation: the old one is no longer shown or sent to the model."""
    db.execute(delete(ChatMessage).where(ChatMessage.user_id == user.id))
    db.commit()
