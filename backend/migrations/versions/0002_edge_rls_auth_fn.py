"""Enable FORCE ROW LEVEL SECURITY on edge/discovery tables with SECURITY DEFINER auth.

Revision ID: 0002_edge_rls_auth_fn
Revises: 0001_smart_camera_edge_ai
Create Date: 2026-12-04 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op

revision: str = "0002_edge_rls_auth_fn"
down_revision: Union[str, None] = "0001_smart_camera_edge_ai"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 1. Safely inspect or create dedicated NOLOGIN BYPASSRLS role for edge auth lookup only,
    #    recording exact pre-migration state so downgrade() restores prior privileges accurately.
    op.execute(
        """
        DO $$
        DECLARE
            v_super boolean;
            v_canlogin boolean;
            v_bypass boolean;
            v_existing_comment text;
            v_had_usage boolean;
            v_had_select boolean;
            v_marker text;
        BEGIN
            IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'operix_edge_auth') THEN
                BEGIN
                    CREATE ROLE operix_edge_auth NOLOGIN BYPASSRLS;
                    COMMENT ON ROLE operix_edge_auth IS 'operix_0002:created=1;bypassrls=0;usage=0;select=0';
                EXCEPTION WHEN insufficient_privilege THEN
                    RAISE EXCEPTION 'Insufficient database privileges to create NOLOGIN BYPASSRLS role operix_edge_auth.';
                END;
                GRANT USAGE ON SCHEMA public TO operix_edge_auth;
                GRANT SELECT ON public.edge_agents TO operix_edge_auth;
            ELSE
                SELECT r.rolsuper, r.rolcanlogin, r.rolbypassrls, shobj_description(r.oid, 'pg_authid')
                INTO v_super, v_canlogin, v_bypass, v_existing_comment
                FROM pg_roles r
                WHERE r.rolname = 'operix_edge_auth';

                IF v_super OR v_canlogin THEN
                    RAISE EXCEPTION
                        'Unexpected existing role operix_edge_auth (rolsuper=%, rolcanlogin=%); refusing to repurpose.',
                        v_super, v_canlogin;
                END IF;

                IF v_existing_comment IS NOT NULL AND v_existing_comment NOT LIKE 'operix_0002:%' THEN
                    RAISE EXCEPTION
                        'Pre-existing role operix_edge_auth already carries custom comment metadata; refusing to overwrite.';
                END IF;

                v_had_usage := has_schema_privilege('operix_edge_auth', 'public', 'USAGE');
                v_had_select := has_table_privilege('operix_edge_auth', 'public.edge_agents', 'SELECT');

                IF NOT v_bypass THEN
                    BEGIN
                        ALTER ROLE operix_edge_auth NOLOGIN BYPASSRLS;
                    EXCEPTION WHEN insufficient_privilege THEN
                        RAISE EXCEPTION 'Insufficient database privileges to grant BYPASSRLS to operix_edge_auth.';
                    END;
                END IF;

                IF NOT v_had_usage THEN
                    GRANT USAGE ON SCHEMA public TO operix_edge_auth;
                END IF;
                IF NOT v_had_select THEN
                    GRANT SELECT ON public.edge_agents TO operix_edge_auth;
                END IF;

                IF v_existing_comment IS NULL THEN
                    v_marker := format(
                        'operix_0002:created=0;bypassrls=%s;usage=%s;select=%s',
                        CASE WHEN v_bypass THEN '1' ELSE '0' END,
                        CASE WHEN v_had_usage THEN '1' ELSE '0' END,
                        CASE WHEN v_had_select THEN '1' ELSE '0' END
                    );
                    EXECUTE format('COMMENT ON ROLE operix_edge_auth IS %L', v_marker);
                END IF;
            END IF;
        END $$;
        """
    )

    # 3. Narrowly scoped SECURITY DEFINER authentication function returning only factory_id.
    op.execute(
        """
        CREATE OR REPLACE FUNCTION public.authenticate_edge_agent(
            p_agent_id uuid,
            p_key_hash varchar(64)
        )
        RETURNS uuid
        LANGUAGE sql
        STABLE
        SECURITY DEFINER
        SET search_path = pg_catalog, public
        AS $$
            SELECT factory_id
            FROM public.edge_agents
            WHERE id = p_agent_id
              AND agent_key_hash = p_key_hash
              AND is_active = true
            LIMIT 1;
        $$;
        """
    )
    op.execute(
        """
        DO $$
        BEGIN
            IF current_user <> 'operix_edge_auth' THEN
                EXECUTE format('GRANT operix_edge_auth TO %I', current_user);
            END IF;
        END $$;
        """
    )
    op.execute("GRANT CREATE ON SCHEMA public TO operix_edge_auth;")
    op.execute("ALTER FUNCTION public.authenticate_edge_agent(uuid, varchar) OWNER TO operix_edge_auth;")
    op.execute("REVOKE CREATE ON SCHEMA public FROM operix_edge_auth;")
    op.execute(
        """
        DO $$
        BEGIN
            IF current_user <> 'operix_edge_auth' THEN
                EXECUTE format('REVOKE operix_edge_auth FROM %I', current_user);
            END IF;
        END $$;
        """
    )
    op.execute("REVOKE ALL ON FUNCTION public.authenticate_edge_agent(uuid, varchar) FROM PUBLIC;")
    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'operix_app') THEN
                GRANT EXECUTE ON FUNCTION public.authenticate_edge_agent(uuid, varchar) TO operix_app;
            END IF;
        END $$;
        """
    )

    # 4. Enable and FORCE Row-Level Security on edge & discovery tables.
    for table in ("edge_agents", "camera_discovery_sessions", "discovered_cameras"):
        op.execute(f"ALTER TABLE public.{table} ENABLE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE public.{table} FORCE ROW LEVEL SECURITY;")
        op.execute(
            f"""
            CREATE POLICY tenant_isolation ON public.{table}
                USING (factory_id = public.app_factory_id())
                WITH CHECK (factory_id = public.app_factory_id());
            """
        )


