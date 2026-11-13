"""Photo diagnosis (app.ml.photo, POST /api/requests/photo-reading): a photo of the appliance read
into a draft complaint. Gemini is never called for real: gemini.generate is replaced with a stand-in
that returns whatever a test sets."""

import pytest
from sqlalchemy import select

from app.ml import gemini
from app.models import ComplaintCategory, Equipment, Role
from app.routes.service_requests import MAX_PHOTO_BYTES
from tests.conftest import log_in

JPEG = b"\xff\xd8\xff\xe0fake-jpeg-bytes"


def answer(**overrides):
    return {
        "is_appliance": True,
        "equipment_type": "Split AC",
        "brand": "Samsung",
        "model_number": "AR18TY3",
        "serial_number": "SN-1234",
        "error_code": "E4",
        "what_is_visible": "The indoor unit display shows E4.",
        "complaint": "My Samsung split AC shows error E4 and isn't cooling.",
        "likely_causes": ["Indoor temperature sensor fault", "Low refrigerant"],
        "category": "HVAC",
        "safety_concern": None,
    } | overrides


@pytest.fixture
def fake_gemini(monkeypatch):
    class Fake:
        answer = None
        calls: list = []

        def __call__(self, instructions, prompt, *, schema=None, max_tokens=400, images=()):
            self.calls.append({"prompt": prompt, "images": images})
            return self.answer

    fake = Fake()
    fake.calls = []
    monkeypatch.setattr(gemini, "generate", fake)
    return fake


@pytest.fixture
def customer(make_user):
    return make_user(Role.CUSTOMER, phone="+919000000001")


def add_equipment(db, user, name, kind, serial=None):
    item = Equipment(customer_id=user.customer.id, name=name, type=kind, serial_number=serial)
    db.add(item)
    db.commit()
    return item


def send(client, data=JPEG, content_type="image/jpeg", **form):
    return client.post("/api/requests/photo-reading", files={"photo": ("photo.jpg", data, content_type)}, data=form)


class TestPhotoReading:
    def test_reads_the_photo_into_a_draft(self, client, db_session, customer, fake_gemini):
        fake_gemini.answer = answer()
        log_in(client, customer.email)

        response = send(client, note="it stopped cooling")

        assert response.status_code == 200
        data = response.json()
        assert data["complaint"] == "My Samsung split AC shows error E4 and isn't cooling."
        assert data["error_code"] == "E4"
        assert data["likely_causes"] == ["Indoor temperature sensor fault", "Low refrigerant"]
        hvac = db_session.scalar(select(ComplaintCategory).where(ComplaintCategory.category_name == "HVAC"))
        assert data["category_id"] == hvac.id
        assert data["safety_warning"] is None
        assert fake_gemini.calls[0]["images"] == [(JPEG, "image/jpeg")]
        assert "it stopped cooling" in fake_gemini.calls[0]["prompt"]

    def test_matches_equipment_by_serial_number(self, client, db_session, customer, fake_gemini):
        add_equipment(db_session, customer, "Hall AC", "AC", serial="SN 9999")
        bedroom = add_equipment(db_session, customer, "Bedroom AC", "AC", serial="sn1234")
        fake_gemini.answer = answer()
        log_in(client, customer.email)

        assert send(client).json()["equipment_id"] == bedroom.id

    def test_matches_by_type_only_when_one_fits(self, client, db_session, customer, fake_gemini):
        fridge = add_equipment(db_session, customer, "Kitchen fridge", "Refrigerator")
        add_equipment(db_session, customer, "Hall AC", "Split AC")
        fake_gemini.answer = answer(serial_number=None, equipment_type="Refrigerator")
        log_in(client, customer.email)
        assert send(client).json()["equipment_id"] == fridge.id

        add_equipment(db_session, customer, "Garage fridge", "Refrigerator")
        assert send(client).json()["equipment_id"] is None

    def test_never_matches_another_customers_equipment(self, client, db_session, customer, make_user, fake_gemini):
        other = make_user(Role.CUSTOMER, email="other@example.com")
        add_equipment(db_session, other, "Their AC", "Split AC", serial="SN-1234")
        fake_gemini.answer = answer()
        log_in(client, customer.email)

        assert send(client).json()["equipment_id"] is None

    def test_staff_match_the_chosen_customers_equipment(self, client, db_session, customer, make_user, fake_gemini):
        admin = make_user(Role.ADMIN)
        item = add_equipment(db_session, customer, "Bedroom AC", "AC", serial="SN-1234")
        fake_gemini.answer = answer()
        log_in(client, admin.email)

        assert send(client, customer_id=str(customer.customer.id)).json()["equipment_id"] == item.id

    @pytest.mark.parametrize(
        "overrides",
        [
            {"safety_concern": "scorch marks around the terminal"},
            {"complaint": "There is smoke coming from the AC."},
        ],
    )
    def test_a_safety_concern_adds_a_warning(self, client, customer, fake_gemini, overrides):
        fake_gemini.answer = answer(**overrides)
        log_in(client, customer.email)

        warning = send(client).json()["safety_warning"]

        assert "Switch it off at the wall" in warning

    def test_not_an_appliance(self, client, customer, fake_gemini):
        fake_gemini.answer = answer(is_appliance=False)
        log_in(client, customer.email)

        response = send(client)

        assert response.status_code == 422
        assert "doesn't look like an appliance" in response.json()["detail"]

    @pytest.mark.parametrize("bad", [None, "free text", {"is_appliance": True, "complaint": "  "}])
    def test_falls_back_to_typing_when_gemini_fails(self, client, customer, fake_gemini, bad):
        fake_gemini.answer = bad
        log_in(client, customer.email)

        response = send(client)

        assert response.status_code == 503
        assert "Describe the problem below" in response.json()["detail"]

    def test_rejects_non_images_and_oversized_photos(self, client, customer, fake_gemini):
        log_in(client, customer.email)

        assert send(client, data=b"%PDF", content_type="application/pdf").status_code == 400
        assert send(client, data=b"x" * (MAX_PHOTO_BYTES + 1)).status_code == 400
        assert fake_gemini.calls == []

    def test_needs_a_login(self, client):
        assert send(client).status_code == 401
