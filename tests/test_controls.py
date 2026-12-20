import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

import tools
from agent import validate_tool_call
from tools import check_order, check_stock, draft_ticket, save_ticket


class TestValidation(unittest.TestCase):
    def test_valid_order_call(self):
        valid, args = validate_tool_call("check_order", {"order_id": "ORD-1001"})
        self.assertTrue(valid)
        self.assertEqual(args["order_id"], "ORD-1001")

    def test_unknown_tool_rejected(self):
        valid, _ = validate_tool_call("delete_order", {"order_id": "ORD-1001"})
        self.assertFalse(valid)

    def test_bad_order_id_rejected(self):
        valid, _ = validate_tool_call("check_order", {"order_id": "123"})
        self.assertFalse(valid)

    def test_bad_product_id_rejected(self):
        valid, _ = validate_tool_call("check_stock", {"product_id": "mouse"})
        self.assertFalse(valid)

    def test_empty_issue_rejected(self):
        valid, _ = validate_tool_call(
            "draft_ticket", {"order_id": "ORD-1001", "issue": "  "}
        )
        self.assertFalse(valid)


class TestUnknownRecords(unittest.TestCase):
    def test_unknown_order(self):
        result = check_order("ORD-9999")
        self.assertFalse(result["ok"])

    def test_unknown_product(self):
        result = check_stock("PRD-99")
        self.assertFalse(result["ok"])

    def test_draft_for_unknown_order_refused(self):
        result = draft_ticket("ORD-8888", "Never arrived")
        self.assertFalse(result["ok"])


class TestApprovalRule(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.original_path = tools.TICKETS_FILE
        tools.TICKETS_FILE = os.path.join(self.temp_dir.name, "tickets.json")

    def tearDown(self):
        tools.TICKETS_FILE = self.original_path
        self.temp_dir.cleanup()

    def test_draft_does_not_save(self):
        result = draft_ticket("ORD-1001", "Package is late")
        self.assertTrue(result["ok"])
        self.assertEqual(result["status"], "draft_not_saved")
        self.assertFalse(os.path.exists(tools.TICKETS_FILE))

    def test_save_without_confirmation_refused(self):
        draft = draft_ticket("ORD-1001", "Package is late")["draft"]
        result = save_ticket(draft, confirmed=False)
        self.assertFalse(result["ok"])
        self.assertFalse(os.path.exists(tools.TICKETS_FILE))

    def test_save_with_confirmation_works(self):
        draft = draft_ticket("ORD-1001", "Package is late")["draft"]
        result = save_ticket(draft, confirmed=True)
        self.assertTrue(result["ok"])
        self.assertTrue(os.path.exists(tools.TICKETS_FILE))


if __name__ == "__main__":
    unittest.main()