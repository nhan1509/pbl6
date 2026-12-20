"""Recover full image metadata already retained in old Pi reports."""
import uuid
from datetime import datetime, timezone
from alembic import op
import sqlalchemy as sa

revision = '20261202_backfill_pi_metadata'
down_revision = '20261201_group_schema'
branch_labels = None
depends_on = None


def upgrade():
    conn = op.get_bind()
    meta = sa.MetaData()
    tables = {n:sa.Table(n, meta, autoload_with=conn) for n in
        ['commands','missions','media_files','ai_inference_runs','ai_detections','cameras']}
    cmd, mission, media, run, obj, camera = [tables[n] for n in tables]
    for row in conn.execute(sa.select(cmd)).mappings().all():
        payload, result = row['payload'] or {}, row['result'] or {}
        if payload.get('loai') == 'BAT_DAU_CHUYEN':
            mid = uuid.UUID(row['id'])
            if not conn.scalar(sa.select(mission.c.id).where(mission.c.id==mid)):
                # Command ACK means accepted, never infer completed journey.
                conn.execute(mission.insert().values(id=mid,vehicle_id=row['vehicle_id'],
                    started_by=row['user_id'],status='LEGACY',stations=payload.get('tram',[])))
            conn.execute(cmd.update().where(cmd.c.id==row['id']).values(mission_id=mid))
        for a in (result.get('ket_qua') or {}).get('anh', []):
            try:
                aid = uuid.UUID(a['anh_id'])
            except (ValueError, KeyError, TypeError):
                continue
            image = conn.execute(sa.select(media).where(media.c.vehicle_id==row['vehicle_id'], media.c.message_id==aid)).mappings().first()
            if not image:
                continue
            mid = None
            try:
                candidate = uuid.UUID(a['ma_chuyen'])
                existing = conn.execute(sa.select(mission).where(mission.c.id==candidate)).mappings().first()
                if not existing:
                    conn.execute(mission.insert().values(id=candidate,vehicle_id=row['vehicle_id'],status='IMPORTED',stations=[]))
                    mid = candidate
                elif existing['vehicle_id']==row['vehicle_id']:
                    mid = candidate
            except (KeyError, ValueError, TypeError):
                pass
            conn.execute(media.update().where(media.c.id==image['id']).values(mission_id=mid,
                station_code=a.get('tram'),side=a.get('ben'),metadata_json={k:v for k,v in a.items() if k not in ('anh','anh_goc_base64')}))
            rid = conn.scalar(sa.select(run.c.id).where(run.c.media_id==image['id']))
            if rid and isinstance(a.get('doi_tuong'),list):
                conn.execute(obj.delete().where(obj.c.inference_id==rid))
                for o in a['doi_tuong']:
                    conn.execute(obj.insert().values(id=uuid.uuid4(),inference_id=rid,class_name=o['nhan'],confidence=o.get('tin_cay'),bounding_box=o.get('xyxy')))
                timing=a.get('thoi_gian_ms')
                if isinstance(timing,dict): timing=timing.get('inference')
                conn.execute(run.update().where(run.c.id==rid).values(inference_ms=timing if type(timing) in (int,float) else None))


def downgrade():
    raise RuntimeError('Restore pre-migration backup to revert metadata recovery.')
