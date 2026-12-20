import base64
from datetime import timedelta
from uuid import uuid4

from app.models import RobotJob, RobotStatus, now
from tests.test_api import api, headers, image_bytes, login

PI = {"Authorization": "Bearer test-device-key"}


def test_independent_pi_report_does_not_block_outbox_or_create_command(api):
    client, db, admin, viewer, vehicle, other, device, password = api
    report_id = uuid4().hex
    report = {'id': report_id, 'ket_qua': {}, 'loi': 'Pi reported a fault'}
    response = client.post('/api/ket_qua', headers=PI, json=report)
    assert response.status_code == 200, response.text
    row = db.get(RobotJob, report_id)
    assert row.vehicle_id == vehicle.id
    assert row.payload == {'loai': 'BAO_CAO_TU_PI'}
    assert row.state == 'LOI'
    assert row.result == report
    assert client.post('/api/ket_qua', headers=PI, json=report).json()['da_co'] is True
    assert client.post('/api/nhan_lenh', headers=PI, json={}).json() is None
    assert client.post('/api/ket_qua', headers=PI, json={**report, 'loi': 'changed'}).status_code == 409


def test_commands_offline_authorization_ack_and_expiry(api):
    client, db, admin, viewer, vehicle, other, device, password = api
    user = headers(login(client, admin, password))
    read = headers(login(client, viewer, password))
    q = f"?vehicle_id={vehicle.id}"
    assert client.get('/api/trang_thai' + q, headers=user).json()['online'] is False
    assert client.post('/api/lenh' + q, headers=user, json={'loai': 'BAT_DAU_CHUYEN'}).status_code == 409
    assert client.post('/api/lenh' + q, headers=read, json={'loai': 'DUNG'}).status_code == 403
    assert client.post('/api/robot', headers=user, json={}).status_code == 422
    assert client.post('/api/robot' + q, headers=user, json={}).status_code == 403
    assert client.post(f'/api/robot?vehicle_id={other.id}', headers=PI, json={}).status_code == 403
    assert client.post('/api/robot', headers=PI, json={'trang_thai': 'SAN_SANG', 'xe_san_sang': True,
        'goc_z_da_xac_nhan': True, 'esp32': {'held':True,'quiet':True,'fault':False}}).json() == {'ok': True}
    assert client.get('/api/trang_thai' + q, headers=user).json()['online'] is True
    first = client.post('/api/lenh' + q, headers=user, json={'loai': 'BAT_DAU_CHUYEN', 'tram': ['tram_01']}).json()['id']
    stop = client.post('/api/lenh' + q, headers=user, json={'loai': 'DUNG'}).json()['id']
    assert db.get(RobotJob, first).state == 'DA_HUY'
    assert client.post('/api/nhan_lenh', headers=PI, json={}).json() == {'id': stop, 'lenh': {'loai': 'DUNG'}}
    assert client.post('/api/nhan_lenh', headers=PI, json={}).json() is None
    ack = {'id': stop, 'ket_qua': {'da_dung': True}, 'loi': None}
    assert client.post('/api/ket_qua', headers=PI, json=ack).status_code == 200
    assert client.post('/api/ket_qua', headers=PI, json=ack).json()['da_co'] is True
    assert db.get(RobotJob, stop).state == 'XONG'
    late = RobotJob(vehicle_id=vehicle.id, payload={'loai': 'TIEP_TUC'}, created=now()-timedelta(seconds=31))
    db.add(late)
    db.get(RobotStatus, vehicle.id).updated = now()-timedelta(seconds=6)
    db.commit()
    assert client.post('/api/nhan_lenh', headers=PI, json={}).json() is None
    assert db.get(RobotJob, late.id).state == 'HET_HAN'
    assert client.get('/api/trang_thai' + q, headers=user).json()['online'] is False


def test_camera_demand_validation_freshness_and_isolation(api):
    client, db, admin, viewer, vehicle, other, device, password = api
    user = headers(login(client, admin, password))
    q = f'?vehicle_id={vehicle.id}'
    assert client.post('/api/live/yeu_cau', headers=PI, json={}).json() == {'bat': False}
    assert client.post('/api/live/xem' + q, headers=user, json={}).status_code == 200
    assert client.post('/api/live/yeu_cau', headers=PI, json={}).json() == {'bat': True}
    assert client.post('/api/live/frame', headers=PI, json={'jpeg': 'bad'}).status_code == 422
    raw = image_bytes()
    assert client.post('/api/live/frame', headers=PI, json={'jpeg': base64.b64encode(raw).decode()}).status_code == 200
    assert client.get('/api/live/frame' + q, headers=user).content == raw
    assert client.get(f'/api/live/frame?vehicle_id={other.id}', headers=user).status_code == 503
    row = db.get(RobotStatus, vehicle.id)
    row.frame_at = now()-timedelta(seconds=4)
    row.viewer_until = now()-timedelta(seconds=1)
    db.commit()
    assert client.get('/api/live/frame' + q, headers=user).status_code == 503
    assert client.post('/api/live/yeu_cau', headers=PI, json={}).json() == {'bat': False}


def test_web_ai_result_visible_in_existing_history_and_retry(api):
    client, db, admin, viewer, vehicle, other, device, password = api
    user = headers(login(client, admin, password))
    aid = uuid4().hex
    body = {'id': aid, 'loi': None, 'ket_qua': {'anh': [{
        'anh_id': aid, 'time': now().timestamp(), 'mo_phong': False,
        'doi_tuong': [{'nhan': 'Tomato__healthy', 'tin_cay': 0.91}],
        'anh_goc_base64': base64.b64encode(image_bytes()).decode()}]}}
    response = client.post('/api/ket_qua', headers=PI, json=body)
    assert response.status_code == 200, response.text
    assert client.post('/api/ket_qua', headers=PI, json=body).status_code == 200
    page = client.get(f'/api/v1/vehicles/{vehicle.id}/ai-detections', headers=user).json()
    assert len(page['items']) == 1
    assert page['items'][0]['disease_name'] == 'Tomato__healthy'
    assert page['items'][0]['confidence'] == 0.91
    body['ket_qua']['anh'][0]['doi_tuong'][0]['nhan'] = 'changed'
    assert client.post('/api/ket_qua', headers=PI, json=body).status_code == 409
    device.active = False
    db.commit()
    assert client.post('/api/robot', headers=PI, json={}).status_code == 401
