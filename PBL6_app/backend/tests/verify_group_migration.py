"""Restore pre-migration dump into a disposable DB; verify every old row survives."""
import os
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url
from app.config import settings


def main():
    name = 'pbl6_migration_test_' + uuid4().hex
    assert name.startswith('pbl6_migration_test_') and len(name)==52
    container='backend-postgres-1'
    def docker(*args):
        subprocess.run(['docker',*args],check=True,capture_output=True)
    docker('exec',container,'createdb','-U','pbl6',name)
    url=make_url(settings.database_url).set(database=name)
    engine=create_engine(url)
    try:
        docker('exec',container,'pg_restore','-U','pbl6','-d',name,'--no-owner','/tmp/pbl6-before-group.dump')
        # Add an old-format image/report only in the disposable database so the
        # empty real history cannot make metadata recovery pass vacuously.
        aid, trip = uuid4(), uuid4()
        with engine.begin() as conn:
            device=conn.execute(text('SELECT id,vehicle_id FROM devices LIMIT 1')).mappings().one()
            conn.execute(text('''INSERT INTO ai_detections(id,vehicle_id,device_id,message_id,disease_name,confidence,captured_at,received_at,image_name,image_type,payload_hash)
                VALUES(:id,:v,:d,:id,'migration fixture',0.9,now(),now(),'fixture.jpg','image/jpeg',:hash)'''),
                dict(id=aid,v=device['vehicle_id'],d=device['id'],hash='0'*64))
            report={'id':aid.hex,'ket_qua':{'anh':[{'anh_id':aid.hex,'ma_chuyen':trip.hex,'tram':'tram_02','ben':'trai',
                'doi_tuong':[{'nhan':'fixture A','tin_cay':0.9,'xyxy':[1,2,3,4]}, {'nhan':'fixture B','tin_cay':0.8,'xyxy':[2,3,4,5]}]}]}}
            conn.execute(text('''INSERT INTO robot_jobs(id,vehicle_id,payload,state,created,result)
                VALUES(:id,:v,CAST(:payload AS JSON),'XONG',now(),CAST(:result AS JSON))'''),
                dict(id=aid.hex,v=device['vehicle_id'],payload='{}',result=json.dumps(report)))
        old_tables=['users','vehicles','vehicle_users','devices','refresh_tokens','robot_status','robot_jobs','ai_detections']
        def snapshot(conn,table):
            return [dict(row) for row in conn.execute(text(f'SELECT * FROM {table}')).mappings()]
        with engine.connect() as conn:
            before={t:snapshot(conn,t) for t in old_tables}
        environment=os.environ.copy()
        environment['DATABASE_URL']=url.render_as_string(hide_password=False)
        subprocess.run([sys.executable,'-m','alembic','upgrade','head'],check=True,env=environment,capture_output=True)
        mappings={'robot_jobs':('commands',{'state':'status'}),'ai_detections':('media_files',{'image_name':'storage_key'}),
                  'users':('users',{'email':'username'})}
        with engine.connect() as conn:
            for old,rows in before.items():
                target,rename=mappings.get(old,(old,{}))
                after=snapshot(conn,target)
                assert len(rows)==len(after),(old,len(rows),len(after))
                for row in rows:
                    expected={rename.get(k,k):v for k,v in row.items()}
                    assert any(all(candidate.get(k)==v for k,v in expected.items()) for candidate in after),old
            image=conn.execute(text('SELECT mission_id,station_code,side FROM media_files WHERE id=:id'),dict(id=aid)).mappings().one()
            assert image['mission_id']==trip and image['station_code']=='tram_02' and image['side']=='trai'
            boxes=conn.execute(text('SELECT bounding_box FROM ai_detections WHERE inference_id=:id'),dict(id=aid)).scalars().all()
            assert len(boxes)==2 and [1,2,3,4] in boxes and [2,3,4,5] in boxes
        print('PASS migration restored backup and preserved every old field/row across',len(old_tables),'tables')
        print('Original row counts:',{t:len(rows) for t,rows in before.items()})
    finally:
        engine.dispose()
        docker('exec',container,'dropdb','-U','pbl6','--force',name)


if __name__=='__main__':
    main()
