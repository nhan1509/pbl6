"""Windows deployment helper. No wheel command is sent by this program."""
import argparse, os, secrets, shutil, subprocess, sys
from pathlib import Path

ROOT=Path(__file__).resolve().parent
OLD=Path(r'D:\Videos\PBL6_GhepTram_START_6Tram_END_ULN2003\PBL6_GhepTram')

def run(args):subprocess.run(list(map(str,args)),check=True)

def token():
    path=ROOT/'xe_token.txt'
    if not path.exists():
        previous=OLD/'xe_token.txt'
        if previous.exists():shutil.copy2(previous,path)
        else:path.write_text(secrets.token_urlsafe(32),encoding='ascii')
    value=path.read_text(encoding='ascii').strip()
    if len(value)<24:raise ValueError('xe_token.txt must contain at least 24 characters')
    return path,value

def upload(board):
    from serial.tools import list_ports
    ports=list(list_ports.comports())
    for port in ports:print(port.device,port.description)
    vid,pid=(0x0843,0x5740) if board=='uno' else (0x10c4,0xea60)
    match=[p.device for p in ports if (p.vid,p.pid)==(vid,pid)]
    selected=match[0] if len(match)==1 else input('Nhap cong '+board+' (vi du COM4/COM5): ').strip()
    if selected not in [p.device for p in ports]:raise ValueError('Port not present: '+selected)
    if next(p for p in ports if p.device==selected).vid is None:
        raise ValueError('Selected port is not a detected USB board: '+selected)
    env='uno' if board=='uno' else 'esp32devkit_v1'
    project=ROOT if board=='uno' else ROOT/'PBL6_Autonomous_Car'
    print('Uploading',board,'on',selected)
    run([sys.executable,'-m','platformio','run','--project-dir',project,'-e',env,'-t','upload','--upload-port',selected])

def send(host):
    openssh=Path(os.environ.get('WINDIR',r'C:\Windows'))/'System32/OpenSSH'
    ssh,scp=openssh/'ssh.exe',openssh/'scp.exe'
    if not ssh.is_file() or not scp.is_file():raise FileNotFoundError('Windows OpenSSH ssh.exe/scp.exe is missing')
    path,_=token()
    stage='/home/pi/PBL6_trien_khai'
    run([ssh,host,'umask 077; mkdir -p '+stage])
    files=[ROOT/'goi_pi.zip',ROOT/'cai_dat_pi.py',path]
    for file in files:
        if not file.is_file():raise FileNotFoundError(file)
    run([scp,*files,host+':'+stage+'/'])
    run([ssh,host,'python3 '+stage+'/cai_dat_pi.py --goi '+stage+'/goi_pi.zip --token '+stage+'/xe_token.txt'])
    print('Pi installation finished. On Pi: cd /home/pi/PBL6_cap_nhat; bash chay_full.sh')

def server():
    _,value=token()
    python=ROOT/'.venv_server/Scripts/python.exe'
    if not python.is_file():python=OLD/'.venv_server/Scripts/python.exe'
    if not python.is_file():
        python=ROOT/'.venv_server/Scripts/python.exe'
        py=shutil.which('py')
        if not py:raise FileNotFoundError('Need Python 3 (py launcher) or an existing .venv_server')
        run([py,'-3','-m','venv',ROOT/'.venv_server'])
        run([python,'-m','pip','install','Pillow>=10,<14','tzdata'])
    os.chdir(ROOT)
    env=dict(os.environ,XE_TOKEN=value,XE_BIND='0.0.0.0')
    print('Web: http://localhost:8080 - keep this window open.')
    subprocess.run([str(python),'-u','-m','may_chu.chay_server'],env=env,check=True)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    mode=p.add_mutually_exclusive_group(required=True)
    mode.add_argument('--nap',choices=('uno','esp32'))
    mode.add_argument('--gui-pi',action='store_true')
    mode.add_argument('--server',action='store_true')
    p.add_argument('--host',default='pi@192.168.137.65')
    args=p.parse_args()
    if args.nap:upload(args.nap)
    elif args.gui_pi:send(args.host)
    else:server()

if __name__=='__main__':
    try:main()
    except (OSError,ValueError,subprocess.CalledProcessError) as error:
        print('ERROR:',error,file=sys.stderr);raise SystemExit(1)
