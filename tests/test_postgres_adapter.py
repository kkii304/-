from app.db import translate_postgres_sql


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
