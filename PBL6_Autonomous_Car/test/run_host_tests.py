"""Linux/Windows host runner; no firmware upload. Partner tests + Pi integration."""
from pathlib import Path
import subprocess,tempfile,sys
from concurrent.futures import ThreadPoolExecutor
R=Path(__file__).resolve().parents[1]
def run(args):subprocess.run(args,check=True)
def main():
 with tempfile.TemporaryDirectory(prefix='pbl6_modular_') as temp:
  out=Path(temp)
  common=['g++','-std=c++11','-Wall','-Wextra','-pedantic','-Werror','-I'+str(R/'test/support'),'-I'+str(R/'include'),'-I'+str(R/'src')]
  sources=sorted(p for p in (R/'src').rglob('*.cpp') if p.name!='main.cpp')
  for integrated in [False,True]:
   flags=['-DPBL6_NATIVE_TEST','-DPBL6_MODULAR','-DPBL6_PI_CONTROL_ENABLED='+str(int(integrated))]
   objects=[out/(str(i)+('_pi.o' if integrated else '_standalone.o')) for i in range(len(sources))]
   with ThreadPoolExecutor(max_workers=4) as pool:
    list(pool.map(run,[common+flags+['-c',str(p),'-o',str(o)] for p,o in zip(sources,objects)]))
   suite='test_pi_integration' if integrated else 'test_motor_pwm'
   exe=out/(suite+('.exe' if sys.platform=='win32' else ''))
   run(common+flags+[str(R/'test'/suite/'test_main.cpp')]+list(map(str,objects))+['-o',str(exe)])
   run([str(exe)])
  exe=out/('firmware_link.exe' if sys.platform=='win32' else 'firmware_link')
  run(common+['-DPBL6_PI_CONTROL_ENABLED=1',str(R/'test/support/firmware_link.cpp')]+list(map(str,sources))+[str(R/'src/main.cpp'),'-o',str(exe)])
  run([str(exe)])
if __name__=='__main__':main()
