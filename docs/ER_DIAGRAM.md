# PlaceWise — Full Entity-Relationship Diagram & Schema Notes

All 16 PostgreSQL tables live in `public`, have **Row-Level Security (RLS) enabled**, and `REVOKE ALL` applied for `anon` and `authenticated` roles (zero public policies). Public placement endpoints read strictly through the `public_placements` SQL view (`selected = true` only, no CGPA/email/features).

```mermaid
erDiagram
    users ||--o| student_profiles : "1:0..1 profile"
    users ||--o{ interview_experiences : "authors (internal)"
    users ||--o{ interview_experiences : "moderates"
    users ||--o{ faculty_invites : "invites"
    users ||--o{ system_settings : "updates"
    users ||--o{ audit_logs : "performs"

    student_profiles ||--o{ student_skills : "has"
    student_profiles ||--o{ student_course_grades : "has"
    student_profiles ||--o{ student_projects : "has"
    student_profiles ||--o{ student_target_roles : "bookmarks"

    skills ||--o{ student_skills : "assigned_to"
    skills ||--o{ student_course_grades : "mapped_from_course"
    skills ||--o{ role_required_skills : "required_for"

    companies ||--o{ roles : "offers"
    companies ||--o{ placement_records : "hires_into"
    companies ||--o{ interview_experiences : "reviewed_in"

    roles ||--o{ role_required_skills : "requires"
    roles ||--o{ related_roles : "source_role"
    roles ||--o{ related_roles : "target_role"
    roles ||--o{ student_target_roles : "targeted_by"
    roles ||--o{ placement_records : "recorded_for"
    roles ||--o{ interview_experiences : "covers"

    users {
        uuid id PK
        text email UK "NOT NULL"
        text password_hash "NOT NULL (bcrypt)"
        text role "NOT NULL CHECK (student | faculty)"
        text full_name "NOT NULL"
        boolean is_active "NOT NULL DEFAULT true"
        timestamptz created_at "NOT NULL DEFAULT now()"
    }

    faculty_invites {
        serial id PK
        text token_hash UK "NOT NULL (sha256)"
        text email "NOT NULL"
        uuid invited_by FK "NULL REFERENCES users(id)"
        timestamptz expires_at "NOT NULL"
        timestamptz used_at "NULL"
        timestamptz created_at "NOT NULL DEFAULT now()"
    }

    student_profiles {
        uuid id PK
        uuid user_id FK "UK REFERENCES users(id) ON DELETE CASCADE"
        text roll_number UK "NOT NULL"
        text branch "NOT NULL"
        int graduation_year "NOT NULL"
        float cgpa "NOT NULL CHECK (0..10)"
        int active_backlogs "NOT NULL DEFAULT 0 CHECK (>= 0)"
        text[] interests "NOT NULL DEFAULT '{}'"
        boolean is_sample "NOT NULL DEFAULT false"
        timestamptz updated_at "NOT NULL DEFAULT now()"
    }

    skills {
        serial id PK
        text name UK "NOT NULL"
        text category "NOT NULL"
        text suggested_project_template "NOT NULL"
    }

    student_skills {
        serial id PK
        uuid student_id FK "REFERENCES student_profiles(id) ON DELETE CASCADE"
        int skill_id FK "REFERENCES skills(id) ON DELETE CASCADE"
        int level "NOT NULL CHECK (1..5)"
    }

    student_course_grades {
        serial id PK
        uuid student_id FK "REFERENCES student_profiles(id) ON DELETE CASCADE"
        text course_code "NOT NULL"
        text course_name "NOT NULL"
        int related_skill_id FK "REFERENCES skills(id) ON DELETE RESTRICT"
        float grade_points "NOT NULL CHECK (0..10)"
    }

    student_projects {
        serial id PK
        uuid student_id FK "REFERENCES student_profiles(id) ON DELETE CASCADE"
        text title "NOT NULL"
        text summary "NOT NULL"
        text[] tech_tags "NOT NULL DEFAULT '{}' (validated vs skills.name)"
    }

    companies {
        serial id PK
        text name UK "NOT NULL"
        text industry "NOT NULL"
        text website "NULL"
        boolean is_sample "NOT NULL DEFAULT false"
        timestamptz created_at "NOT NULL DEFAULT now()"
    }

    roles {
        serial id PK
        int company_id FK "REFERENCES companies(id) ON DELETE CASCADE"
        text title "NOT NULL"
        text domain "NOT NULL"
        float min_cgpa "NOT NULL DEFAULT 0.0 CHECK (0..10)"
        int max_backlogs "NOT NULL DEFAULT 0 CHECK (>= 0)"
        text[] allowed_branches "NOT NULL DEFAULT '{}'"
        float ctc_min_lpa "NOT NULL"
        float ctc_max_lpa "NOT NULL"
        int open_seats "NOT NULL DEFAULT 5 CHECK (>= 1)"
        boolean is_sample "NOT NULL DEFAULT false"
        timestamptz created_at "NOT NULL DEFAULT now()"
    }

    role_required_skills {
        serial id PK
        int role_id FK "REFERENCES roles(id) ON DELETE CASCADE"
        int skill_id FK "REFERENCES skills(id) ON DELETE CASCADE"
        int min_level "NOT NULL CHECK (1..5)"
        float weight "NOT NULL CHECK (weight > 0 AND weight <= 1)"
    }

    related_roles {
        serial id PK
        int source_role_id FK "REFERENCES roles(id) ON DELETE CASCADE"
        int target_role_id FK "REFERENCES roles(id) ON DELETE CASCADE"
        float relation_weight "NOT NULL CHECK (relation_weight > 0 AND relation_weight <= 1)"
        text reason "NOT NULL"
    }

    student_target_roles {
        serial id PK
        uuid student_id FK "REFERENCES student_profiles(id) ON DELETE CASCADE"
        int role_id FK "REFERENCES roles(id) ON DELETE CASCADE"
        timestamptz created_at "NOT NULL DEFAULT now()"
    }

    placement_records {
        serial id PK
        int company_id FK "REFERENCES companies(id) ON DELETE CASCADE"
        int role_id FK "REFERENCES roles(id) ON DELETE CASCADE"
        int academic_year "NOT NULL"
        text branch "NOT NULL"
        float package_lpa "NOT NULL"
        boolean selected "NOT NULL"
        jsonb feature_snapshot "NOT NULL"
        text student_display_name "NULL"
        text student_roll_label "NULL"
        boolean consent_given "NOT NULL DEFAULT false"
        boolean is_sample "NOT NULL DEFAULT false"
        timestamptz created_at "NOT NULL DEFAULT now()"
    }

    interview_experiences {
        serial id PK
        uuid author_student_id FK "NULL REFERENCES users(id) ON DELETE SET NULL (internal only)"
        int company_id FK "NOT NULL REFERENCES companies(id) ON DELETE CASCADE"
        int role_id FK "NOT NULL REFERENCES roles(id) ON DELETE CASCADE"
        text[] technologies "NOT NULL DEFAULT '{}'"
        jsonb rounds "NOT NULL DEFAULT '[]' (scrubbed)"
        text[] topics "NOT NULL DEFAULT '{}' (scrubbed)"
        jsonb technical_questions "NOT NULL DEFAULT '[]' (scrubbed)"
        jsonb hr_questions "NOT NULL DEFAULT '[]' (scrubbed)"
        text difficulty "NOT NULL CHECK (easy | medium | hard)"
        text preparation_notes "NOT NULL DEFAULT '' (scrubbed)"
        text sanitized_content "NOT NULL (scrubbed)"
        jsonb raw_submission "NULL; CHECK (status = 'pending' OR raw_submission IS NULL)"
        text status "NOT NULL DEFAULT 'pending' CHECK (pending | approved | rejected)"
        uuid moderated_by FK "NULL REFERENCES users(id) ON DELETE SET NULL"
        text moderation_note "NULL"
        tsvector search_tsv "NULL (built from scrubbed text only)"
        vector embedding "NULL vector(384) (built from scrubbed text only)"
        text embedding_model "NULL (model used for embedding)"
        boolean is_sample "NOT NULL DEFAULT false"
        timestamptz created_at "NOT NULL DEFAULT now()"
        timestamptz approved_at "NULL"
    }

    system_settings {
        text key PK
        jsonb value "NOT NULL"
        uuid updated_by FK "NULL REFERENCES users(id) ON DELETE SET NULL"
        timestamptz updated_at "NOT NULL DEFAULT now()"
    }

    audit_logs {
        serial id PK
        uuid actor_user_id FK "NULL REFERENCES users(id) ON DELETE SET NULL"
        text action "NOT NULL"
        jsonb details "NOT NULL DEFAULT '{}'"
        timestamptz created_at "NOT NULL DEFAULT now()"
    }
```

## Public Placements View (`public_placements`)
- PostgreSQL view filtering strictly `WHERE pr.selected IS TRUE`.
- Exposes only `id`, `company_id`, `company_name`, `role_id`, `role_title`, `academic_year`, `branch`, `package_lpa`, `consent_given`, `student_display_name` (when `consent_given` else `NULL`), `student_roll_label` (when `consent_given` else `NULL`), `is_sample`, `created_at`.
- Excludes `feature_snapshot`, `selected = false` rows, CGPA, backlogs, and emails.
- Public endpoints & KPIs query **only** `public_placements`, and additionally mask `student_display_name` / `student_roll_label` to `NULL` unless `system_settings['show_student_names_public'].enabled` is `true`.
