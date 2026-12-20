"""Web-compatible Pi HTTP API, scoped to the authenticated vehicle."""
import base64
import io
import json
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Body, Depends, Query, Response, UploadFile
from fastapi.security import HTTPAuthorizationCredentials
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .db import get_db
from .models import Device, RobotJob, RobotStatus, Vehicle, Mission, CommandResult, now
from .security import authorize_vehicle, bearer, current_user, digest, fail

from .mission_data import mission_id, validate_objects

router = APIRouter(prefix="/api", tags=["Robot / web compatibility"])
COMMANDS = {"home", "tu_the", "chup", "quet", "DAT_Z_QUET", "TAM_DUNG", "DUNG",
            "HUY_VA_VE", "BAT_DAU_CHUYEN", "DI_DEN_TRAM", "TIEP_TUC"}
STOP = {"DUNG", "TAM_DUNG", "HUY_VA_VE"}


def scope(vehicle_id: UUID | None = Query(default=None),
          auth: HTTPAuthorizationCredentials | None = Depends(bearer),
          db: Session = Depends(get_db)):
    device = db.scalar(select(Device).where(Device.key_hash == digest(auth.credentials),
                         Device.active.is_(True))) if auth else None
    if device:
        if vehicle_id and device.vehicle_id != vehicle_id:
            fail(403, "FORBIDDEN", "Khóa Pi không thuộc xe này.")
        return device.vehicle_id, device, None
    user = current_user(auth, db)
    if not vehicle_id:
        fail(422, "VEHICLE_REQUIRED", "Cần vehicle_id khi gọi từ app/web.")
    authorize_vehicle(db, user, vehicle_id)
    return vehicle_id, None, user


def status_row(db, vehicle_id):
    # Also serialize concurrent polls/updates for the same vehicle.
    db.execute(insert(RobotStatus).values(vehicle_id=vehicle_id, payload={})
               .on_conflict_do_nothing(index_elements=[RobotStatus.vehicle_id]))
    return db.scalar(select(RobotStatus).where(RobotStatus.vehicle_id == vehicle_id).with_for_update())


def expire(db, vehicle_id):
    expired = db.scalars(select(RobotJob).where(RobotJob.vehicle_id==vehicle_id,
        RobotJob.state=='CHO', RobotJob.created < now()-timedelta(seconds=30))).all()
    for job in expired:
        if job.mission_id:
            m = db.get(Mission, job.mission_id)
            if m.status == 'CHO':
                m.status, m.end_time = 'HET_HAN', now()
    db.execute(update(RobotJob).where(RobotJob.vehicle_id == vehicle_id,
               RobotJob.state == "CHO", RobotJob.created < now() - timedelta(seconds=30))
               .values(state="HET_HAN"))


def require_user(s, db, write=False):
    if not s[2]:
        fail(403, "FORBIDDEN", "API này dành cho người dùng app/web.")
    authorize_vehicle(db, s[2], s[0], write=write)


def require_pi(s):
    if not s[1]:
        fail(403, "FORBIDDEN", "API này dành cho Raspberry Pi.")


