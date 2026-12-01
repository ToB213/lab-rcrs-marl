from pathlib import Path
import re
import time
import socket
import shutil
import subprocess
d=Path.cwd()
cfg=d/'maps/test/config'
source=(cfg/'kernel-inline.cfg').read_text()
profile=cfg/'phase0.cfg'
profile.write_text('\n'.join(line for line in source.splitlines() if not any(x in line for x in ('kernel.viewers.auto','kernel.agents.auto','FireSimulatorWrapper','IgnitionSimulator')))+'\nkernel.agents.auto +: sample.SampleCivilian*n\n')
mapdir=d/'maps/phase0-police'
mapdir.mkdir(exist_ok=True)
shutil.copyfile(d/'maps/test/map/map.gml',mapdir/'map.gml')
scenario=(d/'maps/test/map/scenario.xml').read_text()
scenario=scenario.replace('scenario:firebrigade','scenario:policeforce')
scenario='\n'.join(x for x in scenario.splitlines() if 'scenario:ambulanceteam' not in x)
(mapdir/'scenario.xml').write_text(scenario)
launcher=d/'adf/config/launcher.yaml'
setup=launcher.read_text().replace('port: 37931','port: 37932').replace('port: 27931','port: 37932').replace('count: 100','count: 0').replace('count: 5','count: 0').replace('police:\n        count: 0','police:\n        count: 2',1)
launcher.write_text(setup)
(d/'adf/targets.json').write_text('{"210552869":912,"1962675462":274}')
for n in range(2):
    log=d/f'target-{n}'
    log.mkdir(exist_ok=True)
    with (log/'stdout.log').open('w') as f:
        kernel=subprocess.Popen(['java','-Djava.awt.headless=true',f'-Dlog4j.configuration=file:{d}/log4j.properties',f'-Dlog4j.log.dir={log}','-cp',f'{d}/jars/*:{d}/lib/*','kernel.StartKernel','-c',str(profile),'--nogui','--nomenu',f'--gis.map.dir={d}/maps/phase0-police','--kernel.port=37932','--kernel.timesteps=8','--kernel.agents.think-time=500','--kernel.startup.connect-time=10000',f'--kernel.logname={log}/rescue.log.7z'],cwd=d/'scripts',stdout=f,stderr=subprocess.STDOUT)
    agent=None
    try:
        with (log/'agents.log').open('w') as out:
            for _ in range(100):
                if kernel.poll() is not None: raise RuntimeError('kernel exited')
                try:
                    with socket.create_connection(('127.0.0.1',37932),timeout=.2): break
                except OSError: time.sleep(.1)
            else: raise TimeoutError('kernel listener')
            agent=subprocess.Popen([str(d/'adf/.venv/bin/python'),'main.py'],cwd=d/'adf',stdout=out,stderr=subprocess.STDOUT)
            for _ in range(300):
                logfile=log/'kernel.log'
                if logfile.exists() and 'Kernel has shut down' in logfile.read_text(): break
                if kernel.poll() is not None: break
                time.sleep(.1)
    finally:
        for process in (agent,kernel):
            if process and process.poll() is None:
                process.terminate()
                try: process.wait(timeout=3)
                except subprocess.TimeoutExpired: process.kill();process.wait()
    events=(log/'kernel.log').read_text()
    assert re.findall(r'Timestep (\d+) complete',events)==list('12345678')
    assert 'Kernel has shut down' in events
    print(f'episode {n}: eight timesteps, normal shutdown',flush=True)
