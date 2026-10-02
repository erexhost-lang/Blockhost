"""add template id and health columns

Revision ID: c10d569de78e
Revises: b10c569de78d
Create Date: 2026-09-26 19:55:00.000000
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = 'c10d569de78e'
down_revision = '2203070946a4'
branch_labels = None
depends_on = None


def upgrade():
    # 1. Create enums checkfirst
    healthstatus = postgresql.ENUM('unknown', 'healthy', 'unhealthy', 'crash_loop', 'quota_exceeded', name='healthstatus')
    healthstatus.create(op.get_bind(), checkfirst=True)

    revisiontrigger = postgresql.ENUM('manual', 'env_change', 'rollback', 'github_push', name='revisiontrigger')
    revisiontrigger.create(op.get_bind(), checkfirst=True)

    # 2. Alter database_instances
    with op.batch_alter_table('database_instances', schema=None) as batch_op:
        batch_op.add_column(sa.Column('template_id', sa.String(length=64), nullable=True))

    # 3. Alter app_deployments
    with op.batch_alter_table('app_deployments', schema=None) as batch_op:
        batch_op.add_column(sa.Column('storage_limit_mb', sa.Integer(), nullable=False, server_default='5120'))
        batch_op.add_column(sa.Column('deploy_webhook_token', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('template_id', sa.String(length=64), nullable=True))
        batch_op.add_column(sa.Column('startup_timeout_seconds', sa.Integer(), nullable=False, server_default='120'))
        batch_op.add_column(sa.Column('restart_count', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('last_healthy_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('health_status', postgresql.ENUM('unknown', 'healthy', 'unhealthy', 'crash_loop', 'quota_exceeded', name='healthstatus', create_type=False), nullable=False, server_default='unknown'))

    # 4. Alter deployment_revisions
    with op.batch_alter_table('deployment_revisions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('is_active', sa.Boolean(), nullable=False, server_default=sa.text('false')))
        batch_op.add_column(sa.Column('trigger', postgresql.ENUM('manual', 'env_change', 'rollback', 'github_push', name='revisiontrigger', create_type=False), nullable=False, server_default='manual'))
        batch_op.add_column(sa.Column('error_message', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('env_snapshot', sa.Text(), nullable=True))


def downgrade():
    with op.batch_alter_table('deployment_revisions', schema=None) as batch_op:
        batch_op.drop_column('env_snapshot')
        batch_op.drop_column('error_message')
        batch_op.drop_column('trigger')
        batch_op.drop_column('is_active')

    with op.batch_alter_table('app_deployments', schema=None) as batch_op:
        batch_op.drop_column('health_status')
        batch_op.drop_column('last_healthy_at')
        batch_op.drop_column('restart_count')
        batch_op.drop_column('startup_timeout_seconds')
        batch_op.drop_column('template_id')
        batch_op.drop_column('deploy_webhook_token')
        batch_op.drop_column('storage_limit_mb')

    with op.batch_alter_table('database_instances', schema=None) as batch_op:
        batch_op.drop_column('template_id')
