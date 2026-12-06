from fastapi.testclient import TestClient

METHODS = {"get", "post", "put", "patch", "delete"}


def operations(client: TestClient):
    schema = client.get("/openapi.json").json()
    for path, item in schema["paths"].items():
        for method, operation in item.items():
            if method in METHODS:
                yield path, method, operation, schema


def test_every_operation_has_an_id_and_a_one_line_docstring(client: TestClient):
    seen = list(operations(client))
    assert len(seen) >= 8
    ids = [operation["operationId"] for _, _, operation, _ in seen]
    assert len(set(ids)) == len(ids)
    for path, method, operation, _ in seen:
        description = operation["description"].strip()
        assert description, (path, method)
        assert "\n" not in description, (path, method)


def test_no_operation_has_optional_inputs(client: TestClient):
    for path, method, operation, schema in operations(client):
        for parameter in operation.get("parameters", []):
            assert parameter["required"], (path, method, parameter["name"])
        body = operation.get("requestBody")
        if body:
            assert body["required"], (path, method)
            name = body["content"]["application/json"]["schema"]["$ref"].split("/")[-1]
            model = schema["components"]["schemas"][name]
            assert set(model["properties"]) == set(model["required"]), (path, method)
