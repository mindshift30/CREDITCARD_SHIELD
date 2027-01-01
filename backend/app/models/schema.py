from __future__ import annotations

from uuid import uuid4

from sqlalchemy import (
    LargeBinary, BigInteger, Boolean, CheckConstraint, Computed, DateTime, ForeignKey,
    ForeignKeyConstraint, Integer, Numeric, String, Text, UniqueConstraint,
    Uuid, func, text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import mapped_column

from app.database.base import Base

# The all-zero UUID represents the shared model scope; it is never an organisation.
SHARED_MODEL_SCOPE = "00000000-0000-0000-0000-000000000000"
TENANT_ROLES = ("organisation_admin", "fraud_analyst", "customer")
ROLE_CHECK = "role IN ('organisation_admin', 'fraud_analyst', 'customer')"


def pk():
    return mapped_column(Uuid, primary_key=True, default=uuid4)


def uid(nullable=False):
    return mapped_column(Uuid, nullable=nullable)


def string(length=255, nullable=False):
    return mapped_column(String(length), nullable=nullable)


def timestamp(nullable=False, default_now=False):
    return mapped_column(DateTime(timezone=True), nullable=nullable,
                         server_default=func.now() if default_now else None)


def json_object():
    return mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))


def money():
    return mapped_column(Numeric(18, 2), nullable=False)


def uq(*columns):
    return UniqueConstraint(*columns)


def tenant_fk(column, table, target="id"):
    return ForeignKeyConstraint(
        ["organisation_id", column], [f"{table}.organisation_id", f"{table}.{target}"]
    )


def model_fk():
    # The scope is explicitly included so a NULL organisation cannot bypass an FK.
    return ForeignKeyConstraint(
        ["model_scope_id", "model_version_id"], ["model_versions.scope_id", "model_versions.id"]
    )


def model_scope_check():
    return CheckConstraint(
        f"model_scope_id = organisation_id OR model_scope_id = '{SHARED_MODEL_SCOPE}'::uuid",
        name="valid_model_scope",
    )


def tenant_constraints(*extra):
    return (uq("organisation_id", "id"), *extra)


class Identified:
    id = pk()


class TenantOwned(Identified):
    organisation_id = mapped_column(Uuid, ForeignKey("organisations.id"), nullable=False, index=True)


class Plan(Identified, Base):
    __tablename__ = "plans"
    code = mapped_column(String(50), nullable=False, unique=True)
    limits = json_object()


class Organisation(Identified, Base):
    owner_id = mapped_column(Uuid, ForeignKey("users.id"), nullable=True)
    custom_limits = json_object()
    autoencoder_version = string(80, nullable=True)
    portal_settings = json_object()
    __tablename__ = "organisations"
    live_sequence = mapped_column(BigInteger,nullable=False,server_default=text("0"))
    name = string()
    status = string(30)
    plan_id = mapped_column(Uuid, ForeignKey("plans.id"), nullable=False)
    created_at = timestamp(default_now=True)
    __table_args__ = (CheckConstraint(f"id <> '{SHARED_MODEL_SCOPE}'::uuid", name="not_shared_scope"),)


class User(Identified, Base):
    __tablename__ = "users"
    email = mapped_column(String(320), nullable=False, unique=True)
    name = mapped_column(String(120), nullable=False, server_default=text("'Demo user'"))
    password_hash = string(512)
    status = string(30)
    is_platform_admin = mapped_column(Boolean, nullable=False, server_default=text('false'))


class Membership(TenantOwned, Base):
    __tablename__ = "memberships"
    user_id = mapped_column(Uuid, ForeignKey("users.id"), nullable=False)
    role = string(40)
    status = string(30)
    __table_args__ = tenant_constraints(uq("organisation_id", "user_id"), CheckConstraint(ROLE_CHECK, name="tenant_role"))


class Invitation(TenantOwned, Base):
    __tablename__ = "invitations"
    email = string(320)
    role = string(40)
    token_hash = mapped_column(String(255), unique=True, nullable=False)
    expires_at = timestamp()
    status = mapped_column(String(30), nullable=False, server_default=text("'pending'"))
    __table_args__ = tenant_constraints(CheckConstraint(ROLE_CHECK, name="tenant_role"), CheckConstraint("status IN ('pending', 'accepted', 'revoked')", name="invitation_status"))


class Customer(TenantOwned, Base):
    __tablename__ = "customers"
    user_id = uid(nullable=True)
    display_name = string()
    synthetic_ref = string(100)
    __table_args__ = tenant_constraints(
        uq("organisation_id", "synthetic_ref"), uq("organisation_id", "user_id"),
        tenant_fk("user_id", "memberships", "user_id"),
    )


