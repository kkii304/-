from app.db import PostgresConnection, translate_postgres_sql


def test_postgres_placeholder_and_transaction_translation():
    sql = "BEGIN IMMEDIATE; SELECT * FROM users WHERE id = ?"
    translated = translate_postgres_sql(sql)
    assert "BEGIN" in translated
    assert "IMMEDIATE" not in translated
    assert "%s" in translated
    assert "?" not in translated


def test_postgres_insert_ignore_translation():
    sql = "INSERT OR IGNORE INTO topic_documents(topic_id, document_id) VALUES (?, ?)"
    translated = translate_postgres_sql(sql)
    assert "INSERT OR IGNORE" not in translated
    assert translated.endswith("ON CONFLICT DO NOTHING")
    assert "%s" in translated


def test_postgres_case_condition_is_cast_to_boolean():
    translated = translate_postgres_sql(
        "SELECT CASE WHEN ? THEN 1 ELSE 0 END"
    )
    assert "CASE WHEN %s::boolean THEN" in translated


def test_postgres_connection_proxies_executemany():
    class RawConnection:
        def __init__(self):
            self.cursor_instance = RawCursor()

        def cursor(self):
            return self.cursor_instance

    class RawCursor:
        def __init__(self):
            self.called = None

        def executemany(self, sql, params):
            self.called = (sql, params)

    raw = RawConnection()
    connection = PostgresConnection(raw)
    params = [("one",), ("two",)]
    cursor = connection.executemany("INSERT INTO test VALUES (?)", params)
    assert cursor is raw.cursor_instance
    assert raw.cursor_instance.called == (
        "INSERT INTO test VALUES (%s)",
        params,
    )
