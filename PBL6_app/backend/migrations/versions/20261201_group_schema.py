"""Preserve existing image/command IDs while adopting the group schema."""
from alembic import op
import sqlalchemy as sa

revision = "20261201_group_schema"
down_revision = "20261128_robot_api"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('vehicles', sa.Column('status', sa.String(30), nullable=False, server_default='UNKNOWN'))
    op.alter_column('vehicles', 'status', server_default=None)
    op.rename_table('ai_detections', 'media_files')
    op.alter_column('media_files', 'image_name', new_column_name='storage_key')
    op.rename_table('robot_jobs', 'commands')
    op.alter_column('commands', 'state', new_column_name='status')
    op.alter_column('users', 'email', new_column_name='username')
    op.create_table('missions',
        sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('vehicle_id', sa.Uuid(), sa.ForeignKey('vehicles.id'), nullable=False),
        sa.Column('started_by', sa.Uuid(), sa.ForeignKey('users.id')),
        sa.Column('status', sa.String(30), nullable=False),
        sa.Column('start_time', sa.DateTime(timezone=True)),
        sa.Column('end_time', sa.DateTime(timezone=True)),
        sa.Column('stations', sa.JSON(), nullable=False))
    op.create_index('ix_missions_vehicle_id', 'missions', ['vehicle_id'])
    op.add_column('media_files', sa.Column('mission_id', sa.Uuid(), sa.ForeignKey('missions.id')))
    op.add_column('media_files', sa.Column('station_code', sa.String(100)))
    op.add_column('media_files', sa.Column('side', sa.String(30)))
    op.add_column('media_files', sa.Column('metadata_json', sa.JSON()))
    op.create_index('ix_media_files_mission_id', 'media_files', ['mission_id'])
    op.add_column('commands', sa.Column('user_id', sa.Uuid(), sa.ForeignKey('users.id')))
    op.add_column('commands', sa.Column('mission_id', sa.Uuid(), sa.ForeignKey('missions.id')))
    op.add_column('commands', sa.Column('command_type', sa.String(50)))
    op.create_index('ix_commands_mission_id', 'commands', ['mission_id'])
    op.drop_index('ix_robot_jobs_vehicle_id', table_name='commands')
    op.create_index('ix_commands_vehicle_id', 'commands', ['vehicle_id'])
    op.create_table('cameras', sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('vehicle_id', sa.Uuid(), sa.ForeignKey('vehicles.id'), nullable=False),
        sa.Column('source_type', sa.String(30), nullable=False), sa.UniqueConstraint('vehicle_id','source_type'))
    op.create_table('ai_models', sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('name', sa.String(150), nullable=False), sa.Column('version', sa.String(100), nullable=False),
        sa.UniqueConstraint('name','version'))
    op.create_table('ai_inference_runs', sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('camera_id', sa.Uuid(), sa.ForeignKey('cameras.id')),
        sa.Column('model_id', sa.Uuid(), sa.ForeignKey('ai_models.id')),
        sa.Column('media_id', sa.Uuid(), sa.ForeignKey('media_files.id'), nullable=False, unique=True),
        sa.Column('inference_ms', sa.Float()))
    op.create_table('ai_detections', sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('inference_id', sa.Uuid(), sa.ForeignKey('ai_inference_runs.id'), nullable=False),
        sa.Column('class_name', sa.String(150), nullable=False), sa.Column('confidence', sa.Float()),
        sa.Column('bounding_box', sa.JSON()),
        sa.CheckConstraint('confidence IS NULL OR (confidence >= 0 AND confidence <= 1)'))
    op.create_index('ix_ai_detections_inference_id','ai_detections',['inference_id'])
    op.create_table('command_results', sa.Column('id', sa.Uuid(), primary_key=True),
        sa.Column('command_id', sa.String(32), sa.ForeignKey('commands.id'), nullable=False, unique=True),
        sa.Column('success', sa.Boolean(), nullable=False),
        sa.Column('executed_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('payload', sa.JSON(), nullable=False))
    # IDs, image paths and summaries stay intact. Unknown box/model stay NULL.
    op.execute('INSERT INTO ai_inference_runs(id,media_id) SELECT id,id FROM media_files')
    op.execute('INSERT INTO ai_detections(id,inference_id,class_name,confidence) SELECT id,id,disease_name,confidence FROM media_files')
    op.execute("UPDATE commands SET command_type=payload->>'loai'")
    op.execute("INSERT INTO command_results(id,command_id,success,executed_at,payload) SELECT md5(id)::uuid,id,status='XONG',created,result FROM commands WHERE result IS NOT NULL AND result::text <> 'null'")


def downgrade():
    raise RuntimeError('Restore the pre-migration backup to revert this data-preserving schema migration.')