class Card(TenantOwned, Base):
    __tablename__ = "cards"
    customer_id = uid()
    token = string(255)
    last_four = string(4)
    status = string(30)
    __table_args__ = tenant_constraints(
        uq("organisation_id", "token"), tenant_fk("customer_id", "customers"),
        CheckConstraint("last_four ~ '^[0-9]{4}$'", name="last_four_digits"),
    )


class Merchant(TenantOwned, Base):
    __tablename__ = "merchants"
    fictional_ref = string(100)
    category = string(100)
    __table_args__ = tenant_constraints(uq("organisation_id", "fictional_ref"))


class Device(TenantOwned, Base):
    __tablename__ = "devices"
    fictional_ref = string(100)
    device_type = string(100)
    __table_args__ = tenant_constraints(uq("organisation_id", "fictional_ref"))


class Transaction(TenantOwned, Base):
    __tablename__ = "transactions"
    live_sequence = mapped_column(BigInteger,nullable=False,server_default=text("0"))
    card_id = uid()
    merchant_id = uid()
    device_id = uid()
    amount = money()
    currency = string(3)
    event_time = timestamp()
    event_key = string(255)
    channel = string(50)
    location = string(255)
    features_json = json_object()
    scoring_status = mapped_column(String(30), nullable=False, server_default=text("'unavailable'"))
    scoring_reason = string(100, nullable=True)
    risk_bucket = mapped_column(String(30), nullable=False, server_default=text("'unavailable'"))
    suggested_action = mapped_column(String(50), nullable=False, server_default=text("'simulated_review'"))
    __table_args__ = tenant_constraints(
        uq("organisation_id", "event_key"), tenant_fk("card_id", "cards"),
        uq("organisation_id","live_sequence"), CheckConstraint("live_sequence > 0",name="positive_live_sequence"),
        tenant_fk("merchant_id", "merchants"), tenant_fk("device_id", "devices"),
        CheckConstraint("amount >= 0", name="nonnegative_amount"),
    )


class ModelVersion(Identified, Base):
    __tablename__ = "model_versions"
    organisation_id = mapped_column(Uuid, ForeignKey("organisations.id"), nullable=True, index=True)
    scope_id = mapped_column(
        Uuid, Computed(f"coalesce(organisation_id, '{SHARED_MODEL_SCOPE}'::uuid)", persisted=True),
        nullable=False,
    )
    version = string(100)
    schema_hash = string(128)
    artefact_ref = string(512)
    metrics_json = json_object()
    state = string(30)
    __table_args__ = (
        uq("organisation_id", "id"), uq("scope_id", "id"), uq("scope_id", "version"),
        CheckConstraint("organisation_id IS NOT NULL OR state = 'approved'", name="shared_must_be_approved"),
    )


class Prediction(TenantOwned, Base):
    __tablename__ = "predictions"
    transaction_id = uid()
    model_version_id = uid()
    model_scope_id = uid()
    score = mapped_column(Numeric(8, 4), nullable=False)
    anomaly_score = mapped_column(Numeric(12, 6), nullable=True)
    explanation_json = json_object()
    suggested_action = string(50)
    __table_args__ = tenant_constraints(
        tenant_fk("transaction_id", "transactions"), model_fk(), model_scope_check(),
        CheckConstraint("score >= 0 AND score <= 100", name="score_range"),
    )


class Rule(TenantOwned, Base):
    __tablename__ = "rules"
    name = string()
    definition = json_object()
    version = mapped_column(Integer, nullable=False)
    __table_args__ = tenant_constraints(uq("organisation_id", "name", "version"))


class RuleHit(TenantOwned, Base):
    __tablename__ = "rule_hits"
    transaction_id = uid()
    rule_id = uid()
    __table_args__ = tenant_constraints(
        tenant_fk("transaction_id", "transactions"), tenant_fk("rule_id", "rules"),
        uq("organisation_id", "transaction_id", "rule_id"),
    )


class Case(TenantOwned, Base):
    __tablename__ = "cases"
    transaction_id = uid()
    status = string(30)
    priority = string(30)
    reviewer_id = uid(nullable=True)
    disposition = string(50, nullable=True)
    disposition_reason = mapped_column(Text, nullable=True)
    created_at = timestamp(default_now=True)
    __table_args__ = tenant_constraints(
        tenant_fk("transaction_id", "transactions"), tenant_fk("reviewer_id", "memberships", "user_id"),
        uq("organisation_id", "id", "transaction_id"),
        uq("organisation_id", "transaction_id"),
        CheckConstraint("status IN ('open','investigating','pending_review','closed')",name="lifecycle_status"),
        CheckConstraint("(status = 'closed' AND disposition IS NOT NULL AND disposition IN ('confirmed_fraud','legitimate','inconclusive') AND disposition_reason IS NOT NULL AND length(trim(disposition_reason)) > 0) OR (status <> 'closed' AND disposition IS NULL AND disposition_reason IS NULL)",name="final_disposition"),
    )


