"""Adapter xe thật. Mọi hàm trả về sớm; cap_nhat chạy từ main thread.
Không tự định vị GPS/nhảy trạm. START do người vận hành xác nhận cho một chuyến.
"""
import time
from ..dung_chung.kieu_du_lieu import SuKien

class XeESP32:
    def __init__(self,net,cam,cfg,tuyen,phat,xac_nhan_start=False,clock=time.monotonic):
        floor,ceiling=cfg.get('pwm_min',90),cfg.get('pwm_max',100)
        speeds=(cfg.get('pwm_tiep_can'),cfg.get('pwm_chay'))
        if (type(floor) is not int or type(ceiling) is not int or
                any(type(v) is not int for v in speeds) or
                not 90 <= floor <= speeds[0] <= speeds[1] <= ceiling <= 100):
            raise ValueError('Xe mới yêu cầu 90 <= pwm_tiep_can <= pwm_chay <= 100; hiệu chỉnh trên xe thật')
        self.net,self.cam,self.cfg,self.tuyen,self.phat=net,cam,cfg,tuyen,phat
        self.clock=clock
        self.phase='BOOT'; self.created=None; self.last_status=0
        self.status=None; self.ready=False; self.fault=False
        self.start_armed=xac_nhan_start; self.started=False; self.finished=False; self.next=0
        self.ma=None; self.target=None; self.last_station=None; self.occupied=False
        self.last_obs=-1; self.hit=0; self.clear=0; self.last_kind=''
        self.last_seen=0; self.depart_at=0; self.deadline=0; self.stop_obs=None
        self.ticket=None; self.run_ticket=None
        self.travel_deadline=0; self.frames_after=0

    def _error(self,msg):
        if self.fault: return
        print('LOI XE:', msg, '; STATE=', self.status, flush=True)
        self.fault=True; self.phase='LOI'; self.ready=False
        try: self.net.gui('HOLD')
        except Exception: pass
        self.phat(SuKien('', 'LOI_XE', msg))

    def bat_dau_tuyen(self,stations):
        if self.started or not self.start_armed:
            raise RuntimeError('Cần đặt xe tại START và khởi động lại với --xac-nhan-start')
        if stations != self.tuyen['tram']:
            raise ValueError('Xe thật chỉ chạy đầy đủ tuyến cấu hình, không nhảy trạm')
        if not self.da_khoa(): raise RuntimeError('Chờ ESP32 xác nhận HOLD/QUIET trước khi bắt đầu')
        self.start_armed=False; self.started=True; self.next=0

    def _frame(self):
        obs=self.cam.doc()
        if obs is None or self.clock()-obs.luc>self.cfg['frame_max_s']:
            raise RuntimeError('Camera trạm chưa sẵn sàng hoặc frame quá cũ')
        return obs

    def _run(self,ma,target):
        if self.fault or not self.da_khoa(): raise RuntimeError('Xe chưa được giữ dừng hoặc đang lỗi')
        self._frame()
        self.ma,self.target=ma,target
        self.phase='WAIT_RUN'; self.deadline=self.clock()+3
        self.run_ticket=self.net.gui('RUN',self.cfg['pwm_chay'])
        self.hit=self.clear=0; self.last_kind=''; self.last_obs=-1

    def di_den(self,ma,tram):
        if not self.started: raise RuntimeError('Chưa xác nhận START cho chuyến')
        # Tiếp tục sau tạm dừng giữa tác vụ: chụp lại trạm hiện tại, không chạy vòng.
        if self.occupied and tram==self.last_station and self.da_khoa():
            self.ma=ma; self.phat(SuKien(ma,'DEN_TRAM',tram)); return
        if self.next>=len(self.tuyen['tram']) or tram!=self.tuyen['tram'][self.next]:
            raise ValueError('Trạm không đúng thứ tự vật lý của tuyến')
        self._run(ma,tram)

    def den_end(self,ma):
        if self.finished: raise RuntimeError('Đã kết thúc tại END; không tự chạy lại')
        if self.next!=len(self.tuyen['tram']): raise RuntimeError('Chưa đủ trạm để tới END')
        self._run(ma,'END')

    def ve(self,ma):
        raise RuntimeError('Tuyến một chiều chưa có đường về; chỉ hỗ trợ tạm dừng tại chỗ')

    def dung(self,ma):
        self.ma=ma; self.phase='WAIT_PAUSE'; self.deadline=self.clock()+3
        self.ticket=self.net.gui('HOLD')

    def da_khoa(self):
        s=self.status
        return bool(not self.fault and self.ready and s and s['held'] and s['quiet']
                    and not s['fault'] and self.clock()-self.last_status<=self.cfg['phan_hoi_max_s'])

    def _held_for_ticket(self):
        return self.da_khoa() and self.status['ticket']==self.ticket

    def cap_nhat(self):
        now=self.clock()
        if self.fault: return
        self.net.song()
        if self.created is None:
            self.created=now; self.ticket=self.net.gui('HELLO')
        for at,parts in self.net.doc():
            if parts[0]=='ERROR': self._error('Serial ESP32: '+' '.join(parts[1:])); return
            if len(parts)>=4 and parts[2]=='ERR':
                self._error('ESP32: '+' '.join(parts)); return
            if len(parts)==10 and parts[2]=='STATE':
                try:
                    ticket,held,quiet,fault,mode,l,r=map(int,parts[3:])
                except ValueError:
                    self._error('Phản hồi STATE sai'); return
                self.status=dict(ticket=str(ticket),held=bool(held),quiet=bool(quiet),
                                 fault=bool(fault),mode=mode,l=l,r=r)
                self.last_status=at
                if fault: self._error('ESP32 chốt lỗi, kiểm tra và khởi động lại'); return
                if self.phase=='BOOT' and self.status['ticket']==self.ticket and held and quiet:
                    self.ready=True; self.phase='IDLE'
        if not self.ready:
            if now-self.created>6: self._error('ESP32 không hoàn tất bắt tay HOLD')
            return
        if now-self.last_status>self.cfg['phan_hoi_max_s']:
            self._error('Mất phản hồi ESP32'); return
        if self.phase=='WAIT_PAUSE':
            if self._held_for_ticket():
                self.phase='IDLE'; self.phat(SuKien(self.ma,'DA_DUNG'))
            elif now>self.deadline: self._error('Quá hạn dừng xe')
            return
        if self.phase=='WAIT_STOP':
            if self._held_for_ticket():
                obs=self._frame(); v=self.cfg['vach']
                # Yêu cầu quan sát sau khi xác nhận quiet, không dùng ảnh lúc còn chạy.
                if obs.so<=self.stop_obs.so: return
                kind='END' if self.target=='END' else 'TRAM'
                if (obs.loai!=kind or not v['y_dung']-0.06<=obs.y<=v['y_dung_max']
                        or abs(obs.x-0.5)>v['x_sai_so_max'] or abs(obs.goc)>v['goc_max_do']):
                    self._error('Xe dừng ngoài vùng mốc cho phép; cần căn lại thủ công'); return
                self.phase='IDLE'; self.occupied=True
                if self.target=='END':
                    self.finished=True
                    self.phat(SuKien(self.ma,'DEN_END'))
                else:
                    self.last_station=self.target; self.next+=1
                    self.phat(SuKien(self.ma,'DEN_TRAM',self.target))
            elif now>self.deadline: self._error('Không xác nhận dừng tại trạm')
            return
        if self.phase=='WAIT_RUN':
            if self.status['ticket']==self.run_ticket and not self.status['held']:
                self.phase='LEAVE' if self.occupied else 'SEEK'
                self.depart_at=now; self.deadline=now+self.cfg['max_di_den_s']
                self.travel_deadline=self.deadline
                self.depart_counts=(self.status['l'],self.status['r'])
            elif now>self.deadline: self._error('Không xác nhận lệnh chạy')
            return
        if self.phase not in {'SEEK','APPROACH','LEAVE','AVOID'}: return
        if self.status['held']: self._error('Xe tự dừng ngoài trình tự trạm'); return
        try: obs=self._frame()
        except Exception as e: self._error(str(e)); return
        mode=self.status['mode']
        if mode in range(2,12):
            # CHECK_SIDES through ALIGN_HEADING belong to the original ESP32 FSM.
            # Never count a station or command a camera stop while it is detouring.
            self.phase='AVOID'; self.deadline=self.travel_deadline
            self.hit=self.clear=0; self.last_kind=''; self.last_obs=obs.so
            if now>self.deadline: self._error('Quá hạn di chuyển khi né vật cản')
            return
        if mode!=1: self._error('Xe không ở FOLLOW_LINE hoặc trạng thái né hợp lệ'); return
        if self.phase=='AVOID':
            self.phase='LEAVE' if self.occupied else 'SEEK'
            self.depart_at=now; self.deadline=self.travel_deadline
            self.frames_after=now; self.last_obs=obs.so
            self.hit=self.clear=0; self.last_kind=''
            return
        if now>self.deadline: self._error('Quá hạn tiếp cận trạm/END'); return
        if obs.luc<=self.frames_after: return
        if obs.so==self.last_obs: return  # Không đếm một frame nhiều lần.
        self.last_obs=obs.so
        v=self.cfg['vach']
        if obs.loai=='MO_HO': self._error('Mốc đỏ và END cùng xuất hiện'); return
        if self.phase=='LEAVE':
            self.clear=self.clear+1 if not obs.loai else 0
            if self.clear>=v['clear_frames']:
                self.phase='SEEK'; self.occupied=False; self.hit=0; self.last_kind=''
            elif now-self.depart_at>self.cfg['roi_moc_max_s']:
                self._error('Không xác nhận đã rời mốc cũ')
            return
        expected='END' if self.target=='END' else 'TRAM'
        if obs.loai and obs.loai!=expected:
            self._error('Gặp END sớm hoặc gặp thêm trạm sau trạm cuối'); return
        if obs.loai==expected:
            self.hit=self.hit+1 if self.last_kind==expected else 1
            self.last_kind=expected; self.last_seen=now
        else:
            self.hit=0; self.last_kind=''
            if self.phase=='APPROACH' and now-self.last_seen>v['mat_moc_max_s']:
                self._error('Mất mốc khi đang tiếp cận')
            return
        if self.hit<v['confirm_frames']: return
        if self.phase=='SEEK' and obs.y>=v['y_tiep_can']:
            self.net.gui('CAP',self.cfg['pwm_tiep_can'])
            self.phase='APPROACH'; self.deadline=min(now+self.cfg['tiep_can_max_s'],self.travel_deadline)
        if self.phase=='APPROACH' and obs.y>=v['y_dung']:
            if obs.y>v['y_dung_max']:
                self._error('Đã vượt vùng dừng'); return
            self.stop_obs=obs; self.ticket=self.net.gui('HOLD')
            self.phase='WAIT_STOP'; self.deadline=now+3

    def close(self):
        self.ready=False; self.fault=True
        try: self.net.gui('HOLD')
        finally:
            self.net.close(); self.cam.close()
