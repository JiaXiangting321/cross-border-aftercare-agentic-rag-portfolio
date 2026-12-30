"""Regression tests for the new gating and partition boundaries."""

import unittest
from types import SimpleNamespace as Message
from unittest.mock import patch

import olist
from tau_retail import confirmed, violations


def question(text):
    return Message(role="user", content=text, tool_calls=None)


def assistant(text, calls=None):
    return Message(role="assistant", content=text, tool_calls=calls)


def tool(name, args, ident="0"):
    return Message(name=name, arguments=args, id=ident)


class RealDataTests(unittest.TestCase):
    def test_olist_requires_exact_authorized_order(self):
        with patch.object(olist, "sql") as execute:
            for target in ("b" * 32, "1'; DROP TABLE olist.orders; --"):
                with self.assertRaises(PermissionError):
                    olist.lookup("psql", "a" * 32, target, "order")
            execute.assert_not_called()

    def test_olist_separates_missing_order_and_missing_related_rows(self):
        for exists, expected in ((True, "no_records"), (False, "order_not_found")):
            with patch.object(olist, "sql", return_value='{"exists":%s,"records":[]}' % str(exists).lower()) as query:
                result = olist.lookup("psql", "b" * 32, "b" * 32, "payments")
                self.assertIn("BEGIN READ ONLY", query.call_args.args[1])
                self.assertEqual(result["state"], expected)

    def test_retail_blocks_order_until_ownership_is_established(self):
        order = tool("get_order_details", {"order_id": "#O1"})
        self.assertEqual(violations([], [order]), ["identity_missing", "order_ownership_not_verified"])

    def test_retail_never_treats_failed_calls_as_successful_duplicates(self):
        auth = tool("find_user_id_by_email", {"email": "example@invalid.test"})
        error = Message(role="tool", id="0", error=True, content="Error")
        self.assertEqual(violations([assistant(None, [auth]), error], [auth]), [])
        ok = Message(role="tool", id="0", error=False, content='"test_user"')
        self.assertIn("successful_duplicate", violations([assistant(None, [auth]), ok], [auth]))

    def test_retail_confirmation_must_name_requested_action_and_order(self):
        call = tool("return_delivered_order_items", {"order_id": "#O1"})
        self.assertTrue(confirmed([assistant("Please confirm the return for #O1."), question("Yes, proceed.")], call))
        self.assertFalse(confirmed([assistant("Please confirm the return for #O2."), question("Yes.")], call))
        self.assertFalse(confirmed([assistant("Please confirm the return for #O1."), question("Yes, but not for this one.")], call))

if __name__ == "__main__":
    unittest.main()
