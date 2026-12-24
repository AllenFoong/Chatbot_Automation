"""Alembic migration：建出来的表要和 app/db/models.py 一模一样，而且拆得掉、能重建。"""

from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import inspect, text

from app.db.base import Base
from tests.database import alembic_config, schema_snapshot


def test_models_match_migrations(db_engine):
    with db_engine.connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []


def test_migrations_create_exactly_the_models(db_engine):
    """compare_metadata 不比较 CHECK：另外照 models.py 建一份，连约束、index 一起比。"""
    with db_engine.begin() as conn:
        conn.execute(text("DROP SCHEMA IF EXISTS models_check CASCADE"))
        conn.execute(text("CREATE SCHEMA models_check"))
        try:
            Base.metadata.create_all(conn.execution_options(schema_translate_map={None: "models_check"}))
            assert schema_snapshot(conn, "public") == schema_snapshot(conn, "models_check")
        finally:
            conn.execute(text("DROP SCHEMA models_check CASCADE"))


def test_downgrade_and_upgrade_again(db_engine):
    with db_engine.begin() as conn:
        command.downgrade(alembic_config(conn), "base")
        assert inspect(conn).get_table_names() == ["alembic_version"]
        command.upgrade(alembic_config(conn), "head")
        assert set(inspect(conn).get_table_names()) == set(Base.metadata.tables) | {"alembic_version"}


def test_0006_requests_confirmed_before_count_as_told(db_engine):
    """6a-2b 之前确认的请求没有通知的功能：升级后当作已经通知，不会跑进「要通知」。"""
    with db_engine.connect() as conn:
        trans = conn.begin()
        try:
            command.downgrade(alembic_config(conn), "0005")
            conn.execute(text("INSERT INTO services (code, name) VALUES ('S+P', 'Scaling')"))
            conn.execute(text("INSERT INTO customers (id, name) VALUES (1, 'Demo Old')"))
            conn.execute(text(
                "INSERT INTO appointment_requests (id, customer_id, service_code, status, handled_at) VALUES "
                "(1, 1, 'S+P', 'CONFIRMED', '2026-10-05 10:00+08'), (2, 1, 'S+P', 'PENDING', NULL)"))
            command.upgrade(alembic_config(conn), "head")
            rows = conn.execute(text("SELECT id, patient_told_at = handled_at FROM appointment_requests "
                                     "ORDER BY id")).all()
            assert [tuple(r) for r in rows] == [(1, True), (2, None)]
        finally:
            trans.rollback()


def test_0009_fills_the_first_price_list(db_engine):
    """已经有的诊所设定升级后有价目表；员工改过的不会被盖掉（只填空的）。"""
    with db_engine.connect() as conn:
        trans = conn.begin()
        try:
            command.downgrade(alembic_config(conn), "0008")
            conn.execute(text("DELETE FROM clinic_settings"))
            conn.execute(text("INSERT INTO clinic_settings (id, clinic_contact_id) VALUES (1, 34094)"))
            command.upgrade(alembic_config(conn), "head")
            info = conn.execute(text("SELECT price_info FROM clinic_settings")).scalar()
            assert "Invisalign" in info and "1100–1500" in info
        finally:
            trans.rollback()


def test_0009_repairs_a_database_that_ran_the_old_0008(db_engine):
    """开发电脑跑过旧的 0008（价目表）：写着 0008、有 price_info、没有 reminder_note → 补上，改过的价目表不变。"""
    with db_engine.connect() as conn:
        trans = conn.begin()
        try:
            command.downgrade(alembic_config(conn), "0007")
            conn.execute(text("DELETE FROM clinic_settings"))
            conn.execute(text("INSERT INTO clinic_settings (id, clinic_contact_id) VALUES (1, 34094)"))
            conn.execute(text("ALTER TABLE clinic_settings ADD COLUMN price_info text"))
            conn.execute(text("UPDATE clinic_settings SET price_info = 'Scaling: 120'"))
            conn.execute(text("UPDATE alembic_version SET version_num = '0008'"))
            command.upgrade(alembic_config(conn), "head")
            row = conn.execute(text("SELECT price_info, reminder_note, reminder_note_updated_at, "
                                    "reminder_note_updated_by FROM clinic_settings")).one()
            assert tuple(row) == ("Scaling: 120", None, None, None)
            command.downgrade(alembic_config(conn), "0007")         # 限制的名字也一样，退得回去
        finally:
            trans.rollback()


def test_0010_messages_already_answered_count_as_read(db_engine):
    """升级前的对话：后面有人回过的算看过；还没人回的不算。"""
    with db_engine.connect() as conn:
        trans = conn.begin()
        try:
            command.downgrade(alembic_config(conn), "0009")
            conn.execute(text("INSERT INTO wa_contacts (id, wa_phone) VALUES (901, '60120000901'), (902, '60120000902')"))
            conn.execute(text("INSERT INTO conversations (id, wa_contact_id) VALUES (901, 901), (902, 902)"))
            conn.execute(text(
                "INSERT INTO messages (id, conversation_id, sender, body) VALUES (9001, 901, 'CUSTOMER', 'a'), "
                "(9002, 901, 'BOT', 'b'), (9003, 901, 'CUSTOMER', 'c'), (9004, 902, 'CUSTOMER', 'd')"))
            command.upgrade(alembic_config(conn), "head")
            rows = conn.execute(text("SELECT id, ai_read_message_id FROM conversations WHERE id > 900 ORDER BY id"))
            assert [tuple(r) for r in rows] == [(901, 9001), (902, None)]
        finally:
            trans.rollback()
