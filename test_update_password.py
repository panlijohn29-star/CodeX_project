import unittest
from datetime import datetime
from unittest.mock import MagicMock, patch

import features.update_password as m


class NormalizeTests(unittest.TestCase):
    def test_trims_and_allows_spaces(self):
        self.assertEqual(m.normalize_account("  MUHAMMAD IBRAHIM  "), "MUHAMMAD IBRAHIM")
        self.assertEqual(m.normalize_account("juana.ordz"), "juana.ordz")

    def test_rejects_empty_and_too_long(self):
        for value in ("", "   ", None, "x" * 46):
            with self.assertRaises(ValueError):
                m.normalize_account(value)

    def test_rejects_control_characters(self):
        with self.assertRaises(ValueError):
            m.normalize_account("user\nname")


class ConfigTests(unittest.TestCase):
    def test_uses_xc_db_configuration(self):
        values = {
            "XC_DB_HOST": "db.example.com",
            "XC_DB_USER": "writer",
            "XC_DB_PASSWORD": "secret",
            "XC_DB_PORT": "3307",
            "XC_DB_CHARSET": "utf8mb4",
            "XC_DB_NAME": "apex",
            "XC_DB_SSL": "true",
        }
        with patch.object(m, "env_value", side_effect=lambda name, default=None: values.get(name, default)), \
                patch.object(m, "env_int", side_effect=lambda name, default: int(values.get(name, default))):
            config = m.load_config()
        self.assertEqual(config["host"], "db.example.com")
        self.assertEqual(config["user"], "writer")
        self.assertEqual(config["password"], "secret")
        self.assertEqual(config["port"], 3307)
        self.assertEqual(config["database"], "apex")
        self.assertEqual(config["ssl"], {"check_hostname": True})

    def test_missing_configuration(self):
        with patch.object(m, "env_value", return_value=None):
            with self.assertRaises(ValueError) as ctx:
                m.load_config()
        self.assertIn("XC_DB_HOST", str(ctx.exception))


class PreviewTests(unittest.TestCase):
    def test_preview_returns_matched_rows(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = [{
            "user_id": 7, "account": "jdoe", "name": "John Doe", "company_id": 1,
            "status": 1, "system_link": "XC,WMS", "latest_selected_system": "AE",
            "lock_by_pwd": 1, "need_reset_email": 1,
            "password_modify_time": datetime(2026, 1, 1, 8, 30, 0),
            "password_modify_by": "admin", "last_login_time": None,
        }]
        with patch.object(m, "_connect", return_value=connection):
            result = m.preview_payload(" jdoe ")
        self.assertTrue(result["ok"])
        self.assertEqual(result["account"], "jdoe")
        self.assertEqual(result["count"], 1)
        self.assertFalse(result["multiple"])
        self.assertEqual(result["matched"][0]["password_modify_time"], "2026-01-01 08:30:00")
        self.assertEqual(cursor.execute.call_args[0][1], ("jdoe",))
        connection.close.assert_called_once()

    def test_preview_not_found(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = []
        with patch.object(m, "_connect", return_value=connection):
            with self.assertRaises(ValueError) as ctx:
                m.preview_payload("missing")
        self.assertIn("missing", str(ctx.exception))
        connection.close.assert_called_once()

    def test_preview_multiple_rows_flagged(self):
        connection = MagicMock()
        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchall.return_value = [
            {"user_id": 1, "account": "dup", "name": "A"},
            {"user_id": 2, "account": "dup", "name": "B"},
        ]
        with patch.object(m, "_connect", return_value=connection):
            result = m.preview_payload("dup")
        self.assertEqual(result["count"], 2)
        self.assertTrue(result["multiple"])


class ExecuteTests(unittest.TestCase):
    def setUp(self):
        self.connection = MagicMock()
        self.cursor = self.connection.cursor.return_value.__enter__.return_value

    def test_execute_updates_with_exact_values_and_commits(self):
        self.cursor.fetchall.return_value = [{"user_id": 7, "account": "jdoe"}]
        self.cursor.rowcount = 1
        with patch.object(m, "_connect", return_value=self.connection):
            result = m.execute_payload("jdoe")
        self.assertTrue(result["ok"])
        self.assertEqual(result["updated"], 1)
        select_sql = self.cursor.execute.call_args_list[0][0][0]
        self.assertIn("FOR UPDATE", select_sql)
        update_sql, update_args = self.cursor.execute.call_args_list[1][0]
        for fragment in (
            "u.`password` = %s", "u.salt = %s", "u.password_modify_time = NOW()",
            "u.password_modify_by = u.account", "u.lock_by_pwd = 0",
            "u.last_login_time = NOW()", "u.need_reset_email = 0", "WHERE u.account = %s",
        ):
            self.assertIn(fragment, update_sql)
        self.assertIn("`apex-system`.`sys_user`", update_sql)
        self.assertEqual(update_args, ("c87cfd124219bce80cfc37d9c4d0cab3", "apex", "jdoe"))
        self.connection.commit.assert_called_once()
        self.connection.rollback.assert_not_called()
        self.connection.close.assert_called_once()

    def test_execute_missing_account_rolls_back(self):
        self.cursor.fetchall.return_value = []
        with patch.object(m, "_connect", return_value=self.connection):
            with self.assertRaises(ValueError):
                m.execute_payload("missing")
        self.connection.rollback.assert_called_once()
        self.connection.commit.assert_not_called()
        self.connection.close.assert_called_once()

    def test_execute_rowcount_mismatch_rolls_back(self):
        self.cursor.fetchall.return_value = [{"user_id": 7, "account": "jdoe"}]
        self.cursor.rowcount = 0
        with patch.object(m, "_connect", return_value=self.connection):
            with self.assertRaises(RuntimeError):
                m.execute_payload("jdoe")
        self.connection.rollback.assert_called_once()
        self.connection.commit.assert_not_called()
        self.connection.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
