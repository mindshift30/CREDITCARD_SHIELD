"""Integration checks against PostgreSQL, never against SQLite or production rows."""
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.base import Base
from app.database.seed import seed, seed_id
from app.database.session import get_engine
from app.models import schema as m


@pytest.fixture(scope="module")
def migrated():
    # All DDL and DML is rolled back. The public schema is never downgraded.
    name = "phase1_test_" + uuid4().hex
    with get_engine().connect() as conn:
        tx = conn.begin()
        try:
            conn.execute(text(f'CREATE SCHEMA "{name}"'))
            conn.execute(text(f'SET LOCAL search_path TO "{name}"'))
            cfg = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
            cfg.attributes["connection"] = conn
            command.upgrade(cfg, "head")
            yield conn, cfg, name
        finally:
            tx.rollback()


def test_migration_roundtrip(migrated):
    conn, cfg, name = migrated
    assert set(inspect(conn).get_table_names(schema=name)) == set(Base.metadata.tables) | {"alembic_version"}
    command.downgrade(cfg, "base")
    assert set(inspect(conn).get_table_names(schema=name)) <= {"alembic_version"}
    command.upgrade(cfg, "head")
    assert set(inspect(conn).get_table_names(schema=name)) == set(Base.metadata.tables) | {"alembic_version"}


@pytest.fixture
def db(migrated):
    conn, _, _ = migrated
    # Session rollback isolates each test, including the seed.
    with Session(bind=conn, join_transaction_mode="create_savepoint") as session:
        seed(session, include_external=True)
        yield session
        session.rollback()


def reject(db, row, sqlstate="23503"):
    with pytest.raises(IntegrityError) as error:
        with db.begin_nested():
            db.add(row)
            db.flush()
    assert error.value.orig.sqlstate == sqlstate


def bank(slug):
    return seed_id(slug)


def test_seed_idempotent_and_platform_role(db):
    seed(db, include_external=True)
    assert len(db.scalars(select(m.Organisation)).all()) == 2
    users = db.scalars(select(m.User)).all()
    assert len(users) == 7
    platform = [u for u in users if u.is_platform_admin]
    assert len(platform) == 1
    assert not db.scalars(select(m.Membership).where(
        m.Membership.user_id == platform[0].id)).all()
    for slug in ("bank-a", "bank-b"):
        org = bank(slug)
        assert set(db.scalars(select(m.Membership.role).where(
            m.Membership.organisation_id == org)).all()) == set(m.TENANT_ROLES)
        assert len(db.scalars(select(m.Customer).where(m.Customer.organisation_id == org)).all()) == 2
        assert len(db.scalars(select(m.Card).where(m.Card.organisation_id == org)).all()) == 2
    assert len(db.scalars(select(m.ModelActivation)).all()) == 0
    assert len(db.scalars(select(m.ModelVersion).where(m.ModelVersion.state == "candidate")).all()) == 2


def test_cross_tenant_card(db):
    reject(db, m.Card(organisation_id=bank("bank-a"), customer_id=seed_id("bank-b:customer-record"),
                      token="invalid", last_four="1234", status="active"))


def test_cross_tenant_customer_membership(db):
    reject(db, m.Customer(organisation_id=bank("bank-a"), user_id=seed_id("bank-b:customer"),
                          display_name="Fictional", synthetic_ref="invalid"))
    reject(db, m.Customer(organisation_id=bank("bank-a"), user_id=seed_id("bank-b:fraud_analyst"),
                          display_name="Fictional", synthetic_ref="invalid-2"))


def test_platform_role_not_a_membership(db):
    reject(db, m.Membership(organisation_id=bank("bank-a"), user_id=seed_id("platform-admin"),
                            role="platform_admin", status="active"), "23514")


def test_tenant_unique_keys(db):
    reject(db, m.Card(organisation_id=bank("bank-a"), customer_id=seed_id("bank-a:extra-customer"),
                      token="synthetic-bank-a-card-1", last_four="1234", status="active"), "23505")
    reject(db, m.Membership(organisation_id=bank("bank-a"), user_id=seed_id("bank-a:fraud_analyst"),
                            role="fraud_analyst", status="active"), "23505")


