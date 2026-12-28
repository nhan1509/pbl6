"""Station PTZ sequence over the existing JSONL channel, driven by mission ticks."""
from concurrent.futures import ThreadPoolExecutor
from time import monotonic
from uuid import uuid4


def scan_presets(station_id, z_mm):
    if len(station_id) < 2 or station_id[0] != 'S' or not station_id[1:].isdigit():
        raise ValueError('Station ID must use S01 format')
    if type(z_mm) is not int or not 0 <= z_mm <= 150:
        raise ValueError('Z must be a confirmed integer in 0..150 mm')
    # The mission pose starts at Pan 0. Alternate so each station begins where
    # the previous sweep ended: odd 0 -> 180, even 180 -> 0.
    sweep = (0, 180) if int(station_id[1:]) % 2 else (180, 0)
    return [(f'PAN_{pan:03d}', (pan, z_mm)) for pan in sweep]


class StationPTZTask:
    def __init__(self, channel, capture, emit, presets, *, hold_pose=False):
        self.channel, self.capture, self.emit = channel, capture, emit
        self.presets = list(presets)
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.sequence = 0
        self.pending = {}
        self.motion = None
        self.next_status = 0.
        self.last_status = None
        self.last_status_at = None
        self.last_ready_at = None
        self.status = 'IDLE'
        self.stage = 'IDLE'
        self.future = None
        self.station = None
        self.index = 0
        self.ready_for_drive = False
        self.permit = False
        self.cancel_confirmed = True
        self.scan_z_mm = None
        self.scan_index = None
        self.hold_pose = hold_pose
        self.prepared = False
        self.manual_pose_held = False
        self.purpose = 'STATION'
        self.setup_pose = None
        self.inspect_pose, self.leaving = None, False

    @property
    def protocol_minor(self):
        return 2 if self.hold_pose else 1

    @property
    def needs_prepare(self):
        return self.hold_pose and not self.prepared

    def configure_scan(self, z_mm):
        if type(z_mm) is not int or not 0 <= z_mm <= 150:
            raise ValueError("Z must be a confirmed integer in 0..150 mm")
        self.scan_z_mm = z_mm

    @property
    def can_start_task(self):
        return self.cancel_confirmed and (self.future is None or self.future.done())

    def send(self, name, values, now):
        seq = self.sequence + 1
        key = f'PTZ_{seq}'
        if not self.channel.submit(key, seq, name, values, now):
            return False
        self.sequence = seq
        self.pending[key] = (name, now + (52. if name in ('PTZ_HOME','PTZ_PRESET','PTZ_PAN') else 1.))
        if name != 'PTZ_STATUS':
            self.motion = key
        self.next_status = now + .25
        return True

    def start_task(self, station_id, now):
        if not self.can_start_task:
            raise RuntimeError('Previous PTZ task has not stopped')
        self.station, self.session = station_id, uuid4().hex
        self.index = 0
        self.purpose = 'STATION'
        self.status, self.stage = 'RUNNING', 'PRESET' if self.hold_pose else 'HOME'
        if self.hold_pose and not self.prepared:
            raise RuntimeError('PTZ mission pose has not been prepared')
        if self.scan_z_mm is None:
            self.active_presets = self.presets
        else:
            self.active_presets = scan_presets(station_id, self.scan_z_mm)
        self.ready_for_drive = False
        self.permit = False
        self.future = None
        self.emit(dict(event='station_ptz_start',station_id=station_id,session=self.session))

    def start_prepare(self, now):
        if not self.can_start_task or self.scan_z_mm is None:
            raise RuntimeError('Confirmed mission PTZ pose required')
        self.purpose, self.station = 'PREPARE', None
        self.setup_pose = (0, self.scan_z_mm)
        self.status, self.stage = 'RUNNING', 'HOME'
        self.ready_for_drive = self.permit = False
        self.emit(dict(event='mission_ptz_prepare', z_mm=self.scan_z_mm))

    def start_finish(self, now):
        if not self.can_start_task:
            raise RuntimeError('PTZ previous task has not stopped')
        self.purpose, self.station = 'FINISH', None
        self.status, self.stage = 'RUNNING', 'HOME'
        self.ready_for_drive = self.permit = False
        self.emit(dict(event='mission_ptz_finish'))

    def start_inspection(self, station_id, now):
        """Hand Pan and Z to the operator while the car stands at a station."""
        if not self.can_start_task or not (self.hold_pose and self.prepared):
            raise RuntimeError('PTZ mission pose has not been prepared')
        self.purpose, self.station = 'INSPECT', station_id
        self.status, self.stage = 'RUNNING', 'INSPECT'
        self.inspect_pose, self.leaving = None, False
        self.ready_for_drive = self.permit = False
        self.emit(dict(event='station_inspection_start',station_id=station_id))

    @property
    def inspecting(self):
        return self.purpose == 'INSPECT' and self.status == 'RUNNING'

    def set_inspect_pose(self, pan, z_mm):
        """Keep only the newest request; a running move is finished first."""
        if (type(pan) is not int or type(z_mm) is not int or not 0 <= pan <= 180 or not 0 <= z_mm <= 150
                or not self.inspecting or self.leaving):
            return False
        self.inspect_pose = (pan,z_mm)
        return True

    def end_inspection(self):
        """Finish the running move, then hold a pose that may travel."""
        if not self.inspecting:
            return False
        if not self.leaving:
            self.leaving, self.inspect_pose = True, None
        return True

    def _travel_pose(self):
        # At either end a limit switch is pressed; vibration while driving could
        # open it, and the ESP32 would then stop the car.
        data = self.last_status or {}
        pan, z = data.get('pan_estimated'), data.get('z_estimated_mm')
        if pan is None or z is None or 5 <= z <= 145:
            return None
        return round(pan), 10 if z < 5 else 140

    def start_home_check(self, now):
        self.start_finish(now)
        self.purpose = 'HOME_CHECK'

    def can_reset(self, now):
        return self.reset_blocker(now) is None

    def reset_blocker(self, now):
        data = self.last_status or {}
        if not self.hold_pose:
            return 'Firmware/PTZ chưa bật profile giữ pose.'
        if not self.can_start_task or self.status == 'RUNNING':
            return 'PTZ vẫn đang chạy lệnh trước.'
        if self.last_status_at is None or not 0 <= now-self.last_status_at <= .6:
            return 'Chưa có trạng thái PTZ mới.'
        if data.get('minor') != self.protocol_minor:
            return 'Phiên bản giao thức PTZ không khớp.'
        if data.get('stable') != 1:
            return 'Tín hiệu công tắc PTZ chưa ổn định.'
        if data.get('z_max') != 0:
            return 'Công tắc Z MAX đang tác động.'
        if data.get('ptz_state') == 'FAULT':
            if data.get('z_min') != 0 or data.get('z_max') != 0:
                return (f"PTZ báo {data.get('error')}; firmware chỉ xóa FAULT khi cả hai công tắc giới hạn nhả "
                        f"(MIN={data.get('z_min')}, MAX={data.get('z_max')}).")
            return None
        if data.get('error') == 'NONE':
            if data.get('ptz_state') in ('UNHOMED','READY','POSITION_REACHED'):
                return None
            return f"PTZ đang ở trạng thái {data.get('ptz_state', 'không rõ')}."
        return f"Không thể xóa lỗi PTZ {data.get('error')} ở trạng thái {data.get('ptz_state')}."

    def start_reset(self, now):
        if not self.can_reset(now):
            raise RuntimeError('PTZ reset preconditions are not verified')
        clear = self.last_status.get('ptz_state') == 'FAULT'
        self.start_finish(now)
        if clear:
            self.stage = 'CLEAR'
        self.prepared = False
        self.manual_pose_held = False
        self.emit(dict(event='mission_ptz_reset', clear_link_fault=clear))

    def start_manual_pose(self, now, pose):
        self.start_reset(now)
        self.purpose = 'MANUAL'
        self.setup_pose = pose

    def pose_matches(self, data, target):
        keys = ('pan_estimated', 'z_estimated_mm')
        return len(target) == len(keys) and all(data.get(key) is not None and abs(data[key] - angle) <= .02
                   for key, angle in zip(keys, target))

    def send_pose(self, pan, z_mm, now):
        return self.send('PTZ_PRESET', dict(pan=pan, tilt=90, z_mm=z_mm), now)

    def poll_status(self, now):
        return self.status

    def cancel_task(self):
        self.permit = False
        if self.status == 'RUNNING':
            self.status, self.stage = 'FAILED', 'CANCEL'
            self.prepared = False
            self.manual_pose_held = False
            self.ready_for_drive = False
            self.request_cancel(monotonic())
        elif self.stage == 'CANCEL':
            self.request_cancel(monotonic())
        if self.status == 'COMPLETED':
            self.status = 'IDLE'

    def fail(self, reason):
        if self.status != 'FAILED':
            self.emit(dict(event='station_ptz_failed',station_id=self.station,reason=reason))
        self.status, self.stage = 'FAILED', 'CANCEL'
        self.ready_for_drive = self.permit = False
        self.prepared = False
        self.manual_pose_held = False

    def request_cancel(self, now):
        self.cancel_confirmed = False
        self.pending.clear()
        self.motion = None
        if self.send('PTZ_STOP',{},now):
            self.stage = 'CANCELLING'

    def update(self, now, locked, stopped):
        if not locked and self.status != 'RUNNING' and self.stage == 'IDLE':
            # A vehicle ARM can supersede an idle STATUS request. The next
            # locked interval will read a fresh status before another ARM.
            self.pending.clear()
            self.ready_for_drive = False
            self.last_ready_at = None
            while self.channel.poll() is not None:
                pass
            return
        while (data := self.channel.poll()) is not None:
            key = data['command_id']
            if key not in self.pending:
                continue
            name, deadline = self.pending[key]
            self.sequence = max(self.sequence,int(data.get('high',0)))
            if data['status'] == 'ACCEPTED':
                continue
            del self.pending[key]
            if key == self.motion:
                self.motion = None
            if data.get('minor') != self.protocol_minor or data.get('unloaded') != 0:
                self.fail('PTZ_MISSION_PROFILE_REQUIRED')
                continue
            if name == 'PTZ_STATUS':
                if data['status'] == 'REJECTED' and data['error'] in ('DUPLICATE_OR_STALE','SEQUENCE'):
                    self.next_status = now
                    continue
                self.last_status = data
                self.last_status_at = now
                if self.stage == 'IDLE':
                    expected_pose = (data.get('held') == 1 and data['ptz_state'] == 'POSITION_REACHED'
                                     if self.hold_pose and self.prepared else
                                     data['ptz_state']=='UNHOMED'
                                     and data.get('z_min')==1 and data.get('z_max')==0)
                    self.ready_for_drive = (data['status']=='EXECUTED' and data['error']=='NONE'
                                            and expected_pose and data.get('stable')==1)
                    self.last_ready_at = now if self.ready_for_drive else None
                if self.status == 'RUNNING' and self.stage != 'CLEAR' and (data['error']!='NONE' or data['status']!='EXECUTED'):
                    self.fail(data['error'])
                elif self.stage == 'CAPTURE' and (data.get('capture_ready') != 1 or data['ptz_state'] != 'POSITION_REACHED'
                                                   or (self.hold_pose and data.get('held') != 1)):
                    self.fail('PTZ_POSITION_LOST')
                continue
            if self.stage == 'CANCELLING':
                self.cancel_confirmed = data['status']=='EXECUTED' and data.get('armed')==0
                self.stage = 'FAILED'
                continue
            if self.status != 'RUNNING':
                continue
            if data['status'] != 'EXECUTED' or data['error'] != 'NONE':
                self.fail(data['error'])
                continue
            if self.stage == 'CLEAR' and data['ptz_state']=='UNHOMED':
                self.stage = 'HOME'
            elif self.stage == 'HOME' and data['ptz_state']=='READY' and data.get('z_min')==1:
                if self.purpose == 'HOME_CHECK':
                    self.stage = 'STOP'
                    self.emit(dict(event='ptz_z_home_confirmed', z_min=1, z_max=data.get('z_max')))
                else:
                    self.stage = 'SETUP' if self.purpose in ('PREPARE','MANUAL') else ('PARK' if self.purpose == 'FINISH' else 'PRESET')
            elif self.stage == 'SETUP' and data['ptz_state']=='POSITION_REACHED' and data.get('capture_ready')==1:
                if not self.pose_matches(data, self.setup_pose):
                    self.fail('PTZ_POSITION_MISMATCH')
                else:
                    self.stage = 'HOLD'
            elif self.stage == 'HOLD' and data.get('held')==1 and data['ptz_state']=='POSITION_REACHED':
                self.prepared = self.purpose == 'PREPARE'
                self.manual_pose_held = self.purpose == 'MANUAL'
                self.stage, self.status = 'IDLE','COMPLETED'
                self.ready_for_drive, self.permit = self.prepared, False
                self.last_ready_at = now
                self.emit(dict(event='mission_ptz_held',purpose=self.purpose,station_id=self.station))
            elif self.stage == 'INSPECT_MOVE' and data['ptz_state']=='POSITION_REACHED' and data.get('capture_ready')==1:
                if not self.pose_matches(data, self.setup_pose):
                    self.fail('PTZ_POSITION_MISMATCH')
                else:
                    self.last_status, self.last_status_at = data, now
                    self.stage = 'INSPECT_HOLD'
            elif self.stage == 'INSPECT_HOLD' and data.get('held')==1 and data['ptz_state']=='POSITION_REACHED':
                self.last_status, self.last_status_at = data, now
                self.stage = 'INSPECT'
            elif self.stage == 'CAPTURE_HOLD' and data.get('held')==1 and data.get('capture_ready')==1:
                self.stage = 'CAPTURE'
                self.capture_data = dict(data)
                self.capture_after = now + .35
            elif self.stage in ('PRESET','PARK') and data['ptz_state']=='POSITION_REACHED' and data.get('capture_ready')==1:
                target = self.active_presets[self.index][1] if self.stage=='PRESET' else (90,0)
                if not self.pose_matches(data, target):
                    self.fail('PTZ_POSITION_MISMATCH')
                elif self.stage == 'PARK':
                    self.stage = 'STOP'
                else:
                    self.stage = 'CAPTURE_HOLD' if self.hold_pose else 'CAPTURE'
                    self.capture_data = dict(data)
                    self.capture_after = now + .35
            elif self.stage == 'STOP' and data['ptz_state']=='UNHOMED' and data.get('armed')==0 and (data.get('z_min')==1):
                self.prepared = False
                self.manual_pose_held = False
                self.stage, self.status = 'IDLE','COMPLETED'
                self.ready_for_drive, self.permit = True, False
                self.last_ready_at = now
                self.emit(dict(event='station_ptz_complete',station_id=self.station,session=getattr(self,'session',None)))
            else:
                self.fail('PTZ_UNEXPECTED_STATE')

        if any(now >= deadline for _,deadline in self.pending.values()):
            timed_out = [name for name, deadline in self.pending.values() if now >= deadline]
            idle_status_timeout = (self.stage == 'IDLE' and self.motion is None
                                   and all(name == 'PTZ_STATUS' for name, _ in self.pending.values()))
            self.pending.clear()
            self.motion = None
            if idle_status_timeout:
                self.ready_for_drive = False
                self.last_ready_at = None
                self.next_status = now
            else:
                self.emit(dict(event='station_ptz_timeout', station_id=self.station, stage=self.stage,
                               pending=timed_out,
                               last_status=self.last_status))
                self.fail('PTZ_REPLY_TIMEOUT')
        if self.status == 'RUNNING' and not stopped:
            self.fail('VEHICLE_NOT_STOPPED')
        if self.stage == 'CANCEL':
            self.request_cancel(now)
            return
        if not locked:
            self.ready_for_drive = False
            return
        if self.ready_for_drive and (self.last_ready_at is None or now-self.last_ready_at > .6):
            self.ready_for_drive = False
        if self.status == 'RUNNING':
            self.permit = stopped
            if self.motion is None:
                if self.stage == 'HOME':
                    self.send('PTZ_HOME',{},now)
                elif self.stage == 'CLEAR':
                    self.send('PTZ_CLEAR_FAULT',{},now)
                elif self.stage == 'SETUP':
                    pan,z = self.setup_pose
                    self.send_pose(pan,z,now)
                elif self.stage == 'INSPECT':
                    if self.leaving and self.inspect_pose is None:
                        self.inspect_pose = self._travel_pose()
                    if self.inspect_pose is not None:
                        self.setup_pose, self.inspect_pose = self.inspect_pose, None
                        self.stage = 'INSPECT_MOVE'
                    elif self.leaving:
                        self.stage, self.status = 'IDLE','COMPLETED'
                        self.ready_for_drive, self.permit = True, False
                        self.last_ready_at = now
                        self.emit(dict(event='station_inspection_end',station_id=self.station))
                elif self.stage == 'INSPECT_MOVE':
                    pan,z = self.setup_pose
                    self.send_pose(pan,z,now)
                elif self.stage in ('HOLD','CAPTURE_HOLD','INSPECT_HOLD'):
                    self.send('PTZ_HOLD',{},now)
                elif self.stage in ('PRESET','PARK'):
                    pan,z = self.active_presets[self.index][1] if self.stage=='PRESET' else (90,0)
                    if self.hold_pose and self.stage == 'PRESET':
                        self.send('PTZ_PAN',dict(pan=pan),now)
                    else:
                        self.send_pose(pan,z,now)
                elif self.stage == 'CAPTURE':
                    if self.future is None and now >= self.capture_after:
                        name,_ = self.active_presets[self.index]
                        self.future = self.pool.submit(self.capture,self.station,self.session,name,self.capture_data)
                        # Camera settling and on-station analysis both run in this task.
                        self.capture_deadline = now + 25.
                    if self.future is not None and self.future.done():
                        try:
                            image = self.future.result()
                        except Exception as error:
                            self.fail(str(error))
                        else:
                            self.emit(dict(event='station_ptz_capture',station_id=self.station,image=str(image)))
                            self.future = None
                            self.index += 1
                            if self.index < len(self.active_presets):
                                self.stage = 'PRESET'
                            elif self.hold_pose:
                                self.stage, self.status = 'IDLE','COMPLETED'
                                self.ready_for_drive, self.permit = True, False
                                self.last_ready_at = now
                                self.emit(dict(event='mission_ptz_held',purpose=self.purpose,station_id=self.station))
                            else:
                                self.stage = 'PARK'
                    elif self.future is not None and now >= self.capture_deadline:
                        self.fail('PTZ_CAPTURE_TIMEOUT')
                elif self.stage == 'STOP':
                    self.send('PTZ_STOP',{},now)
        if now >= self.next_status and not any(name=='PTZ_STATUS' for name,_ in self.pending.values()):
            self.send('PTZ_STATUS',{},now)

    def close(self):
        self.pool.shutdown(wait=True,cancel_futures=True)