@router.post("/lenh")
def command(body: dict = Body(), s=Depends(scope), db: Session = Depends(get_db)):
    require_user(s, db, write=True)
    if body.get("loai") not in COMMANDS:
        fail(422, "INVALID_COMMAND", "Lệnh không được hỗ trợ bởi bản web.")
    # Lock the vehicle before expiring/cancelling/enqueueing jobs.
    db.scalar(select(Vehicle).where(Vehicle.id == s[0]).with_for_update())
    expire(db, s[0])
    if body["loai"] in STOP:
        for pending_job in db.scalars(select(RobotJob).where(RobotJob.vehicle_id==s[0], RobotJob.state=='CHO')):
            if pending_job.mission_id:
                m = db.get(Mission, pending_job.mission_id)
                if m.status == 'CHO':
                    m.status, m.end_time = 'DA_HUY', now()
        db.execute(update(RobotJob).where(RobotJob.vehicle_id == s[0], RobotJob.state == "CHO")
                   .values(state="DA_HUY"))
    else:
        state = db.get(RobotStatus, s[0])
        if not state or not state.updated or (now() - state.updated).total_seconds() > 5:
            fail(409, "ROBOT_OFFLINE", "Pi chưa kết nối hoặc trạng thái đã quá cũ.")
        pending = db.scalars(select(RobotJob).where(RobotJob.vehicle_id == s[0], RobotJob.state == "CHO")).all()
        if len(pending) >= 20:
            fail(409, "QUEUE_FULL", "Hàng đợi lệnh đã đầy.")
    mid = None
    jid = uuid4().hex
    if body['loai'] == 'BAT_DAU_CHUYEN':
        stations = body.get('tram')
        if not isinstance(stations, list) or not stations or len(stations)>100 or any(not isinstance(t,str) or not 1<=len(t)<=100 for t in stations):
            fail(422, 'INVALID_ROUTE', 'Cần danh sách trạm hợp lệ.')
        p = db.get(RobotStatus, s[0]).payload
        esp = p.get('esp32') or {}
        if not (p.get('xe_san_sang') is True and p.get('goc_z_da_xac_nhan') is True and
                esp.get('held') is True and esp.get('quiet') is True and not esp.get('fault') and
                p.get('trang_thai') == 'SAN_SANG'):
            fail(409, 'NOT_READY', 'Cần Pi sẵn sàng, ESP32 HOLD/QUIET và xác nhận gốc Z.')
        active = db.scalar(select(Mission).where(Mission.vehicle_id==s[0], Mission.status.in_(['CHO','DANG_DI','DANG_CAMERA','TAM_DUNG','DANG_DI_END','DANG_DUNG'])))
        if active:
            fail(409, 'MISSION_ACTIVE', 'Xe đã có chuyến đang thực hiện hoặc đang chờ.')
        mid = UUID(jid)
        db.add(Mission(id=mid, vehicle_id=s[0], started_by=s[2].id, status='CHO', stations=stations))
        db.flush()
    job = RobotJob(id=jid, vehicle_id=s[0], payload=body, user_id=s[2].id, command_type=body['loai'], mission_id=mid)
    if not mid and body['loai'] in STOP | {'TIEP_TUC'}:
        latest = db.scalar(select(Mission).where(Mission.vehicle_id==s[0], Mission.status.in_(['DANG_DI','DANG_CAMERA','TAM_DUNG','DANG_DI_END','DANG_DUNG'])).order_by(Mission.start_time.desc()).limit(1))
        job.mission_id = latest.id if latest else None
    db.add(job)
    db.commit()
    return {"id": job.id}


@router.post("/nhan_lenh")
def take_command(body: dict = Body(), s=Depends(scope), db: Session = Depends(get_db)):
    require_pi(s)
    db.scalar(select(Vehicle).where(Vehicle.id == s[0]).with_for_update())
    expire(db, s[0])
    job = db.scalar(select(RobotJob).where(RobotJob.vehicle_id == s[0], RobotJob.state == "CHO")
                    .order_by(RobotJob.created, RobotJob.id).with_for_update(skip_locked=True).limit(1))
    result = None
    if job:
        job.state = "DANG_LAM"
        result = {"id": job.id, "lenh": job.payload}
    s[1].last_seen = now()
    db.commit()
    return result


@router.post("/robot")
def robot(body: dict = Body(), s=Depends(scope), db: Session = Depends(get_db)):
    require_pi(s)
    row = status_row(db, s[0])
    row.payload, row.updated = body, now()
    db.get(Vehicle, s[0]).status = str(body.get('trang_thai', 'UNKNOWN'))[:30]
    mid = mission_id(db, s[0], body.get('ma_chuyen'))
    if mid:
        mission = db.get(Mission, mid)
        if mission.status not in ('COMPLETED','STOPPED'):
            mission.status = str(body.get('trang_thai', mission.status))[:30]
            if mission.start_time is None and mission.status != 'CHO':
                mission.start_time = now()
    s[1].last_seen = now()
    db.commit()
    return {"ok": True}