def make_transaction(db, slug):
    org = bank(slug)
    merchant = m.Merchant(organisation_id=org, fictional_ref="test-merchant", category="demo")
    device = m.Device(organisation_id=org, fictional_ref="test-device", device_type="demo")
    db.add_all([merchant, device])
    db.flush()
    row = m.Transaction(organisation_id=org, card_id=seed_id(slug + ":card:1"),
                        merchant_id=merchant.id, device_id=device.id, amount=Decimal("12.34"),
                        currency="INR", event_time=datetime.now(timezone.utc),
                        event_key="event-1", channel="demo", location="fictional")
    db.add(row)
    db.flush()
    return row


def test_cross_tenant_transaction_rule_case_and_model(db):
    a = make_transaction(db, "bank-a")
    b = make_transaction(db, "bank-b")
    # Independent tenants may reuse the same event key.
    assert a.event_key == b.event_key
    reject(db, m.Transaction(organisation_id=a.organisation_id, card_id=b.card_id,
        merchant_id=a.merchant_id, device_id=a.device_id, amount=Decimal("1"),
        currency="INR", event_time=datetime.now(timezone.utc), event_key="event-2",
        channel="demo", location="fictional"))
    reject(db, m.Transaction(organisation_id=a.organisation_id, card_id=a.card_id,
        merchant_id=b.merchant_id, device_id=a.device_id, amount=Decimal("1"),
        currency="INR", event_time=datetime.now(timezone.utc), event_key="event-3",
        channel="demo", location="fictional"))
    rule = m.Rule(organisation_id=b.organisation_id, name="test", definition={}, version=1)
    case = m.Case(organisation_id=b.organisation_id, transaction_id=b.id,
                  status="open", priority="normal")
    db.add_all([rule, case])
    db.flush()
    reject(db, m.RuleHit(organisation_id=a.organisation_id, transaction_id=a.id, rule_id=rule.id))
    reject(db, m.CaseNote(organisation_id=a.organisation_id, case_id=case.id,
                         author_id=seed_id("bank-a:fraud_analyst"), text="fictional"))
    reject(db, m.Alert(organisation_id=a.organisation_id, transaction_id=a.id,
                      case_id=case.id, severity="low"))
    version = seed_id("bank-b:external-model")
    reject(db, m.Prediction(organisation_id=a.organisation_id, transaction_id=a.id,
        model_version_id=version, model_scope_id=b.organisation_id, score=12, suggested_action="review"), "23514")
    reject(db, m.Prediction(organisation_id=a.organisation_id, transaction_id=a.id,
        model_version_id=version, model_scope_id=a.organisation_id, score=12, suggested_action="review"))
    shared = m.ModelVersion(organisation_id=None, version="test-shared", schema_hash="test",
                            artefact_ref="test", state="approved")
    db.add(shared)
    db.flush()
    db.add(m.Prediction(organisation_id=a.organisation_id, transaction_id=a.id,
        model_version_id=shared.id, model_scope_id=UUID(m.SHARED_MODEL_SCOPE),
        score=12, suggested_action="review"))
    db.flush()
    reject(db, m.ModelVersion(organisation_id=None, version="invalid", schema_hash="test",
                             artefact_ref="test", state="candidate"), "23514")


def test_all_tenant_tables_have_composite_identity(migrated):
    conn, _, name = migrated
    inspector = inspect(conn)
    for table in Base.metadata.sorted_tables:
        if "organisation_id" not in table.c:
            continue
        unique = [set(c["column_names"]) for c in inspector.get_unique_constraints(table.name, schema=name)]
        assert {"organisation_id", "id"} in unique, table.name
        for fk in inspector.get_foreign_keys(table.name, schema=name):
            parent = Base.metadata.tables[fk["referred_table"]]
            if "organisation_id" in parent.c:
                assert "organisation_id" in fk["constrained_columns"] or "model_scope_id" in fk["constrained_columns"], (table.name, fk)