def downgrade() -> None:
    for table in ("discovered_cameras", "camera_discovery_sessions", "edge_agents"):
        op.execute(f"DROP POLICY IF EXISTS tenant_isolation ON public.{table};")
        op.execute(f"ALTER TABLE public.{table} NO FORCE ROW LEVEL SECURITY;")
        op.execute(f"ALTER TABLE public.{table} DISABLE ROW LEVEL SECURITY;")

    op.execute(
        """
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'operix_app') THEN
                REVOKE EXECUTE ON FUNCTION public.authenticate_edge_agent(uuid, varchar) FROM operix_app;
            END IF;
        END $$;
        """
    )
    op.execute("DROP FUNCTION IF EXISTS public.authenticate_edge_agent(uuid, varchar);")
    op.execute(
        """
        DO $$
        DECLARE
            v_marker text;
        BEGIN
            SELECT shobj_description(r.oid, 'pg_authid')
            INTO v_marker
            FROM pg_roles r
            WHERE r.rolname = 'operix_edge_auth';

            IF FOUND AND v_marker IS NOT NULL THEN
                IF v_marker LIKE 'operix_0002:created=1%' THEN
                    REVOKE SELECT ON public.edge_agents FROM operix_edge_auth;
                    REVOKE USAGE ON SCHEMA public FROM operix_edge_auth;
                    DROP ROLE operix_edge_auth;
                ELSIF v_marker LIKE 'operix_0002:created=0%' THEN
                    IF v_marker LIKE '%select=0%' THEN
                        REVOKE SELECT ON public.edge_agents FROM operix_edge_auth;
                    END IF;
                    IF v_marker LIKE '%usage=0%' THEN
                        REVOKE USAGE ON SCHEMA public FROM operix_edge_auth;
                    END IF;
                    IF v_marker LIKE '%bypassrls=0%' THEN
                        ALTER ROLE operix_edge_auth NOBYPASSRLS;
                    END IF;
                    COMMENT ON ROLE operix_edge_auth IS NULL;
                END IF;
            END IF;
        END $$;
        """
    )