@router.get("/trang_thai")
def state(s=Depends(scope), db: Session = Depends(get_db)):
    require_user(s, db)
    expire(db, s[0])
    row = db.get(RobotStatus, s[0])
    online = bool(row and row.updated and (now() - row.updated).total_seconds() <= 5)
    jobs = db.scalars(select(RobotJob).where(RobotJob.vehicle_id == s[0])
                     .order_by(RobotJob.created.desc(), RobotJob.id.desc()).limit(30)).all()
    out = {"online": online, "robot": {"payload": json.dumps(row.payload, ensure_ascii=False),
           "updated": row.updated.timestamp()} if row and row.updated else None,
           "jobs": [{"id": j.id, "payload": json.dumps(j.payload, ensure_ascii=False),
                     "state": j.state, "created": j.created.timestamp(),
                     "result": json.dumps(j.result, ensure_ascii=False) if j.result else None} for j in jobs]}
    db.commit()
    return out


@router.post("/ket_qua")
def result(body: dict = Body(), s=Depends(scope), db: Session = Depends(get_db)):
    require_pi(s)
    db.scalar(select(Vehicle).where(Vehicle.id == s[0]).with_for_update())
    details = body.get("ket_qua", {})
    if not isinstance(details, dict) or not isinstance(details.get("anh", []), list):
        fail(422, "INVALID_RESULT", "ket_qua phải là object, anh phải là danh sách.")
    if any(not isinstance(a, dict) for a in details.get("anh", [])):
        fail(422, "INVALID_RESULT", "Phần tử ảnh sai định dạng.")
    try:
        jid = UUID(body["id"]).hex
    except (ValueError, KeyError, TypeError, AttributeError):
        fail(422, "INVALID_ID", "id phải là UUID.")
    job = db.get(RobotJob, jid)
    if job and job.vehicle_id != s[0]:
        fail(403, "FORBIDDEN", "Kết quả không thuộc xe này.")
    stored = json.loads(json.dumps(body))
    for a in stored.get("ket_qua", {}).get("anh", []):
        a.pop("anh_goc_base64", None)
    if job and job.state in {"XONG", "LOI"}:
        if job.result != stored:
            fail(409, "RESULT_CONFLICT", "ID đã được dùng cho kết quả khác.")
        if not body.get("ket_qua", {}).get("anh"):
            return {"ok": True, "da_co": True}
    images = body.get("ket_qua", {}).get("anh", [])
    if images:
        if len(images) != 1 or images[0].get("anh_id") != jid:
            fail(422, "INVALID_RESULT", "Mỗi kết quả ảnh cần một ID ổn định.")
        a = images[0]
        try:
            data = base64.b64decode(a["anh_goc_base64"], validate=True)
            captured = datetime.fromtimestamp(float(a["time"]), timezone.utc)
            objects = a.get("doi_tuong", [])
            validate_objects(objects)
            best = max(objects, key=lambda o: float(o["tin_cay"])) if objects else None
            label = ("Lỗi nhận diện AI" if body.get("loi") else
                     "Dữ liệu mô phỏng" if a.get("mo_phong") else
                     best["nhan"] if best else "Không phát hiện đối tượng")
            meta = {"message_id": str(UUID(jid)), "disease_name": label,
                    "confidence": best["tin_cay"] if best and not body.get("loi") else None,
                    "captured_at": captured.isoformat()}
        except (ValueError, TypeError, KeyError, OverflowError, OSError):
            fail(422, "INVALID_RESULT", "Ảnh hoặc kết quả AI sai định dạng.")
        from .main import receive_detection
        receive_detection(s[0], json.dumps(meta), UploadFile(file=io.BytesIO(data), filename="leaf.jpg"), s[1], db, pi_metadata=a)
    if not job:
        # The web server also accepts independent Pi reports and results queued
        # before this backend existed. They are reports, not executed commands.
        job = RobotJob(id=jid, vehicle_id=s[0], payload={} if images else {"loai": "BAO_CAO_TU_PI"})
        db.add(job)
    reported_mission = mission_id(db, s[0], body.get('ma_chuyen'))
    if reported_mission:
        if job.mission_id and job.mission_id != reported_mission:
            fail(409, 'MISSION_CONFLICT', 'Kết quả không khớp chuyến của lệnh.')
        job.mission_id = reported_mission
    job.state = "LOI" if body.get("loi") else "XONG"
    # Keep full Pi metadata, but do not duplicate the image in JSON storage.
    job.result = stored
    db.flush()
    prior_result = db.scalar(select(CommandResult).where(CommandResult.command_id == job.id))
    if not prior_result:
        db.add(CommandResult(command_id=job.id, success=not bool(body.get('loi')), payload=stored))
    details = body.get('ket_qua', {})
    if job.mission_id:
        mission = db.get(Mission, job.mission_id)
        if mission.status in ('COMPLETED','STOPPED'):
            pass
        elif body.get('loi'):
            mission.status = 'LOI'
        elif details.get('ket_thuc_chuyen'):
            mission.status, mission.end_time = 'COMPLETED', now()
        elif details.get('chap_nhan_chuyen') and mission.status == 'CHO':
            mission.status, mission.start_time = 'DANG_DI', now()
        elif details.get('da_dung'):
            mission.status = 'TAM_DUNG' if job.command_type == 'TAM_DUNG' else 'STOPPED'
            if mission.status == 'STOPPED':
                mission.end_time = now()
    s[1].last_seen = now()
    db.commit()
    return {"ok": True}


