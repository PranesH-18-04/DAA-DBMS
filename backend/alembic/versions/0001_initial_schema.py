"""initial schema with pgvector, public_placements view, FK indexes, and strict RLS

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-15 00:00:00
"""
from collections.abc import Sequence

import pgvector.sqlalchemy
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_initial_schema"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ALL_TABLES = [
    "users",
    "faculty_invites",
    "student_profiles",
    "skills",
    "student_skills",
    "student_course_grades",
    "student_projects",
    "companies",
    "roles",
    "role_required_skills",
    "related_roles",
    "student_target_roles",
    "placement_records",
    "interview_experiences",
    "system_settings",
    "audit_logs",
]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    op.create_table(
        "users",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("email", sa.String(255), nullable=False, unique=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("role", sa.String(32), nullable=False),
        sa.Column("full_name", sa.String(200), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("role IN ('student', 'faculty')", name="ck_users_role"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)

    op.create_table(
        "faculty_invites",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("token_hash", sa.Text(), nullable=False, unique=True),
        sa.Column("email", sa.String(255), nullable=False),
        sa.Column(
            "invited_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_faculty_invites_email", "faculty_invites", ["email"])
    op.create_index("ix_faculty_invites_invited_by", "faculty_invites", ["invited_by"])

    op.create_table(
        "student_profiles",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("roll_number", sa.String(64), nullable=False, unique=True),
        sa.Column("branch", sa.String(32), nullable=False),
        sa.Column("graduation_year", sa.Integer(), nullable=False),
        sa.Column("cgpa", sa.Float(), nullable=False),
        sa.Column("active_backlogs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("interests", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("is_sample", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("cgpa >= 0.0 AND cgpa <= 10.0", name="ck_student_cgpa_range"),
        sa.CheckConstraint("active_backlogs >= 0", name="ck_student_backlogs_nonneg"),
    )
    op.create_index("ix_student_profiles_branch", "student_profiles", ["branch"])

    op.create_table(
        "skills",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(120), nullable=False, unique=True),
        sa.Column("category", sa.String(80), nullable=False),
        sa.Column("suggested_project_template", sa.Text(), nullable=False),
    )

    op.create_table(
        "student_skills",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "student_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("student_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("skill_id", sa.Integer(), sa.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False),
        sa.Column("level", sa.Integer(), nullable=False),
        sa.UniqueConstraint("student_id", "skill_id", name="uq_student_skill"),
        sa.CheckConstraint("level >= 1 AND level <= 5", name="ck_student_skill_level"),
    )
    op.create_index("ix_student_skills_student_id", "student_skills", ["student_id"])
    op.create_index("ix_student_skills_skill_id", "student_skills", ["skill_id"])

    op.create_table(
        "student_course_grades",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "student_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("student_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("course_code", sa.String(32), nullable=False),
        sa.Column("course_name", sa.String(160), nullable=False),
        sa.Column(
            "related_skill_id",
            sa.Integer(),
            sa.ForeignKey("skills.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("grade_points", sa.Float(), nullable=False),
        sa.CheckConstraint("grade_points >= 0.0 AND grade_points <= 10.0", name="ck_course_grade_range"),
    )
    op.create_index("ix_student_course_grades_student_id", "student_course_grades", ["student_id"])
    op.create_index("ix_student_course_grades_related_skill_id", "student_course_grades", ["related_skill_id"])

    op.create_table(
        "student_projects",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "student_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("student_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("summary", sa.Text(), nullable=False),
        sa.Column("tech_tags", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
    )
    op.create_index("ix_student_projects_student_id", "student_projects", ["student_id"])

    op.create_table(
        "companies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(160), nullable=False, unique=True),
        sa.Column("industry", sa.String(120), nullable=False),
        sa.Column("website", sa.String(255), nullable=True),
        sa.Column("is_sample", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )

    op.create_table(
        "roles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(160), nullable=False),
        sa.Column("domain", sa.String(100), nullable=False),
        sa.Column("min_cgpa", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("max_backlogs", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("allowed_branches", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("ctc_min_lpa", sa.Float(), nullable=False),
        sa.Column("ctc_max_lpa", sa.Float(), nullable=False),
        sa.Column("open_seats", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("is_sample", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("company_id", "title", name="uq_company_role_title"),
        sa.CheckConstraint("min_cgpa >= 0.0 AND min_cgpa <= 10.0", name="ck_role_min_cgpa"),
        sa.CheckConstraint("max_backlogs >= 0", name="ck_role_max_backlogs"),
        sa.CheckConstraint("open_seats >= 1", name="ck_role_open_seats"),
    )
    op.create_index("ix_roles_company_id", "roles", ["company_id"])

    op.create_table(
        "role_required_skills",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("skill_id", sa.Integer(), sa.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False),
        sa.Column("min_level", sa.Integer(), nullable=False),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.UniqueConstraint("role_id", "skill_id", name="uq_role_required_skill"),
        sa.CheckConstraint("min_level >= 1 AND min_level <= 5", name="ck_req_skill_level"),
        sa.CheckConstraint("weight >= 0.0 AND weight <= 1.0", name="ck_req_skill_weight"),
    )
    op.create_index("ix_role_required_skills_role_id", "role_required_skills", ["role_id"])
    op.create_index("ix_role_required_skills_skill_id", "role_required_skills", ["skill_id"])

    op.create_table(
        "related_roles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("source_role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("target_role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("relation_weight", sa.Float(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.UniqueConstraint("source_role_id", "target_role_id", name="uq_related_role_pair"),
        sa.CheckConstraint("source_role_id <> target_role_id", name="ck_related_role_not_self"),
        sa.CheckConstraint("relation_weight >= 0.0 AND relation_weight <= 1.0", name="ck_related_weight"),
    )
    op.create_index("ix_related_roles_source_role_id", "related_roles", ["source_role_id"])
    op.create_index("ix_related_roles_target_role_id", "related_roles", ["target_role_id"])

    op.create_table(
        "student_target_roles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "student_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("student_profiles.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("student_id", "role_id", name="uq_student_target_role"),
    )
    op.create_index("ix_student_target_roles_student_id", "student_target_roles", ["student_id"])
    op.create_index("ix_student_target_roles_role_id", "student_target_roles", ["role_id"])

    op.create_table(
        "placement_records",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("academic_year", sa.Integer(), nullable=False),
        sa.Column("branch", sa.String(32), nullable=False),
        sa.Column("package_lpa", sa.Float(), nullable=False),
        sa.Column("selected", sa.Boolean(), nullable=False),
        sa.Column("feature_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("student_display_name", sa.String(200), nullable=True),
        sa.Column("student_roll_label", sa.String(64), nullable=True),
        sa.Column("consent_given", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("is_sample", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_placement_records_company_id", "placement_records", ["company_id"])
    op.create_index("ix_placement_records_role_id", "placement_records", ["role_id"])
    op.create_index("ix_placement_records_academic_year", "placement_records", ["academic_year"])
    op.create_index("ix_placement_records_branch", "placement_records", ["branch"])
    op.create_index("ix_placement_records_selected", "placement_records", ["selected"])

    op.create_table(
        "interview_experiences",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "author_student_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("company_id", sa.Integer(), sa.ForeignKey("companies.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role_id", sa.Integer(), sa.ForeignKey("roles.id", ondelete="CASCADE"), nullable=False),
        sa.Column("technologies", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("rounds", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("topics", postgresql.ARRAY(sa.Text()), nullable=False, server_default="{}"),
        sa.Column("technical_questions", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("hr_questions", postgresql.JSONB(), nullable=False, server_default="[]"),
        sa.Column("difficulty", sa.String(16), nullable=False),
        sa.Column("preparation_notes", sa.Text(), nullable=False, server_default=""),
        sa.Column("sanitized_content", sa.Text(), nullable=False),
        sa.Column("raw_submission", postgresql.JSONB(none_as_null=True), nullable=True),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column(
            "moderated_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("moderation_note", sa.Text(), nullable=True),
        sa.Column("search_tsv", postgresql.TSVECTOR(), nullable=True),
        sa.Column("embedding", pgvector.sqlalchemy.Vector(384), nullable=True),
        sa.Column("is_sample", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("difficulty IN ('easy', 'medium', 'hard')", name="ck_exp_difficulty"),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected')", name="ck_exp_status"),
        sa.CheckConstraint(
            "(status = 'pending') OR (raw_submission IS NULL)",
            name="ck_exp_raw_only_when_pending",
        ),
    )
    op.create_index("ix_interview_experiences_author_student_id", "interview_experiences", ["author_student_id"])
    op.create_index("ix_interview_experiences_company_id", "interview_experiences", ["company_id"])
    op.create_index("ix_interview_experiences_role_id", "interview_experiences", ["role_id"])
    op.create_index("ix_interview_experiences_moderated_by", "interview_experiences", ["moderated_by"])
    op.create_index("ix_interview_experiences_status", "interview_experiences", ["status"])
    op.create_index("ix_exp_status_company", "interview_experiences", ["status", "company_id"])
    op.create_index("ix_exp_search_tsv", "interview_experiences", ["search_tsv"], postgresql_using="gin")
    op.create_index(
        "ix_exp_embedding_hnsw",
        "interview_experiences",
        ["embedding"],
        postgresql_using="hnsw",
        postgresql_ops={"embedding": "vector_cosine_ops"},
    )

    op.create_table(
        "system_settings",
        sa.Column("key", sa.String(100), primary_key=True),
        sa.Column("value", postgresql.JSONB(), nullable=False),
        sa.Column(
            "updated_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_system_settings_updated_by", "system_settings", ["updated_by"])

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("details", postgresql.JSONB(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"])

    # Public read-only view strictly filtering selected = true and omitting CGPA/features/email
    op.execute(
        """
        CREATE OR REPLACE VIEW public_placements AS
        SELECT
            pr.id,
            pr.company_id,
            c.name AS company_name,
            c.industry,
            pr.role_id,
            r.title AS role_title,
            r.domain,
            r.ctc_min_lpa,
            r.ctc_max_lpa,
            pr.academic_year,
            pr.branch,
            pr.package_lpa,
            pr.consent_given,
            CASE
                WHEN pr.consent_given
                 AND COALESCE(
                     (SELECT (ss.value->>'enabled')::boolean
                      FROM system_settings ss
                      WHERE ss.key = 'show_student_names_public'),
                     false
                 )
                THEN pr.student_display_name
                ELSE NULL
            END AS student_display_name,
            CASE
                WHEN pr.consent_given
                 AND COALESCE(
                     (SELECT (ss.value->>'enabled')::boolean
                      FROM system_settings ss
                      WHERE ss.key = 'show_student_names_public'),
                     false
                 )
                THEN pr.student_roll_label
                ELSE NULL
            END AS student_roll_label,
            pr.is_sample,
            pr.created_at
        FROM placement_records pr
        JOIN companies c ON c.id = pr.company_id
        JOIN roles r ON r.id = pr.role_id
        WHERE pr.selected IS TRUE
        """
    )

    # Enable Row-Level Security on every table and REVOKE ALL from Supabase anon/authenticated roles
    for tbl in ALL_TABLES:
        op.execute(f'ALTER TABLE "{tbl}" ENABLE ROW LEVEL SECURITY')

    op.execute(
        """
        DO $$
        DECLARE
            t text;
            tables text[] := ARRAY[
                'users', 'faculty_invites', 'student_profiles', 'skills',
                'student_skills', 'student_course_grades', 'student_projects',
                'companies', 'roles', 'role_required_skills', 'related_roles',
                'student_target_roles', 'placement_records', 'interview_experiences',
                'system_settings', 'audit_logs'
            ];
        BEGIN
            FOREACH t IN ARRAY tables LOOP
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                    EXECUTE format('REVOKE ALL ON TABLE %I FROM anon', t);
                END IF;
                IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                    EXECUTE format('REVOKE ALL ON TABLE %I FROM authenticated', t);
                END IF;
            END LOOP;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') THEN
                REVOKE ALL ON public_placements FROM anon;
                IF to_regclass('public.alembic_version') IS NOT NULL THEN
                    REVOKE ALL ON TABLE alembic_version FROM anon;
                END IF;
            END IF;
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') THEN
                REVOKE ALL ON public_placements FROM authenticated;
                IF to_regclass('public.alembic_version') IS NOT NULL THEN
                    REVOKE ALL ON TABLE alembic_version FROM authenticated;
                END IF;
            END IF;
        END
        $$
        """
    )


def downgrade() -> None:
    op.execute("DROP VIEW IF EXISTS public_placements")
    for tbl in reversed(ALL_TABLES):
        op.drop_table(tbl)