class CaseNote(TenantOwned, Base):
    __tablename__ = "case_notes"
    case_id = uid()
    author_id = uid()
    text = mapped_column(Text, nullable=False)
    created_at = timestamp(default_now=True)
    __table_args__ = tenant_constraints(
        tenant_fk("case_id", "cases"), tenant_fk("author_id", "memberships", "user_id"),
    )


class CaseStatusEvent(TenantOwned, Base):
    __tablename__ = "case_status_events"
    case_id = uid()
    actor_id = uid(nullable=True)
    status = string(30)
    created_at = timestamp(default_now=True)
    action = mapped_column(String(30),server_default=text("'status'"),nullable=False)
    reason = mapped_column(Text,nullable=True)
    disposition = string(50,nullable=True)
    reviewer_id = uid(nullable=True)
    __table_args__ = tenant_constraints(
        tenant_fk("case_id", "cases"), tenant_fk("actor_id", "memberships", "user_id"),
        tenant_fk("reviewer_id", "memberships", "user_id"),
    )


class Alert(TenantOwned, Base):
    __tablename__ = "alerts"
    transaction_id = uid()
    case_id = uid(nullable=True)
    severity = string(30)
    acknowledged_at = timestamp(nullable=True)
    acknowledged_by = uid(nullable=True)
    created_at = timestamp(default_now=True)
    __table_args__ = tenant_constraints(
        tenant_fk("transaction_id", "transactions"), tenant_fk("acknowledged_by", "memberships", "user_id"),
        ForeignKeyConstraint(["organisation_id", "case_id", "transaction_id"],
                             ["cases.organisation_id", "cases.id", "cases.transaction_id"]),
    )


class ModelActivation(TenantOwned, Base):
    __tablename__ = "model_activations"
    model_version_id = uid()
    model_scope_id = uid()
    activated_by = uid()
    activated_at = timestamp(default_now=True)
    __table_args__ = tenant_constraints(
        model_fk(), model_scope_check(), tenant_fk("activated_by", "memberships", "user_id"),
    )


class TrainingRun(TenantOwned, Base):
    __tablename__ = "training_runs"
    dataset_ref = string(512)
    config_json = json_object()
    metrics_json = json_object()
    state = string(30)
    __table_args__ = tenant_constraints()


class AgentJob(TenantOwned, Base):
    __tablename__ = "agent_jobs"
    requester_id = uid()
    case_id = uid(nullable=True)
    kind = string(30)
    state = string(30)
    result = json_object()
    created_at = timestamp(default_now=True)
    __table_args__ = tenant_constraints(tenant_fk("requester_id","memberships","user_id"),
                                        tenant_fk("case_id","cases"))


class KnowledgeDocument(TenantOwned, Base):
    __tablename__ = "knowledge_documents"
    title = string()
    source = string(512)
    state = string(30)
    __table_args__ = tenant_constraints()


class KnowledgeChunk(TenantOwned, Base):
    __tablename__ = "knowledge_chunks"
    document_id = uid()
    text = mapped_column(Text, nullable=False)
    embedding = mapped_column(JSONB, nullable=True)
    __table_args__ = tenant_constraints(tenant_fk("document_id", "knowledge_documents"))


class Conversation(TenantOwned, Base):
    __tablename__ = "conversations"
    user_id = uid()
    __table_args__ = tenant_constraints(tenant_fk("user_id", "memberships", "user_id"))


class Message(TenantOwned, Base):
    __tablename__ = "messages"
    conversation_id = uid()
    role = string(30)
    content = mapped_column(Text, nullable=False)
    created_at = timestamp(default_now=True)
    __table_args__ = tenant_constraints(tenant_fk("conversation_id", "conversations"))


class Subscription(TenantOwned, Base):
    __tablename__ = "subscriptions"
    plan_id = mapped_column(Uuid, ForeignKey("plans.id"), nullable=False)
    status = string(30)
    __table_args__ = tenant_constraints(uq("organisation_id"))


