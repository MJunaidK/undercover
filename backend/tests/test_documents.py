import pytest
from fastapi.testclient import TestClient


def search(client: TestClient, query: str) -> list[dict[str, str]]:
    response = client.get("/api/documents/search", params={"query": query})
    assert response.status_code == 200
    return response.json()


@pytest.mark.parametrize(
    ("document", "count"), [("claims_manual", 14), ("policy_wording", 12)]
)
def test_list_sections_gives_each_section_a_number_and_a_title(
    client: TestClient, document: str, count: int
):
    sections = client.get(f"/api/documents/{document}/sections").json()
    assert len(sections) == count
    assert [s["number"] for s in sections] == [str(n) for n in range(1, count + 1)]
    assert all(s["title"] and s["document"] == document for s in sections)
    assert {s["document_title"] for s in sections} <= {
        "Claims manual",
        "Policy wording",
    }


def test_read_section_returns_the_text_of_the_manual(client: TestClient):
    section = client.get("/api/documents/claims_manual/sections/9").json()
    assert section["title"] == "Repeat claims"
    assert section["document_title"] == "Claims manual"
    assert "third claim within any 12 month period" in section["text"]
    assert "Meals without receipts" not in section["text"]


def test_read_section_returns_the_text_of_the_wording(client: TestClient):
    section = client.get("/api/documents/policy_wording/sections/10").json()
    assert section["title"] == "How we work out your payment"
    assert "deductible" in section["text"]


def test_unknown_documents_and_sections_return_404(client: TestClient):
    assert client.get("/api/documents/handbook/sections").status_code == 404
    assert client.get("/api/documents/handbook/sections/1").status_code == 404
    assert client.get("/api/documents/claims_manual/sections/99").status_code == 404


@pytest.mark.parametrize(
    ("query", "number"),
    [
        ("wild animals", "7"),
        ("meals without receipts", "10"),
        ("third claim in 12 months", "9"),
    ],
)
def test_search_finds_the_manual_section_in_the_top_three(
    client: TestClient, query: str, number: str
):
    hits = search(client, query)[:3]
    assert ("claims_manual", number) in [(h["document"], h["number"]) for h in hits]


def test_search_hits_name_the_document_section_and_an_excerpt(client: TestClient):
    hit = search(client, "meals without receipts")[0]
    assert hit["document"] == "claims_manual"
    assert hit["number"] == "10"
    assert hit["title"] == "Meals without receipts"
    assert "$35" in hit["excerpt"]
    assert len(hit["excerpt"]) <= 200


def test_search_looks_in_both_documents_and_returns_at_most_five(client: TestClient):
    hits = search(client, "claim payment")
    assert len(hits) <= 5
    assert {h["document"] for h in search(client, "payout deductible")} == {
        "claims_manual",
        "policy_wording",
    }


def test_a_search_that_matches_nothing_returns_an_empty_list(client: TestClient):
    assert search(client, "xyzzy") == []
    assert search(client, "") == []
