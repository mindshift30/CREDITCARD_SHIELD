"""Idempotent, fictional Phase 1 fixtures. Run from backend: python -m app.database.seed."""
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid5

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.database.session import get_engine
from app.models.schema import (
    Card, Customer, Membership, ModelVersion, Organisation, Plan, Subscription,
    TENANT_ROLES, User,
)


def seed_id(label):
    return uuid5(NAMESPACE_URL, "cardshield:phase1:" + label)


def add(session, model, label, **values):
    key = seed_id(label)
    stmt = insert(model).values(id=key, **values).on_conflict_do_nothing(index_elements=["id"])
    session.execute(stmt)
    return key


def seed(session, include_external=False):
    from app.routers.auth import ensure_plans
    from sqlalchemy import select
    ensure_plans(session)
    plan = session.scalar(select(Plan.id).where(Plan.code=="enterprise_demo"))
    add(session, User, "platform-admin", email="platform-admin@example.invalid",
        password_hash="!disabled-seed-account", status="disabled", is_platform_admin=True)
    for name in ("Bank A", "Bank B"):
        slug = name.lower().replace(" ", "-")
        org = add(session, Organisation, slug, name=name, status="active", plan_id=plan)
        add(session, Subscription, slug + ":subscription", organisation_id=org,
            plan_id=plan, status="simulated_active")
        for role in TENANT_ROLES:
            user = add(session, User, slug + ":" + role, email=f"{slug}-{role}@example.invalid",
                       password_hash="!disabled-seed-account", status="disabled",
                       is_platform_admin=False)
            add(session, Membership, slug + ":membership:" + role,
                organisation_id=org, user_id=user, role=role, status="active")
            if role == "organisation_admin":
                session.execute(Organisation.__table__.update().where(Organisation.id==org, Organisation.owner_id.is_(None)).values(owner_id=user))
            if role == "customer":
                customer = add(session, Customer, slug + ":customer-record",
                               organisation_id=org, user_id=user,
                               display_name=f"{name} Fictional Customer 1", synthetic_ref="demo-customer-1")
        extra = add(session, Customer, slug + ":extra-customer",
                    organisation_id=org, user_id=None,
                    display_name=f"{name} Fictional Customer 2", synthetic_ref="demo-customer-2")
        for index, owner in enumerate((customer, extra), 1):
            add(session, Card, f"{slug}:card:{index}", organisation_id=org, customer_id=owner,
                token=f"synthetic-{slug}-card-{index}", last_four=f"{index:04d}", status="active")
        if include_external:
            # Contract fingerprint, not a claim about the original trained model's artifact.
            fields = "trans_date_trans_time,category,amt,city_pop,customer_age,lat,long,merch_lat,merch_long"
            add(session, ModelVersion, slug + ":external-model", organisation_id=org,
                version="external-api-candidate", schema_hash=sha256(fields.encode()).hexdigest(),
                artefact_ref="env:MODEL_API_URL", metrics_json={}, state="candidate")


def main():
    configured = bool(get_settings().model_api_url)
    with Session(get_engine()) as session, session.begin():
        seed(session, include_external=configured)
    print("Fictional Bank A / Bank B seed applied; external registry candidate:", configured)


if __name__ == "__main__":
    main()
