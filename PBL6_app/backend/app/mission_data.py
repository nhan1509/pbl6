"""Normalize Pi metadata without inventing measurements missing from old data."""
import math
from uuid import UUID, uuid4
from sqlalchemy import select
from .models import AIModel, AIObject, Camera, InferenceRun, Mission
from .security import fail


def mission_id(db, vehicle, value):
    if not value:
        return None
    try:
        identifier = UUID(str(value))
    except ValueError:
        fail(422, 'INVALID_MISSION', 'Mã chuyến phải là UUID.')
    item = db.get(Mission, identifier)
    if item and item.vehicle_id != vehicle:
        fail(403, 'FORBIDDEN', 'Chuyến không thuộc xe này.')
    if not item:
        item = Mission(id=identifier, vehicle_id=vehicle, status='IMPORTED', stations=[])
        db.add(item)
        db.flush()
    return identifier


def validate_objects(objects):
    if not isinstance(objects, list) or len(objects) > 1000:
        fail(422, 'INVALID_OBJECTS', 'Danh sách đối tượng AI không hợp lệ.')
    for o in objects:
        if not isinstance(o, dict) or not isinstance(o.get('nhan'), str) or not 1 <= len(o['nhan']) <= 150:
            fail(422, 'INVALID_OBJECTS', 'Thiếu tên lớp AI.')
        confidence = o.get('tin_cay')
        if type(confidence) not in (int, float) or not math.isfinite(confidence) or not 0 <= confidence <= 1:
            fail(422, 'INVALID_OBJECTS', 'Confidence phải nằm trong 0..1.')
        box = o.get('xyxy')
        if box is not None and (not isinstance(box, list) or len(box) != 4 or
            any(type(v) not in (int,float) or not math.isfinite(v) or v < 0 for v in box) or
            box[2] < box[0] or box[3] < box[1]):
            fail(422, 'INVALID_OBJECTS', 'Bounding box cần [x1,y1,x2,y2] hợp lệ.')


def normalize_image(db, media, metadata=None):
    a = metadata or {}
    for key, limit in [('tram',100),('ben',30)]:
        if a.get(key) is not None and (not isinstance(a[key],str) or len(a[key])>limit):
            fail(422,'INVALID_METADATA','Trạm hoặc bên chụp không hợp lệ.')
    media.mission_id = mission_id(db, media.vehicle_id, a.get('ma_chuyen'))
    media.station_code = a.get('tram')
    media.side = a.get('ben')
    media.metadata_json = {k:v for k,v in a.items() if k not in ('anh_goc_base64', 'anh')}
    camera = db.scalar(select(Camera).where(Camera.vehicle_id == media.vehicle_id, Camera.source_type == 'USB'))
    if not camera:
        camera = Camera(vehicle_id=media.vehicle_id, source_type='USB')
        db.add(camera)
        db.flush()
    model_id = None
    model_data = a.get('model')
    if isinstance(model_data, dict) and model_data.get('name') and model_data.get('version'):
        if not isinstance(model_data['name'],str) or not isinstance(model_data['version'],str) or len(model_data['name'])>150 or len(model_data['version'])>100:
            fail(422,'INVALID_MODEL','Tên hoặc phiên bản model không hợp lệ.')
        model = db.scalar(select(AIModel).where(AIModel.name==model_data['name'], AIModel.version==model_data['version']))
        if not model:
            model = AIModel(name=model_data['name'], version=model_data['version'])
            db.add(model)
            db.flush()
        model_id = model.id
    timing = a.get('thoi_gian_ms')
    timing = timing.get('inference') if isinstance(timing, dict) else timing
    if type(timing) not in (int, float) or not math.isfinite(timing) or timing < 0:
        timing = None
    run = InferenceRun(id=uuid4(), media_id=media.id, camera_id=camera.id, model_id=model_id, inference_ms=timing)
    db.add(run)
    db.flush()
    objects = a.get('doi_tuong') if metadata is not None else None
    if objects is None:
        objects = [{'nhan':media.disease_name, 'tin_cay':media.confidence}]
    for o in objects:
        db.add(AIObject(inference_id=run.id, class_name=o['nhan'], confidence=o.get('tin_cay'), bounding_box=o.get('xyxy')))
