"""The customer help chatbot (app.ml.chat, app.routes.chat): who can use it, the safety rule, what
facts the model is given (and that they're only the customer's own), the fallback when Gemini
fails, and the saved conversation. Gemini is never called for real: gemini.generate is replaced."""

import pytest

from app.config import get_settings
from app.ml import chat
from app.models import KnowledgeBaseEntry, RequestStatus, Role, ServiceRequest
from tests.conftest import log_in

KB_ENTRY = KnowledgeBaseEntry(
    equipment_type="Air conditioner", issue_pattern="Water leaking indoors", suggested_fix="Clear the drain hose."
)


@pytest.fixture
def customer(make_user):
    return make_user(Role.CUSTOMER, email="customer@example.com")


@pytest.fixture
def other_customer(make_user):
    return make_user(Role.CUSTOMER, email="other@example.com")


@pytest.fixture
def key(monkeypatch):
    monkeypatch.setattr(get_settings(), "gemini_api_key", "test-key")


@pytest.fixture
def kb(monkeypatch):
    """What the knowledge-base search returns; empty unless a test fills it."""
    matches = []
    monkeypatch.setattr(chat, "suggest_fixes", lambda db, description, *, shop_id, limit=3: matches)
    return matches


@pytest.fixture
def fake_gemini(monkeypatch, key, kb):
    """Replaces the Gemini call. Set .answer to what it returns; .calls records (instructions, prompt)."""

    class Fake:
        answer = {"reply": "Check the drain hose.", "offer_request": False, "complaint": None}
        calls = []

        def __call__(self, instructions, prompt, *, schema=None, max_tokens=400):
            self.calls.append((instructions, prompt))
            return self.answer

    fake = Fake()
    monkeypatch.setattr(chat.gemini, "generate", fake)
    return fake


def add_request(db_session, user, description, status=RequestStatus.OPEN):
    request = ServiceRequest(customer_id=user.customer.id, description=description, status=status)
    db_session.add(request)
    db_session.commit()
    return request


def send(client, message):
    return client.post("/api/chat", json={"message": message})


class TestAccess:
    def test_needs_login(self, client):
        assert client.get("/api/chat").status_code == 401

    @pytest.mark.parametrize("role", [Role.ADMIN, Role.TECHNICIAN])
    def test_customers_only(self, client, make_user, role):
        staff = make_user(role)
        log_in(client, staff.email)

        assert client.get("/api/chat").status_code == 403
        assert send(client, "hello").status_code == 403

    def test_empty_message_is_rejected(self, client, customer, fake_gemini):
        log_in(client, customer.email)

        response = send(client, "   ")

        assert response.status_code == 400
        assert fake_gemini.calls == []

    def test_long_message_is_rejected(self, client, customer, fake_gemini):
        log_in(client, customer.email)

        assert send(client, "a" * 1001).status_code == 400


class TestAiReply:
    def test_reply_is_saved_and_returned(self, client, customer, fake_gemini):
        log_in(client, customer.email)

        response = send(client, "AC is leaking water")

        assert response.status_code == 200
        sent, replied = response.json()
        assert (sent["sender"], sent["text"]) == ("customer", "AC is leaking water")
        assert (replied["sender"], replied["text"], replied["source"]) == ("assistant", "Check the drain hose.", "ai")
        assert replied["suggested_complaint"] is None
        assert [m["text"] for m in client.get("/api/chat").json()] == ["AC is leaking water", "Check the drain hose."]

    def test_offer_carries_the_complaint(self, client, customer, fake_gemini):
        fake_gemini.answer = {"reply": "Shall I raise it?", "offer_request": True, "complaint": "AC leaks water indoors."}
        log_in(client, customer.email)

        replied = send(client, "AC la thanni leak aagudhu").json()[1]

        assert replied["suggested_complaint"] == "AC leaks water indoors."

    def test_offer_without_complaint_uses_the_message(self, client, customer, fake_gemini):
        fake_gemini.answer = {"reply": "Shall I raise it?", "offer_request": True, "complaint": None}
        log_in(client, customer.email)

        replied = send(client, "fridge not cooling at all").json()[1]

        assert replied["suggested_complaint"] == "fridge not cooling at all"

    def test_prompt_has_the_facts_and_the_conversation(self, client, db_session, customer, fake_gemini, kb):
        kb.append((KB_ENTRY, 0.6))
        add_request(db_session, customer, "AC not cooling", RequestStatus.IN_PROGRESS)
        log_in(client, customer.email)
        send(client, "hello")

        send(client, "my AC is leaking")

        instructions, prompt = fake_gemini.calls[-1]
        assert customer.shop.name in instructions
        assert "Clear the drain hose." in prompt
        assert 'AC not cooling". Status: in progress; no technician assigned yet' in prompt
        assert "Customer: hello\nAssistant: Check the drain hose." in prompt
        assert prompt.endswith("Customer's latest message: my AC is leaking")

    def test_prompt_never_has_another_customers_requests(
        self, client, db_session, customer, other_customer, fake_gemini
    ):
        add_request(db_session, customer, "My own AC")
        add_request(db_session, other_customer, "Someone else's fridge")
        log_in(client, customer.email)

        send(client, "what is my status")

        prompt = fake_gemini.calls[-1][1]
        assert "My own AC" in prompt
        assert "Someone else's fridge" not in prompt

    def test_prompt_only_has_recent_turns(self, client, db_session, customer, fake_gemini):
        log_in(client, customer.email)
        for n in range(8):
            send(client, f"message {n}")

        prompt = fake_gemini.calls[-1][1]

        # 7 earlier messages and their 7 replies, of which only the last HISTORY_TURNS are sent.
        assert "message 1\n" not in prompt
        assert "Customer: message 2" in prompt


