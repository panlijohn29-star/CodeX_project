"""Update XC/AE/WMS password: reset one shared apex-system user to Apex@123.com!."""

from datetime import date, datetime, time
from decimal import Decimal
import os
import re

import pymysql

from platform_config import env_int, env_value


FEATURE = {
    "id": "update_password",
    "title": "Update XC/AE/WMS password",
    "category": "Tools",
    "description": "Reset one XC / AE / WMS account password to Apex@123.com! in apex-system.sys_user.",
    "supports_cancel": False,
    "output_type": "interactive",
    "input_schema": [],
    "template": "update_password.html",
}

SCHEMA = (env_value("SYS_USER_SCHEMA", "apex-system") or "apex-system").strip()
if not re.fullmatch(r"[A-Za-z0-9_-]+", SCHEMA):
    raise RuntimeError("SYS_USER_SCHEMA must contain letters, numbers, underscore or hyphen only")
TABLE = "`{0}`.`sys_user`".format(SCHEMA)
TABLE_LABEL = "{0}.sys_user".format(SCHEMA)

NEW_PASSWORD = "Apex@123.com!"
NEW_PASSWORD_HASH = "c87cfd124219bce80cfc37d9c4d0cab3"
NEW_SALT = "apex"
ACCOUNT_MAX_LENGTH = 45

SELECT_USER_SQL = (
    "SELECT u.user_id, u.account, u.name, u.company_id, u.status, u.system_link, "
    "u.latest_selected_system, u.lock_by_pwd, u.need_reset_email, "
    "u.password_modify_time, u.password_modify_by, u.last_login_time "
    "FROM {0} u WHERE u.account = %s ORDER BY u.user_id".format(TABLE)
)
SELECT_USER_FOR_UPDATE_SQL = (
    "SELECT u.user_id, u.account FROM {0} u WHERE u.account = %s ORDER BY u.user_id FOR UPDATE".format(TABLE)
)
UPDATE_PASSWORD_SQL = (
    "UPDATE {0} u SET u.`password` = %s, u.salt = %s, "
    "u.password_modify_time = NOW(), u.password_modify_by = u.account, "
    "u.lock_by_pwd = 0, u.last_login_time = NOW(), u.need_reset_email = 0 "
    "WHERE u.account = %s".format(TABLE)
)


def normalize_account(value):
    account = str(value or "").strip()
    if not account:
        raise ValueError("Username is required")
    if len(account) > ACCOUNT_MAX_LENGTH:
        raise ValueError("Username must be at most {0} characters".format(ACCOUNT_MAX_LENGTH))
    if any(ord(char) < 32 or ord(char) == 127 for char in account):
        raise ValueError("Username contains invalid control characters")
    return account


def _serialize(value):
    if isinstance(value, (datetime, date, time)):
        return value.isoformat(sep=" ") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return value


def _serialize_row(row):
    return {str(key).lower(): _serialize(value) for key, value in row.items()}


def load_config():
    missing = []
    config = {
        "host": env_value("XC_DB_HOST"),
        "user": env_value("XC_DB_USER"),
        "password": env_value("XC_DB_PASSWORD"),
    }
    for key, env_name in (("host", "XC_DB_HOST"), ("user", "XC_DB_USER"), ("password", "XC_DB_PASSWORD")):
        if not config[key]:
            missing.append(env_name)
    if missing:
        raise ValueError("Database configuration is incomplete. Missing: {0}.".format(", ".join(missing)))
    try:
        port = env_int("XC_DB_PORT", 3306)
    except ValueError as exc:
        raise ValueError("XC_DB_PORT must be an integer") from exc
    config.update({
        "port": port,
        "charset": env_value("XC_DB_CHARSET", "utf8mb4") or "utf8mb4",
        "cursorclass": pymysql.cursors.DictCursor,
        "connect_timeout": 20,
        "read_timeout": 60,
        "write_timeout": 60,
    })
    database = env_value("XC_DB_NAME")
    if database:
        config["database"] = database
    ssl_setting = str(env_value("XC_DB_SSL", "false")).strip().lower()
    if ssl_setting in {"1", "true", "yes", "on"}:
        config["ssl"] = {"check_hostname": True}
    return config


def _connect():
    if pymysql is None:
        raise RuntimeError("PyMySQL is not installed. Run pip install -r requirements.txt.")
    return pymysql.connect(**load_config())


def _lookup(connection, account, lock=False):
    sql = SELECT_USER_FOR_UPDATE_SQL if lock else SELECT_USER_SQL
    with connection.cursor() as cursor:
        cursor.execute(sql, (account,))
        return list(cursor.fetchall())


def preview_payload(account):
    normalized = normalize_account(account)
    connection = _connect()
    try:
        rows = _lookup(connection, normalized)
    finally:
        connection.close()
    if not rows:
        raise ValueError("Account not found: {0}".format(normalized))
    return {
        "ok": True,
        "account": normalized,
        "table": TABLE_LABEL,
        "count": len(rows),
        "multiple": len(rows) > 1,
        "matched": [_serialize_row(row) for row in rows],
        "new_password": NEW_PASSWORD,
    }


def execute_payload(account):
    normalized = normalize_account(account)
    connection = _connect()
    try:
        with connection.cursor() as cursor:
            cursor.execute(SELECT_USER_FOR_UPDATE_SQL, (normalized,))
            rows = list(cursor.fetchall())
            if not rows:
                raise ValueError("Account not found: {0}".format(normalized))
            cursor.execute(UPDATE_PASSWORD_SQL, (NEW_PASSWORD_HASH, NEW_SALT, normalized))
            updated = cursor.rowcount
            if updated != len(rows):
                raise RuntimeError(
                    "Updated {0} row(s), expected {1}. No changes were saved.".format(updated, len(rows))
                )
        connection.commit()
    except Exception:
        connection.rollback()
        raise
    finally:
        connection.close()
    return {
        "ok": True,
        "account": normalized,
        "table": TABLE_LABEL,
        "updated": updated,
        "new_password": NEW_PASSWORD,
        "message": "Password updated for {0} ({1} row(s))".format(normalized, updated),
    }


FEATURE.update({
    "preview_payload": preview_payload,
    "execute_payload": execute_payload,
})
