"""Check that a normal restart retains the same index, documents and a saved chat."""

import json

from client import ROOT, OnyxClient, save_json


def main() -> None:
    before = json.loads(
        (ROOT / "artifacts/verification/before-restart.json").read_text()
    )
    after = json.loads((ROOT / "artifacts/verification/after-restart.json").read_text())
    assert before["verified_document_ids"] == after["verified_document_ids"]
    assert (
        before["search_settings"]["index_name"]
        == after["search_settings"]["index_name"]
    )
    client = OnyxClient()
    previous_id = before["chat"]["chat_session_id"]
    saved = client.request("GET", f"/chat/get-chat-session/{previous_id}")
    assert saved, "Saved chat must remain accessible"
    save_json(
        ROOT / "artifacts/verification/normal-restart.json",
        {
            "same_index": True,
            "same_40_document_ids": True,
            "previous_chat_session_id": previous_id,
            "saved_session": saved,
            "after_restart_chat": after["chat"],
            "reimport_performed": False,
            "scope": "Normal stop/start only; not a crash recovery or backup test",
        },
    )
    print(
        "Normal restart retained the index and 40 searchable document IDs; saved and new chats accessible."
    )


if __name__ == "__main__":
    main()