class TestSafetyRule:
    @pytest.mark.parametrize("message", ["smoke coming from my AC", "ஏசி ல இருந்து புகை வருது", "washing machine la current adi"])
    def test_danger_gets_the_fixed_answer_without_ai(self, client, customer, fake_gemini, message):
        log_in(client, customer.email)

        replied = send(client, message).json()[1]

        assert replied["source"] == "safety_rule"
        assert "switch it off at the wall" in replied["text"]
        assert replied["suggested_complaint"] == message
        assert fake_gemini.calls == []


class TestFallback:
    def test_no_key_lists_the_matching_fixes(self, client, customer, kb):
        kb.append((KB_ENTRY, 0.6))
        log_in(client, customer.email)

        replied = send(client, "AC is leaking water").json()[1]

        assert replied["source"] == "rules"
        assert "Water leaking indoors: Clear the drain hose." in replied["text"]
        assert replied["suggested_complaint"] == "AC is leaking water"

    def test_gemini_failure_falls_back(self, client, customer, fake_gemini, kb):
        fake_gemini.answer = None
        kb.append((KB_ENTRY, 0.6))
        log_in(client, customer.email)

        replied = send(client, "AC is leaking water").json()[1]

        assert replied["source"] == "rules"

    def test_empty_ai_reply_falls_back(self, client, customer, fake_gemini):
        fake_gemini.answer = {"reply": "  ", "offer_request": False, "complaint": None}
        log_in(client, customer.email)

        assert send(client, "AC is leaking water").json()[1]["source"] == "rules"

    def test_status_question_lists_own_requests(self, client, db_session, customer, other_customer, kb):
        add_request(db_session, customer, "AC not cooling", RequestStatus.IN_PROGRESS)
        add_request(db_session, other_customer, "Someone else's fridge")
        log_in(client, customer.email)

        replied = send(client, "what is my request status").json()[1]

        assert "AC not cooling: in progress" in replied["text"]
        assert "Someone else's fridge" not in replied["text"]
        assert replied["suggested_complaint"] is None

    def test_status_question_without_requests(self, client, customer, kb):
        log_in(client, customer.email)

        assert "haven't raised any requests" in send(client, "status?").json()[1]["text"]

    def test_greeting_gets_no_offer(self, client, customer, kb):
        log_in(client, customer.email)

        replied = send(client, "hi").json()[1]

        assert "Describe the problem" in replied["text"]
        assert replied["suggested_complaint"] is None


class TestConversation:
    def test_new_chat_clears_only_your_own(self, client, customer, other_customer, kb):
        log_in(client, other_customer.email)
        send(client, "hello from the other customer")
        log_in(client, customer.email)
        send(client, "hello")

        assert client.delete("/api/chat").status_code == 204

        assert client.get("/api/chat").json() == []
        log_in(client, other_customer.email)
        assert len(client.get("/api/chat").json()) == 2

    def test_each_customer_sees_only_their_own(self, client, customer, other_customer, kb):
        log_in(client, customer.email)
        send(client, "my message")
        log_in(client, other_customer.email)

        assert client.get("/api/chat").json() == []