@router.post("/live/xem")
def watch(body: dict = Body(), s=Depends(scope), db: Session = Depends(get_db)):
    require_user(s, db)
    row = status_row(db, s[0])
    row.viewer_until = now() + timedelta(seconds=4)
    db.commit()
    return {"ok": True}


@router.post("/live/yeu_cau")
def demand(body: dict = Body(), s=Depends(scope), db: Session = Depends(get_db)):
    require_pi(s)
    row = db.get(RobotStatus, s[0])
    return {"bat": bool(row and row.viewer_until and row.viewer_until > now())}


@router.post("/live/frame")
def frame_upload(body: dict = Body(), s=Depends(scope), db: Session = Depends(get_db)):
    require_pi(s)
    try:
        raw = base64.b64decode(body["jpeg"], validate=True)
        if len(raw) > 300000:
            raise ValueError()
        with Image.open(io.BytesIO(raw)) as im:
            if im.format != "JPEG" or im.width > 640 or im.height > 480:
                raise ValueError()
            im.verify()
    except (ValueError, KeyError, TypeError, OSError, UnidentifiedImageError):
        fail(422, "INVALID_FRAME", "Cần JPEG tối đa 640×480 và 300 KB.")
    row = status_row(db, s[0])
    row.frame, row.frame_at = raw, now()
    db.commit()
    return {"ok": True}


@router.get("/live/frame")
def frame_read(s=Depends(scope), db: Session = Depends(get_db)):
    require_user(s, db)
    row = db.get(RobotStatus, s[0])
    if not row or not row.frame_at or (now() - row.frame_at).total_seconds() > 3:
        fail(503, "CAMERA_OFFLINE", "Chưa có ảnh camera mới từ Pi.")
    return Response(row.frame, media_type="image/jpeg", headers={"Cache-Control": "no-store"})


@router.get('/v1/vehicles/{vehicle_id}/missions')
def missions(vehicle_id: UUID, user=Depends(current_user), db: Session=Depends(get_db)):
    authorize_vehicle(db, user, vehicle_id)
    rows = db.scalars(select(Mission).where(Mission.vehicle_id==vehicle_id).order_by(Mission.start_time.desc().nulls_last(), Mission.id.desc()).limit(100)).all()
    return [{'id':str(m.id), 'status':m.status, 'start_time':m.start_time, 'end_time':m.end_time,
             'stations':m.stations} for m in rows]
