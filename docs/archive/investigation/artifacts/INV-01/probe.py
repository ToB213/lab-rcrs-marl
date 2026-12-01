from pathlib import Path
import socket, subprocess, time
root=Path.cwd()
cfg=root/'maps/test/config'
port=37931
for n in (1,2):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(('127.0.0.1',port))
    log=root/f'probe-{n}'
    log.mkdir(exist_ok=True)
    argv=['java','-Djava.awt.headless=true',f'-Dlog4j.log.dir={log}','-cp',f'{root}/jars/*:{root}/lib/*','kernel.StartKernel','-c',str(cfg/'kernel.cfg'),'--nogui','--nomenu',f'--gis.map.dir={root}/maps/test/map',f'--kernel.port={port}',f'--kernel.logname={log}/rescue.log.7z']
    with (log/'stdout.log').open('w') as out:
        p=subprocess.Popen(argv,stdout=out,stderr=subprocess.STDOUT,cwd=root/'scripts')
        try:
            for _ in range(100):
                if p.poll() is not None: raise RuntimeError(f'kernel exited: {p.returncode}')
                try:
                    with socket.create_connection(('127.0.0.1',port),timeout=.2): break
                except OSError: time.sleep(.1)
            else: raise TimeoutError('listener did not start')
            print(n,'listener ready',flush=True)
        finally:
            if p.poll() is None:
                p.terminate()
                try: p.wait(timeout=5)
                except subprocess.TimeoutExpired: p.kill();p.wait()
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1)
        s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1);s.bind(('127.0.0.1',port))
    print(n,'exit',p.returncode,'port released',flush=True)
