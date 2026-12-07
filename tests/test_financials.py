import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from fetch_financials import num, pick_accounts, scale, sec_series  # noqa: E402


class TestFinancials(unittest.TestCase):
    def test_num_handles_commas_dash_and_parentheses(self):
        self.assertEqual(num("1,234"), 1234.0)
        self.assertIsNone(num("-"))
        self.assertEqual(num("(500)"), -500.0)
        self.assertEqual(num("-300"), -300.0)

    def test_pick_accounts_prefers_id_then_name_and_ignores_balance_sheet(self):
        items = [
            {"sj_div": "BS", "account_id": "ifrs-full_Revenue", "account_nm": "매출액", "thstrm_amount": "1"},
            {"sj_div": "CIS", "account_id": "ifrs-full_Revenue", "account_nm": "수익(매출액)", "thstrm_amount": "100"},
            {"sj_div": "CIS", "account_id": "-표준계정코드 미사용-", "account_nm": "매출 원가", "thstrm_amount": "40"},
            {"sj_div": "CIS", "account_id": "dart_OperatingIncomeLoss", "account_nm": "영업이익", "thstrm_amount": "20"},
        ]
        acc = pick_accounts(items)
        self.assertEqual(acc["revenue"]["thstrm_amount"], "100")
        self.assertEqual(acc["cost_of_revenue"]["thstrm_amount"], "40")
        self.assertEqual(acc["operating_income"]["thstrm_amount"], "20")

    def test_sec_series_picks_concept_with_latest_data(self):
        facts = {
            "Revenues": {"units": {"USD": [{"frame": "CY2023Q1", "end": "2023-03-31", "val": 1}]}},
            "RevenueFromContractWithCustomerExcludingAssessedTax": {"units": {"USD": [
                {"frame": "CY2026Q2", "end": "2026-06-30", "val": 5},
                {"end": "2026-06-30", "val": 9}]}},
        }
        s = sec_series(facts, ["RevenueFromContractWithCustomerExcludingAssessedTax", "Revenues"])
        self.assertEqual(list(s), ["CY2026Q2"])

    def test_scale_rounds_to_unit(self):
        self.assertEqual(scale([{"revenue": 123456789, "operating_income": None}], 1e8)[0]["revenue"], 1.2)


if __name__ == "__main__":
    unittest.main()
