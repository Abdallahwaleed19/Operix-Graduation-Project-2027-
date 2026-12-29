"""Global Multi-Tenant SaaS, Dynamic Rules, Model Registry, Calibration Studio, Replay Fine-Tuning & Feedback Loop.

Revision ID: 0008_global_saas_ai_platform
Revises: 0007_user_profile_fields
Create Date: 2026-12-29 20:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0008_global_saas_ai_platform"
down_revision: Union[str, None] = "0007_user_profile_fields"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute(
        """
        -- 1. Extend factories with subscription tiers, quotas, billing metadata, and multi-region streaming
        ALTER TABLE factories
            ADD COLUMN IF NOT EXISTS subscription_plan text NOT NULL DEFAULT 'growth',
            ADD COLUMN IF NOT EXISTS max_cameras integer NOT NULL DEFAULT 16,
            ADD COLUMN IF NOT EXISTS max_models integer NOT NULL DEFAULT 10,
            ADD COLUMN IF NOT EXISTS billing_provider text,
            ADD COLUMN IF NOT EXISTS billing_customer_id text,
            ADD COLUMN IF NOT EXISTS billing_status text NOT NULL DEFAULT 'active',
            ADD COLUMN IF NOT EXISTS media_region text NOT NULL DEFAULT 'eu-central';

        DO $$
        BEGIN
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'ck_factories_subscription_plan'
                  AND conrelid = 'public.factories'::regclass
            ) THEN
                ALTER TABLE factories
                    ADD CONSTRAINT ck_factories_subscription_plan
                    CHECK (subscription_plan IN ('starter', 'growth', 'enterprise'));
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'ck_factories_max_cameras_pos'
                  AND conrelid = 'public.factories'::regclass
            ) THEN
                ALTER TABLE factories
                    ADD CONSTRAINT ck_factories_max_cameras_pos
                    CHECK (max_cameras > 0);
            END IF;
            IF NOT EXISTS (
                SELECT 1 FROM pg_constraint
                WHERE conname = 'ck_factories_max_models_pos'
                  AND conrelid = 'public.factories'::regclass
            ) THEN
                ALTER TABLE factories
                    ADD CONSTRAINT ck_factories_max_models_pos
                    CHECK (max_models > 0);
            END IF;
        END $$;

        -- 2. Extend safety_rules for dynamic custom AI classes, composite rules, and natural-language prompts
        ALTER TABLE safety_rules
            ADD COLUMN IF NOT EXISTS custom_class_name text,
            ADD COLUMN IF NOT EXISTS composite_conditions jsonb,
            ADD COLUMN IF NOT EXISTS nl_source_prompt text;

        CREATE INDEX IF NOT EXISTS safety_rules_custom_class_idx
            ON safety_rules (factory_id, custom_class_name)
            WHERE custom_class_name IS NOT NULL;

        -- 3. Per-tenant AI Model Registry (Plug-and-Play .pt/.onnx + Open-Vocabulary prompts)
        CREATE TABLE IF NOT EXISTS ai_models (
            id                   uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            factory_id           uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            name                 text NOT NULL,
            model_key            text NOT NULL,
            version              text NOT NULL DEFAULT '1.0.0',
            task_type            text NOT NULL DEFAULT 'generic_custom',
            provider_type        text NOT NULL DEFAULT 'ultralytics',
            model_format         text NOT NULL DEFAULT 'pt'
                CHECK (model_format IN ('pt', 'onnx', 'open_vocab')),
            weights_url          text,
            weights_storage_key  text,
            sha256               text,
            file_size_bytes      bigint,
            confidence_threshold double precision NOT NULL DEFAULT 0.45
                CHECK (confidence_threshold >= 0.0 AND confidence_threshold <= 1.0),
            iou_threshold        double precision NOT NULL DEFAULT 0.50
                CHECK (iou_threshold >= 0.0 AND iou_threshold <= 1.0),
            imgsz                integer NOT NULL DEFAULT 640
                CHECK (imgsz >= 160 AND imgsz <= 2048),
            target_fps           double precision NOT NULL DEFAULT 3.0
                CHECK (target_fps > 0.0 AND target_fps <= 60.0),
            ultralytics_version  text,
            class_map_json       jsonb NOT NULL DEFAULT '{}'::jsonb,
            open_vocab_prompts   jsonb,
            evaluation_metrics   jsonb,
            handover_checklist   jsonb,
            hardware_profile     text NOT NULL DEFAULT 'quadro_p620_4gb',
            status               text NOT NULL DEFAULT 'ready'
                CHECK (status IN ('draft', 'validating', 'ready', 'deployed', 'failed', 'archived')),
            is_active            boolean NOT NULL DEFAULT true,
            created_by           uuid REFERENCES users (id) ON DELETE SET NULL,
            created_at           timestamptz NOT NULL DEFAULT now(),
            updated_at           timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_ai_models_factory_key_ver UNIQUE (factory_id, model_key, version)
        );
        CREATE INDEX IF NOT EXISTS ai_models_factory_active_idx
            ON ai_models (factory_id, is_active, created_at DESC);

        -- 4. Per-Camera AI Model Assignments (save VRAM/GPU by running only assigned models per camera)
        CREATE TABLE IF NOT EXISTS camera_model_assignments (
            factory_id          uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            camera_id           uuid NOT NULL,
            model_id            uuid NOT NULL REFERENCES ai_models (id) ON DELETE CASCADE,
            is_enabled          boolean NOT NULL DEFAULT true,
            confidence_override double precision
                CHECK (confidence_override IS NULL OR (confidence_override >= 0.0 AND confidence_override <= 1.0)),
            target_fps_override double precision
                CHECK (target_fps_override IS NULL OR (target_fps_override > 0.0 AND target_fps_override <= 60.0)),
            open_vocab_override jsonb,
            assigned_by         uuid REFERENCES users (id) ON DELETE SET NULL,
            assigned_at         timestamptz NOT NULL DEFAULT now(),
            PRIMARY KEY (factory_id, camera_id, model_id),
            CONSTRAINT fk_cam_model_camera
                FOREIGN KEY (factory_id, camera_id)
                REFERENCES cameras (factory_id, id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS camera_model_assignments_cam_idx
            ON camera_model_assignments (factory_id, camera_id, is_enabled);

        -- 5. Calibration Studio Samples (Upload / Live Capture / Auto-Labeling / Active Learning / Hard Negatives)
        CREATE TABLE IF NOT EXISTS calibration_samples (
            id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            factory_id          uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            camera_id           uuid,
            source_type         text NOT NULL DEFAULT 'upload_image'
                CHECK (source_type IN ('upload_image', 'upload_video', 'live_capture', 'incident_false_alarm')),
            filename            text,
            content_type        text,
            storage_key         text,
            preview_data_url    text,
            target_prompts      jsonb,
            auto_labels         jsonb NOT NULL DEFAULT '[]'::jsonb,
            reviewed_labels     jsonb,
            avg_confidence      double precision,
            needs_active_review boolean NOT NULL DEFAULT false,
            review_status       text NOT NULL DEFAULT 'pending_review'
                CHECK (review_status IN ('pending_review', 'approved', 'rejected')),
            is_hard_negative    boolean NOT NULL DEFAULT false,
            incident_id         uuid,
            uploaded_by         uuid REFERENCES users (id) ON DELETE SET NULL,
            reviewed_by         uuid REFERENCES users (id) ON DELETE SET NULL,
            created_at          timestamptz NOT NULL DEFAULT now(),
            reviewed_at         timestamptz
        );
        CREATE INDEX IF NOT EXISTS calibration_samples_factory_review_idx
            ON calibration_samples (factory_id, review_status, needs_active_review, created_at DESC);

        -- 6. Human Feedback Loop on Incidents (Valid Violation vs False Alarm -> Hard Negatives)
        CREATE TABLE IF NOT EXISTS incident_feedback (
            id                    uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            factory_id            uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            incident_id           uuid NOT NULL,
            verdict               text NOT NULL
                CHECK (verdict IN ('valid_violation', 'false_alarm')),
            reviewer_user_id      uuid REFERENCES users (id) ON DELETE SET NULL,
            notes                 text,
            hard_negative_saved   boolean NOT NULL DEFAULT false,
            calibration_sample_id uuid REFERENCES calibration_samples (id) ON DELETE SET NULL,
            snapshot_ref          text,
            created_at            timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT fk_incident_feedback_incident
                FOREIGN KEY (factory_id, incident_id)
                REFERENCES incidents (factory_id, id) ON DELETE CASCADE
        );
        CREATE INDEX IF NOT EXISTS incident_feedback_factory_inc_idx
            ON incident_feedback (factory_id, incident_id, created_at DESC);

        -- 7. Per-Factory Replay Fine-Tuning & Quality Gate Jobs
        CREATE TABLE IF NOT EXISTS ai_training_jobs (
            id                  uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            factory_id          uuid NOT NULL REFERENCES factories (id) ON DELETE CASCADE,
            base_model_id       uuid REFERENCES ai_models (id) ON DELETE SET NULL,
            target_model_name   text NOT NULL,
            target_version      text NOT NULL DEFAULT '1.0.1',
            compute_target      text NOT NULL DEFAULT 'serverless_gpu'
                CHECK (compute_target IN ('serverless_gpu', 'edge_local')),
            compute_provider    text,
            replay_ratio        double precision NOT NULL DEFAULT 0.30
                CHECK (replay_ratio >= 0.0 AND replay_ratio <= 0.90),
            epochs              integer NOT NULL DEFAULT 25
                CHECK (epochs >= 1 AND epochs <= 300),
            sample_count        integer NOT NULL DEFAULT 0,
            hard_negative_count integer NOT NULL DEFAULT 0,
            baseline_map50      double precision NOT NULL DEFAULT 0.80,
            candidate_map50     double precision,
            quality_gate_passed boolean,
            promotion_decision  text NOT NULL DEFAULT 'pending'
                CHECK (promotion_decision IN ('pending', 'promoted', 'rejected_below_baseline')),
            status              text NOT NULL DEFAULT 'queued'
                CHECK (status IN ('queued', 'dispatched', 'running', 'evaluating', 'completed', 'failed')),
            metrics_json        jsonb,
            external_job_ref    text,
            resulting_model_id  uuid REFERENCES ai_models (id) ON DELETE SET NULL,
            created_by          uuid REFERENCES users (id) ON DELETE SET NULL,
            created_at          timestamptz NOT NULL DEFAULT now(),
            completed_at        timestamptz
        );
        CREATE INDEX IF NOT EXISTS ai_training_jobs_factory_time_idx
            ON ai_training_jobs (factory_id, created_at DESC);

        -- 8. Enable & FORCE Row-Level Security (tenant isolation) on all 5 new tables
        DO $$
        DECLARE t text;
        BEGIN
            FOREACH t IN ARRAY ARRAY[
                'ai_models',
                'camera_model_assignments',
                'calibration_samples',
                'incident_feedback',
                'ai_training_jobs'
            ]
            LOOP
                EXECUTE format('ALTER TABLE %I ENABLE ROW LEVEL SECURITY', t);
                EXECUTE format('ALTER TABLE %I FORCE ROW LEVEL SECURITY', t);
                IF NOT EXISTS (
                    SELECT 1 FROM pg_policies
                    WHERE schemaname = 'public' AND tablename = t AND policyname = 'tenant_isolation'
                ) THEN
                    EXECUTE format(
                        'CREATE POLICY tenant_isolation ON %I USING (factory_id = app_factory_id()) WITH CHECK (factory_id = app_factory_id())',
                        t
                    );
                END IF;
            END LOOP;
        END $$;

        -- 9. Grant runtime table privileges to operix_app when role exists (Supabase production)
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'operix_app') THEN
                GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE
                    ai_models,
                    camera_model_assignments,
                    calibration_samples,
                    incident_feedback,
                    ai_training_jobs
                    TO operix_app;
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    op.execute(
        """
        DROP TABLE IF EXISTS ai_training_jobs CASCADE;
        DROP TABLE IF EXISTS incident_feedback CASCADE;
        DROP TABLE IF EXISTS calibration_samples CASCADE;
        DROP TABLE IF EXISTS camera_model_assignments CASCADE;
        DROP TABLE IF EXISTS ai_models CASCADE;

        DROP INDEX IF EXISTS safety_rules_custom_class_idx;
        ALTER TABLE safety_rules
            DROP COLUMN IF EXISTS nl_source_prompt,
            DROP COLUMN IF EXISTS composite_conditions,
            DROP COLUMN IF EXISTS custom_class_name;

        ALTER TABLE factories
            DROP CONSTRAINT IF EXISTS ck_factories_max_models_pos,
            DROP CONSTRAINT IF EXISTS ck_factories_max_cameras_pos,
            DROP CONSTRAINT IF EXISTS ck_factories_subscription_plan;
        ALTER TABLE factories
            DROP COLUMN IF EXISTS media_region,
            DROP COLUMN IF EXISTS billing_status,
            DROP COLUMN IF EXISTS billing_customer_id,
            DROP COLUMN IF EXISTS billing_provider,
            DROP COLUMN IF EXISTS max_models,
            DROP COLUMN IF EXISTS max_cameras,
            DROP COLUMN IF EXISTS subscription_plan;
        """
    )
