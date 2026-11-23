"""Kiểm tra project hiện hành; không mở cổng hoặc chạy motor thật."""
import subprocess,sys,shutil
from pathlib import Path
R=Path(__file__).resolve().parents[1]
def main():
    subprocess.run([sys.executable,'-m','unittest','discover','-s','kiem_tra','-v'],cwd=R,check=True)
    if not shutil.which('g++'):
        print('CHƯA CHẠY C++: cần g++. Python PASS không thay kiểm thử firmware.');return
    subprocess.run([sys.executable,str(R/'PBL6_Autonomous_Car/test/run_host_tests.py')],cwd=R,check=True)
    subprocess.run([sys.executable,str(R/'tests/uno_camera/run.py')],cwd=R,check=True)
if __name__=='__main__':main()
