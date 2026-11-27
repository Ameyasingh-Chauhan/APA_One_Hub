"""A customer can never read another customer's case or document, nor reach broker-only routes (docs/01 §5)."""

from __future__ import annotations

from tests.conftest import make_png


def test_customer_cannot_read_another_customers_case(client, broker, customer, new_case):
    other = new_case("CUS-1002")                                  # Wanjiru's case, created by the broker
    assert client.get(f"/api/cases/{other}", headers=customer).status_code == 403
    mine = new_case("CUS-1001")
    assert client.get(f"/api/cases/{mine}", headers=customer).status_code == 200


def test_customer_cannot_read_another_customers_documents(client, broker, customer, new_case, upload):
    other = new_case("CUS-1002")
    doc = upload(other)
    for suffix in ("", "/file", "/thumb"):
        assert client.get(f"/api/documents/{doc['id']}{suffix}", headers=customer).status_code == 403, suffix
    assert client.get(f"/api/documents/{doc['id']}/file", headers=broker).status_code == 200


def test_customer_cannot_upload_to_or_list_other_cases(client, customer, new_case):
    other = new_case("CUS-1002")
    r = client.post(f"/api/cases/{other}/documents", files=[("files", ("a.png", make_png()))], headers=customer)
    assert r.status_code == 403
    listed = client.get("/api/cases", headers=customer).json()["data"]["items"]
    assert all(c["customerId"] == "CUS-1001" for c in listed)


def test_customer_blocked_from_broker_routes(client, customer, new_case):
    cid = new_case("CUS-1001")
    assert client.post(f"/api/cases/{cid}/extract", json={}, headers=customer).status_code == 403
    assert client.post(f"/api/cases/{cid}/validate", headers=customer).status_code == 403
    assert client.get("/api/customers", headers=customer).status_code == 403
    assert client.get(f"/api/cases/{cid}/audit", headers=customer).status_code == 403
    assert client.post("/api/workflows/WF-02/start", json={"entityId": cid}, headers=customer).status_code == 403


def test_customer_view_hides_internal_fields(client, customer, new_case):
    cid = new_case("CUS-1001")
    own = client.get(f"/api/cases/{cid}", headers=customer).json()["data"]
    for leaked in ("validation", "extraction", "case", "sla", "gates", "assignedUnderwriterUserId", "runs"):
        assert leaked not in own
    assert own["step"]["label"] == "Submitted"


def test_unauthenticated_requests_are_rejected(client):
    assert client.get("/api/cases").status_code == 401
    assert client.get("/api/documents/DOC-x/file").status_code == 401


def test_upload_validation_messages(client, broker, new_case):
    cid = new_case()
    bad = client.post(f"/api/cases/{cid}/documents", files=[("files", ("x.exe", b"MZ0000"))], headers=broker).json()
    assert bad["error"]["code"] == "FILE_TYPE_NOT_ALLOWED"
    fake = client.post(f"/api/cases/{cid}/documents", files=[("files", ("scan.pdf", b"not a pdf"))], headers=broker).json()
    assert fake["error"]["code"] == "FILE_TYPE_MISMATCH"
    huge = client.post(f"/api/cases/{cid}/documents", files=[("files", ("big.pdf", b"%PDF" + b"0" * (21 * 1024 * 1024)))],
                       headers=broker).json()
    assert huge["error"]["code"] == "FILE_TOO_LARGE" and "20 MB" in huge["error"]["message"]


def test_original_filename_never_becomes_a_path(client, broker, new_case, upload):
    doc = upload(new_case(), filename="..\\..\\evil name.png")
    assert doc["storedPath"].startswith("uploads/DOC-") and ".." not in doc["storedPath"]
    assert "\\" not in doc["originalFilename"] and "/" not in doc["originalFilename"]
