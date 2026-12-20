"""Transport contract tests; transaction rollback, no physical Pi/vehicle calls."""
import ast
import json
import importlib.util
from pathlib import Path
import pytest
from app.main import app
from app.robot_api import COMMANDS
from tests.test_api import api, login, headers
from tests.test_group_schema import READY, PI
from tests.test_api import image_bytes
from app.models import now

COMMAND_PAYLOADS=[
    {'loai':'home','xac_nhan_dat_tay':True},
    {'loai':'tu_the','z':7,'pan':150,'tilt':90,'tram':'thu_tay','giay':5},
    {'loai':'chup'}, {'loai':'quet','z':7,'tram':'thu_tay','giay':5},
    {'loai':'DAT_Z_QUET','z':7}, {'loai':'TAM_DUNG'}, {'loai':'DUNG'},
    {'loai':'HUY_VA_VE'}, {'loai':'BAT_DAU_CHUYEN','tram':['tram_01','tram_02']},
    {'loai':'DI_DEN_TRAM','tram':'tram_01'}, {'loai':'TIEP_TUC'},
]


@pytest.mark.parametrize('payload',COMMAND_PAYLOADS,ids=lambda p:p['loai'])
def test_all_web_commands_preserve_payload_to_pi(api,payload):
    c,db,admin,viewer,v,other,device,password=api
    auth=headers(login(c,admin,password))
    c.post('/api/robot',headers=PI,json=READY).raise_for_status()
    queued=c.post(f'/api/lenh?vehicle_id={v.id}',headers=auth,json=payload)
    assert queued.status_code==200,queued.text
    polled=c.post('/api/nhan_lenh',headers=PI,json={})
    assert polled.json()=={'id':queued.json()['id'],'lenh':payload}
    result={'id':queued.json()['id'],'ket_qua':{'contract_test_only':True},'loi':None}
    assert c.post('/api/ket_qua',headers=PI,json=result).json()=={'ok':True}
    state=c.get(f'/api/trang_thai?vehicle_id={v.id}',headers=auth).json()
    row=next(j for j in state['jobs'] if j['id']==queued.json()['id'])
    assert row['state']=='XONG' and json.loads(row['result'])==result


def test_telemetry_zero_false_missing_and_unavailable_are_not_fabricated(api):
    c,db,admin,viewer,v,other,device,password=api
    auth=headers(login(c,admin,password))
    payload={'trang_thai':'SAN_SANG','esp32':{'l':0,'r':23,'quiet':True,'held':False,'fault':False,'mode':1},
        'sensors':{'sonar':{'front_cm':None},'line':{'values':[0,1,1,0]}}}
    assert c.post('/api/robot',headers=PI,json=payload).status_code==200
    state=c.get(f'/api/trang_thai?vehicle_id={v.id}',headers=auth).json()
    assert json.loads(state['robot']['payload'])==payload
    assert 'encoder' not in json.loads(state['robot']['payload'])['sensors']


def test_pinned_repository_has_matching_command_set_and_business_routes():
    path=Path(__file__).resolve().parents[2]/'build/api-audit-reference/may_chu/chay_server.py'
    if not path.is_file():
        pytest.skip('Pinned GitHub source must be downloaded for repository contract audit')
    tree=ast.parse(path.read_text(encoding='utf-8'))
    allowed=[]
    routes=set()
    for node in ast.walk(tree):
        if isinstance(node,ast.Compare):
            # Match the web server command allow-list, not transport framing.
            if isinstance(node.left,ast.Call) and ast.unparse(node.left)=="x.get('loai')" and isinstance(node.comparators[0],ast.List):
                allowed=ast.literal_eval(node.comparators[0])
            if len(node.ops)==1 and isinstance(node.ops[0],ast.Eq):
                for item in node.comparators:
                    if isinstance(item,ast.Constant) and isinstance(item.value,str) and item.value.startswith('/api/'):
                        routes.add(item.value)
    assert set(allowed)==COMMANDS
    available=set(app.openapi()['paths'])
    assert routes <= available
    assert routes=={'/api/lenh','/api/nhan_lenh','/api/ket_qua','/api/robot','/api/trang_thai',
                    '/api/live/xem','/api/live/yeu_cau','/api/live/frame'}


def test_actual_repository_outbox_retries_lost_ack_without_duplicate_images(api,tmp_path):
    source=Path(__file__).resolve().parents[2]/'build/api-audit-reference/raspberry_pi/ket_noi_server/gui_ket_qua.py'
    if not source.is_file():
        pytest.skip('Pinned Pi source required')
    spec=importlib.util.spec_from_file_location('pi_outbox_audit_reference',source)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    c,db,admin,viewer,v,other,device,password=api
    auth=headers(login(c,admin,password))
    from uuid import uuid4
    aid=uuid4().hex
    outbox=module.HangDoiKetQua(tmp_path/'pi-outbox'/'cho_gui')
    image=outbox.root.parent/(aid+'.jpg')
    raw=image_bytes();image.write_bytes(raw)
    outbox.luu({'id':aid,'loi':None,'ket_qua':{'anh':[{
        'anh_id':aid,'anh':str(image),'time':now().timestamp(),'tram':'thu_tay','ben':'phai',
        'mo_phong':False,'doi_tuong':[{'nhan':'TEST ONLY leaf','tin_cay':.9,'xyxy':[1,2,10,15]}],
    }]}})
    lose_ack=True
    def post(path,body):
        nonlocal lose_ack
        response=c.post(path,headers=PI,json=body)
        response.raise_for_status()
        if lose_ack:
            lose_ack=False
            raise ConnectionError('Test-only lost ACK after server saved image')
        return response.json()
    with pytest.raises(ConnectionError):
        outbox.gui_mot(post)
    assert image.exists() and len(list(outbox.root.glob('*.json')))==1
    assert outbox.gui_mot(post) is True
    assert not image.exists() and not list(outbox.root.glob('*.json'))
    rows=c.get(f'/api/v1/vehicles/{v.id}/ai-detections',headers=auth).json()['items']
    assert len(rows)==1
    assert c.get(rows[0]['image_url'],headers=auth).content==raw
