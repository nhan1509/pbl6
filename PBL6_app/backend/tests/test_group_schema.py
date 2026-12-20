import base64
import subprocess
import sys
from pathlib import Path
from uuid import uuid4
from sqlalchemy import select
from app.models import Mission, CommandResult, AIObject, InferenceRun, Detection, now
from tests.test_api import api, login, headers, image_bytes

PI={'Authorization':'Bearer test-device-key'}
READY={'trang_thai':'SAN_SANG','xe_san_sang':True,'goc_z_da_xac_nhan':True,
       'esp32':{'held':True,'quiet':True,'fault':False}}


def test_pi_patch_is_idempotent_and_keeps_original(tmp_path):
    script=Path(__file__).resolve().parents[1]/'tools/patch_pi_mission_reports.py'
    target=tmp_path/'raspberry_pi/dieu_phoi/bo_dieu_phoi.py'
    target.parent.mkdir(parents=True)
    original='''class Sample:
    def _ket_qua(self, ma, ket_qua=None, loi=None):
        self.luu({"id": ma, "ket_qua": ket_qua or {}, "loi": loi})
'''
    target.write_text(original,encoding='utf-8')
    for _ in range(2):
        subprocess.run([sys.executable,str(script)],cwd=tmp_path,check=True,capture_output=True)
    assert target.with_suffix('.py.before_app_missions').read_text(encoding='utf-8')==original
    assert '"ma_chuyen": self.nv.ma_chuyen' in target.read_text(encoding='utf-8')


def test_mission_preflight_acceptance_completion_and_access(api):
    c,db,admin,viewer,v,other,device,password=api
    auth=headers(login(c,admin,password));q=f'?vehicle_id={v.id}'
    c.post('/api/robot',headers=PI,json={'trang_thai':'SAN_SANG'})
    assert c.post('/api/lenh'+q,headers=auth,json={'loai':'BAT_DAU_CHUYEN','tram':['tram_01']}).status_code==409
    c.post('/api/robot',headers=PI,json=READY)
    r=c.post('/api/lenh'+q,headers=auth,json={'loai':'BAT_DAU_CHUYEN','tram':['tram_01']})
    assert r.status_code==200,r.text
    jid=r.json()['id'];mid=str(__import__('uuid').UUID(jid))
    assert c.post('/api/lenh'+q,headers=auth,json={'loai':'BAT_DAU_CHUYEN','tram':['tram_01']}).status_code==409
    assert c.post('/api/nhan_lenh',headers=PI,json={}).json()['id']==jid
    ack={'id':jid,'ket_qua':{'chap_nhan_chuyen':True},'loi':None}
    assert c.post('/api/ket_qua',headers=PI,json=ack).status_code==200
    mission=db.get(Mission,__import__('uuid').UUID(mid))
    assert mission.status=='DANG_DI' and mission.end_time is None
    end={'id':uuid4().hex,'ma_chuyen':jid,'ket_qua':{'ket_thuc_chuyen':True},'loi':None}
    assert c.post('/api/ket_qua',headers=PI,json=end).status_code==200
    assert mission.status=='COMPLETED' and mission.end_time
    c.post('/api/robot',headers=PI,json={**READY,'ma_chuyen':jid})
    assert mission.status=='COMPLETED'
    rows=c.get(f'/api/v1/vehicles/{v.id}/missions',headers=auth).json()
    assert rows[0]['id']==mid
    read=headers(login(c,viewer,password))
    assert c.get(f'/api/v1/vehicles/{other.id}/missions',headers=read).status_code==403


def test_all_objects_boxes_mission_station_and_retry(api):
    c,db,admin,viewer,v,other,device,password=api
    auth=headers(login(c,admin,password));aid=uuid4().hex;mid=uuid4().hex
    objects=[{'nhan':'leaf A','tin_cay':.8,'xyxy':[1,2,10,15]},
             {'nhan':'leaf B','tin_cay':.95,'xyxy':[4,5,12,18]}]
    body={'id':aid,'ket_qua':{'anh':[{'anh_id':aid,'time':now().timestamp(),'tram':'tram_03','ben':'phai',
        'ma_chuyen':mid,'doi_tuong':objects,'model':{'name':'edge-model','version':'v1'},
        'thoi_gian_ms':{'inference':12.5},'anh_goc_base64':base64.b64encode(image_bytes()).decode()}]},'loi':None}
    r=c.post('/api/ket_qua',headers=PI,json=body)
    assert r.status_code==200,r.text
    assert c.post('/api/ket_qua',headers=PI,json=body).status_code==200
    rows=c.get(f'/api/v1/vehicles/{v.id}/ai-detections',params={'mission_id':mid,'station_code':'tram_03','side':'phai'},headers=auth).json()['items']
    assert len(rows)==1 and len(rows[0]['objects'])==2
    assert {o['class_name'] for o in rows[0]['objects']}=={'leaf A','leaf B'}
    assert rows[0]['inference_ms']==12.5 and rows[0]['model']['version']=='v1'
    assert rows[0]['objects'][0]['bounding_box'] is not None
    assert len(db.scalars(select(InferenceRun)).all())==1
    assert len(db.scalars(select(AIObject)).all())==2
    assert c.get(f'/api/v1/vehicles/{v.id}/ai-detections',params={'side':'trai'},headers=auth).json()['items']==[]
    changed={**body,'id':uuid4().hex}
    changed['ket_qua']={'anh':[{**body['ket_qua']['anh'][0], 'anh_id':changed['id'], 'doi_tuong':[{'nhan':'bad','tin_cay':.5,'xyxy':[4,5,1,2]}]}]}
    assert c.post('/api/ket_qua',headers=PI,json=changed).status_code==422