class UsageCounter(TenantOwned, Base):
    __tablename__ = "usage_counters"
    api_count = mapped_column(Integer, nullable=False, server_default=text("0"))
    month = string(7)
    event_count = mapped_column(Integer, nullable=False, server_default=text("0"))
    __table_args__ = tenant_constraints(
        uq("organisation_id", "month"), CheckConstraint("event_count >= 0", name="nonnegative_count"),
        CheckConstraint("month ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'", name="month_format"),
    )


class Invoice(TenantOwned, Base):
    __tablename__ = "invoices"
    created_at = timestamp(default_now=True)
    plan_change = json_object()
    amount = money()
    status = string(30)
    simulated = mapped_column(Boolean, nullable=False, server_default=text("true"))
    __table_args__ = tenant_constraints(
        CheckConstraint("simulated", name="simulated_only"),
        CheckConstraint("amount >= 0", name="nonnegative_amount"),
        CheckConstraint("status LIKE 'simulated_%'", name="simulated_status"),
    )


class ApiKey(TenantOwned, Base):
    __tablename__ = "api_keys"
    name = mapped_column(String(80), nullable=False, server_default=text("'Legacy'"))
    expires_at = mapped_column(DateTime(timezone=True), nullable=False, server_default=text("now() + interval '30 days'"))
    prefix = mapped_column(String(64), nullable=False, unique=True)
    secret_hash = string(512)
    scope = json_object()
    revoked_at = timestamp(nullable=True)
    __table_args__ = tenant_constraints()


class Webhook(TenantOwned, Base):
    __tablename__ = "webhooks"
    endpoint = string(2048)
    secret_ref = string(512)
    state = string(30)
    __table_args__ = tenant_constraints(uq("organisation_id", "endpoint"))


class Outbox(TenantOwned, Base):
    __tablename__ = "outbox"
    created_at = timestamp(default_now=True)
    event_id = uid()
    payload = json_object()
    state = string(30)
    __table_args__ = tenant_constraints(uq("organisation_id", "event_id"))


class Delivery(TenantOwned, Base):
    __tablename__ = "deliveries"
    next_attempt = timestamp(default_now=True)
    history = json_object()
    event_id = uid()
    webhook_id = uid()
    attempts = mapped_column(Integer, nullable=False, server_default=text("0"))
    error = mapped_column(Text, nullable=True)
    __table_args__ = tenant_constraints(
        tenant_fk("event_id", "outbox", "event_id"), tenant_fk("webhook_id", "webhooks"),
        uq("organisation_id", "event_id", "webhook_id"),
        CheckConstraint("attempts >= 0", name="nonnegative_attempts"),
    )


class Report(TenantOwned, Base):
    content = mapped_column(LargeBinary, nullable=True)
    created_at = timestamp(default_now=True)
    __tablename__ = "reports"
    creator_id = uid()
    filters = json_object()
    file_ref = string(512, nullable=True)
    __table_args__ = tenant_constraints(tenant_fk("creator_id", "memberships", "user_id"))


class AuditLog(TenantOwned, Base):
    __tablename__ = "audit_logs"
    actor = uid(nullable=True)
    action = string(100)
    target = string(255)
    timestamp = timestamp(default_now=True)
    __table_args__ = tenant_constraints(tenant_fk("actor", "memberships", "user_id"))


class Dispute(TenantOwned, Base):
    reason = string(300, nullable=True)
    __tablename__ = "disputes"
    transaction_id = uid()
    customer_id = uid()
    status = string(30)
    created_at = timestamp(default_now=True)
    __table_args__ = tenant_constraints(
        tenant_fk("transaction_id", "transactions"), tenant_fk("customer_id", "customers"),
    )

# Phase 2 global identity/session tables.
class AuthSession(Identified, Base):
    __tablename__ = "auth_sessions"
    user_id = mapped_column(Uuid, ForeignKey("users.id"), nullable=False, index=True)
    refresh_hash = mapped_column(String(64), unique=True, nullable=False)
    created_at = timestamp(default_now=True)
    last_seen_at = timestamp(default_now=True)
    expires_at = timestamp()
    revoked_at = timestamp(nullable=True)
    label = string(120)

class PasswordReset(Identified, Base):
    __tablename__ = "password_resets"
    user_id = mapped_column(Uuid, ForeignKey("users.id"), nullable=False, index=True)
    token_hash = mapped_column(String(64), unique=True, nullable=False)
    expires_at = timestamp()
    used_at = timestamp(nullable=True)

class SecurityEvent(Identified, Base):
    __tablename__ = "security_events"
    user_id = mapped_column(Uuid, ForeignKey("users.id"), nullable=True, index=True)
    action = string(100)
    target = string(255)
    timestamp = timestamp(default_now=True)
