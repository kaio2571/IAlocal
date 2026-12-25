import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import http_router


class HttpRouterTests(unittest.TestCase):
    def test_exact_and_parameterized_routes_dispatch_with_parameters(self):
        registry = http_router.RouteRegistry()
        captured = []
        registry.register("GET", "/v1/items/{item_id}", lambda handler, params: captured.append(params["item_id"]), tags=("Items",))
        registry.register("POST", "/v1/items", lambda handler, params: captured.append("created"), tags=("Items",))
        self.assertTrue(registry.dispatch("GET", "/v1/items/abc-123", object()))
        self.assertTrue(registry.dispatch("POST", "/v1/items", object()))
        self.assertEqual(captured, ["abc-123", "created"])
        self.assertFalse(registry.dispatch("GET", "/v1/items/a/b", object()))

    def test_openapi_document_contains_parameters_schemas_and_security(self):
        registry = http_router.RouteRegistry()
        registry.register(
            "POST", "/v1/items/{item_id}", lambda handler, params: None,
            summary="Update item", tags=("Items",), auth="bearer_or_loopback",
            request_schema={"type": "object", "properties": {"name": {"type": "string"}}},
            response_schema={"type": "object"},
        )
        document = registry.openapi_spec(version="0.31.85")
        self.assertEqual(document["openapi"], "3.1.0")
        operation = document["paths"]["/v1/items/{item_id}"]["post"]
        self.assertEqual(operation["parameters"][0]["name"], "item_id")
        self.assertIn("requestBody", operation)
        self.assertEqual(operation["security"], [{"BearerAuth": []}, {}])


if __name__ == "__main__":
    unittest.main()
