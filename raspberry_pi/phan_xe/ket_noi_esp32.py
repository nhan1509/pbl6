"""Một owner Serial ESP32. Không chờ readline trong vòng điều phối."""
import queue, threading, time, secrets

class KetNoiESP32:
    def __init__(self,port,reset_on_open=False):
        import serial
        self.s=serial.Serial(None,115200,timeout=0.02,write_timeout=0.1)
        self.s.dtr=False
        self.s.rts=False
        self.s.port=port
        self.s.open()
        try:
            if reset_on_open:
                # Explicit new run: GPIO0 released, pulse EN through RTS.
                self.s.rts=True
                time.sleep(0.15)
                self.s.rts=False
        except BaseException:
            self.s.close()
            raise
        self.stop=threading.Event()
        self.out=queue.Queue(maxsize=32)
        self.messages=queue.SimpleQueue()
        self.last_main=0.0
        self.prefix=secrets.randbelow(1000000)+1
        self.counter=0
        self.lock=threading.Lock()
        self.thread=threading.Thread(target=self.run,daemon=True)
        self.thread.start()

    def gui(self,op,value=None):
        with self.lock:
            self.counter+=1
            ticket=str(self.prefix*1000+self.counter)
        self.out.put_nowait(f'PI {ticket} {op}'+(' '+str(value) if value is not None else ''))
        return ticket

    def song(self):
        self.last_main=time.monotonic()

    def doc(self):
        result=[]
        for _ in range(100):
            try: result.append(self.messages.get_nowait())
            except queue.Empty: break
        return result

    def run(self):
        buf=bytearray()
        hb=status=0.0
        try:
            # ESP32 có thể reset khi mở USB. Luôn HOLD và không tự RUN.
            ready_at=time.monotonic()+2
            while not self.stop.is_set():
                now=time.monotonic()
                if now>=ready_at:
                    try: line=self.out.get_nowait()
                    except queue.Empty: line=None
                    if line: self.s.write((line+'\n').encode())
                    if now-hb>=0.2 and now-self.last_main<0.4:
                        self.s.write(b'PI 0 HB\n'); hb=now
                    if now-status>=0.1:
                        self.s.write(b'PI 0 STATUS\n'); status=now
                data=self.s.read(512)
                for ch in data:
                    if ch==10:
                        line=buf.decode(errors='replace').strip(); buf.clear()
                        if line.startswith('PI '):
                            parts=line.split()
                            if len(parts)>=4 and parts[2] in {'FAULT','ABORT'}:
                                self.messages.put((time.monotonic(),['ERROR','ESP32: '+' '.join(parts[3:])]))
                            else:
                                self.messages.put((time.monotonic(),parts))
                        elif line.startswith(('ABORT:', 'SONAR[', 'FAILED_STATE=')):
                            print('ESP32:',line,flush=True)
                    elif len(buf)<256: buf.append(ch)
                    else: buf.clear()
        except Exception as e:
            self.messages.put((time.monotonic(),['ERROR',str(e)]))
        finally:
            try: self.s.write(b'PI 0 HOLD\n')
            except Exception: pass
            self.s.close()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=1)
