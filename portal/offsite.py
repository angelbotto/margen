"""Copia privada fuera del NAS, verificada y cifrada con age antes de informar éxito. Para launchd/cron.

pull: baja el último snapshot, lo verifica en un directorio temporal, quita la configuración y guarda
sólo `snapshot-*.tgz.age` (cifrado a las llaves públicas de --recipients). La configuración del portal
viaja aparte, directo de `docker exec cat` a age, sin tocar disco en claro.
restore: descifra con la identidad privada (que no vive junto a la copia), verifica y restaura en un destino nuevo.
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import tarfile
import tempfile
import time
from pathlib import Path
try:
    from portal.backup import verify
except ImportError:  # launchd runs this file next to backup.py
    from backup import verify

SNAPSHOT=r'snapshot-\d{8}-\d{6}-[a-f0-9]{6}'


def age():
    found=shutil.which('age') or next((p for p in ('/opt/homebrew/bin/age','/usr/local/bin/age') if Path(p).is_file()),None)
    if not found:raise SystemExit('Falta age (brew install age): la copia externa no se guarda sin cifrar.')
    return found


def extract(archive,into):
    with tarfile.open(archive) as tar:
        for m in tar:
            if m.issym() or m.islnk() or not (m.isfile() or m.isdir()) or not (into/m.name).resolve().is_relative_to(into.resolve()):raise ValueError('Archivo de respaldo inválido.')
        tar.extractall(into,filter='data')


def strip_config(folder):
    """Snapshots made before config moved out of them still carry config.env: verify, then drop it."""
    manifest=json.loads((folder/'manifest.json').read_text())
    if manifest['files'].pop('config.env',None) is None:return
    (folder/'config.env').unlink()
    (folder/'manifest.json').write_text(json.dumps(manifest,indent=2))


def seal(folder,target,recipients):
    """Tar the verified folder and encrypt it; the plaintext archive never leaves the temporary directory."""
    plain=folder.parent/'sealed.tgz'
    with tarfile.open(plain,'w:gz') as tar:tar.add(folder,arcname=folder.name)
    partial=target.with_name('.'+target.name+'.partial')
    subprocess.run([age(),'-R',str(recipients),'-o',str(partial),str(plain)],check=True)
    os.chmod(partial,0o600);partial.rename(target)


def pull(args):
    if not re.fullmatch(r'[\w.@-]+',args.host):raise SystemExit('Host SSH inválido.')
    if not Path(args.recipients).is_file():raise SystemExit('Falta el archivo de destinatarios age (--recipients).')
    age()
    base=['/usr/bin/ssh','-o','BatchMode=yes','-o','ConnectTimeout=15',args.host]
    docker='sudo -n /usr/local/bin/docker exec bottifact-worker '
    get="python -c 'from pathlib import Path;p=sorted(Path(\"/backups\").glob(\"snapshot-*\"));print(p[-1].name if p else \"\")'"
    name=subprocess.check_output(base+[docker+get],text=True).strip()
    if not re.fullmatch(SNAPSHOT,name):raise SystemExit('No hay un respaldo completo disponible.')
    args.output.mkdir(parents=True,exist_ok=True,mode=0o700);os.chmod(args.output,0o700)
    final=args.output/(name+'.tgz.age');proof_file=args.output/(name+'.json')
    if not final.exists():
        with tempfile.TemporaryDirectory(prefix='.download-',dir=args.output) as tmp:
            tmp=Path(tmp);archive=tmp/'backup.tgz'
            with archive.open('wb') as stream:subprocess.run(base+[docker+'tar czf - -C /backups '+name],stdout=stream,check=True)
            extract(archive,tmp);archive.unlink()
            verify(tmp/name);strip_config(tmp/name);proof=verify(tmp/name)
            proof_file.write_text(json.dumps(proof));seal(tmp/name,final,args.recipients)
    proof=json.loads(proof_file.read_text())
    pull_config(base,docker,args)
    state={'ok':True,'at':int(time.time()),'detail':'Copia verificada y cifrada (age) fuera del NAS, en Mac mini. '+str(proof['files'])+' archivos.'}
    code="python -c 'import sys,json;from portal.backup import status;status(\"/data\",\"external\",json.load(sys.stdin))'"
    subprocess.run(base+[docker.replace('exec ','exec -i ')+code],input=json.dumps(state).encode(),check=True)
    for old in sorted(args.output.glob('snapshot-*.tgz.age'),reverse=True)[args.keep:]:
        old.unlink();old.with_name(old.name.removesuffix('.tgz.age')+'.json').unlink(missing_ok=True)
    if args.purge_plaintext:
        for old in args.output.glob('snapshot-*'):
            if old.is_dir() and not old.is_symlink() and re.fullmatch(SNAPSHOT,old.name):shutil.rmtree(old)
    print(json.dumps(state,ensure_ascii=False))


def pull_config(base,docker,args):
    get="python -c 'from pathlib import Path;p=sorted(Path(\"/backups/config\").glob(\"config-*.env\"));print(p[-1].name if p else \"\")'"
    name=subprocess.check_output(base+[docker+get],text=True).strip()
    if not re.fullmatch(r'config-\d{8}-\d{6}-[a-f0-9]{6}\.env',name):return None
    folder=args.output/'config';folder.mkdir(exist_ok=True,mode=0o700)
    target=folder/(name+'.age')
    if target.exists():return target
    partial=folder/('.'+target.name+'.partial')
    reader=subprocess.Popen(base+[docker+'cat /backups/config/'+name],stdout=subprocess.PIPE)
    subprocess.run([age(),'-R',str(args.recipients),'-o',str(partial)],stdin=reader.stdout,check=True)
    reader.stdout.close()
    if reader.wait()!=0:
        partial.unlink(missing_ok=True);raise SystemExit('No se pudo leer la configuración del NAS.')
    os.chmod(partial,0o600);partial.rename(target)
    return target


def restore(archive,identity,target):
    """Decrypt, extract and verify into a new directory. Never overwrites."""
    archive=Path(archive);target=Path(target)
    if target.exists():raise ValueError('La restauración requiere un destino nuevo.')
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.restore-',dir=target.parent) as tmp:
        tmp=Path(tmp);plain=tmp/'backup.tgz'
        subprocess.run([age(),'-d','-i',str(identity),'-o',str(plain),str(archive)],check=True)
        extract(plain,tmp);plain.unlink()
        folders=[p for p in tmp.iterdir() if p.is_dir()]
        if len(folders)!=1 or not re.fullmatch(SNAPSHOT,folders[0].name):raise ValueError('Archivo cifrado sin un snapshot único.')
        proof=verify(folders[0]);folders[0].rename(target)
    return proof


def main():
    p=argparse.ArgumentParser();sub=p.add_subparsers(dest='action')
    for parser in (p,sub.add_parser('pull')):
        parser.add_argument('--host');parser.add_argument('--output',type=Path)
        parser.add_argument('--recipients',help='Archivo con llaves públicas age (una por línea).')
        parser.add_argument('--keep',type=int,default=7)
        parser.add_argument('--purge-plaintext',action='store_true',help='Borra copias antiguas sin cifrar (snapshot-*/).')
    r=sub.add_parser('restore');r.add_argument('archive');r.add_argument('--identity',required=True);r.add_argument('--target',required=True)
    args=p.parse_args()
    if args.action=='restore':print(json.dumps(restore(args.archive,args.identity,args.target)));return
    if not args.host or not args.output:p.error('pull requiere --host y --output')
    pull(args)

if __name__=='__main__':main()
