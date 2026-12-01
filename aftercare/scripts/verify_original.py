"""Register/login and record the original deployment's authenticated surfaces."""

from client import ROOT, OnyxClient, save_json


def main() -> None:
    client = OnyxClient(register=True)
    report = {}
    for route in (
        "/users/me",
        "/settings",
        "/search-settings/get-current-search-settings",
        "/persona",
        "/llm/provider",
        "/tool",
    ):
        try:
            value = client.request("GET", route)
            report[route] = value
            print(route, "OK")
        except Exception as error:
            report[route] = {"error": str(error)}
            print(route, type(error).__name__, str(error))
    save_json(ROOT / "artifacts/verification/original-surfaces.json", report)


if __name__ == "__main__":
    main()
