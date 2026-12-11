import hashlib
import json
import shutil
import sqlite3
import subprocess
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from portal.backup import backup, restore, verify
from portal import offsite


def html(text):
    body=('<!doctype html><p>'+text+'</p>').encode();return hashlib.sha256(body).hexdigest(),body


class Fixture(unittest.TestCase):
    def setUp(self):
        self.tmp=Path(tempfile.mkdtemp());self.data=self.tmp/'data';self.out=self.tmp/'backups'
        (self.data/'files').mkdir(parents=True)
        with closing(sqlite3.connect(self.data/'bottifact.sqlite3')) as db:
            db.executescript('CREATE TABLE operation_status(key TEXT PRIMARY KEY,value TEXT);CREATE TABLE artifacts(id TEXT);'
                             'CREATE TABLE versions(id TEXT,sha TEXT);CREATE TABLE events(id TEXT);CREATE TABLE grants(id TEXT);')
        self.config=self.tmp/'config.env';self.config.write_text('BOTTIFACT_SECRET=s3cret\n')

    def tearDown(self):shutil.rmtree(self.tmp)

    def add(self,vid,text,attachment=None):
        digest,body=html(text);(self.data/'files'/(digest+'.html')).write_bytes(body)
        if attachment:
            folder=self.data/'files'/'attachments'/vid;folder.mkdir(parents=True,exist_ok=True);(folder/'a.pdf').write_bytes(attachment)
        with closing(sqlite3.connect(self.data/'bottifact.sqlite3')) as db:db.execute('INSERT INTO versions VALUES(?,?)',(vid,digest));db.commit()
        return digest


class BackupTests(Fixture):
    def test_config_stays_out_of_data_snapshots_and_is_kept_once(self):
        self.add('v1','one')
        first=backup(self.data,self.out,self.config);second=backup(self.data,self.out,self.config)
        for snap in (first,second):
            self.assertFalse((snap/'config.env').exists())
            self.assertNotIn('config.env',json.loads((snap/'manifest.json').read_text())['files'])
        saved=list((self.out/'config').glob('config-*.env'))
        self.assertEqual(len(saved),1);self.assertEqual(saved[0].read_text(),self.config.read_text())
        self.assertEqual(saved[0].stat().st_mode&0o777,0o600)
        self.config.write_text('BOTTIFACT_SECRET=rotated\n');backup(self.data,self.out,self.config)
        self.assertEqual(len(list((self.out/'config').glob('config-*.env'))),2)

    def test_unchanged_files_are_hardlinked_between_snapshots(self):
        digest=self.add('v1','one',attachment=b'%PDF-1')
        first=backup(self.data,self.out)
        (self.data/'files'/'attachments'/'v1'/'a.pdf').write_bytes(b'%PDF-2')
        other=self.add('v2','two')
        second=backup(self.data,self.out)
        same=lambda rel:(first/rel).stat().st_ino==(second/rel).stat().st_ino
        self.assertTrue(same('files/'+digest+'.html'))
        self.assertFalse(same('files/attachments/v1/a.pdf'))
        self.assertEqual((second/'files/attachments/v1/a.pdf').read_bytes(),b'%PDF-2')
        self.assertTrue((second/'files'/(other+'.html')).is_file())
        verify(second)
        proof=restore(second,self.tmp/'restored');self.assertEqual(proof['counts']['versions'],2)
        # A restore is a real copy: editing it never reaches the snapshots.
        self.assertNotEqual((self.tmp/'restored'/'files'/(digest+'.html')).stat().st_ino,(second/'files'/(digest+'.html')).stat().st_ino)


@unittest.skipUnless(shutil.which('age') and shutil.which('age-keygen'),'age no está instalado')
class OffsiteEncryptionTests(Fixture):
    def test_sealed_copy_restores_and_never_holds_config(self):
        self.add('v1','one',attachment=b'%PDF-1')
        snap=backup(self.data,self.out)
        # Snapshots from before the change still carry config.env inside: offsite drops it.
        manifest=json.loads((snap/'manifest.json').read_text())
        shutil.copyfile(self.config,snap/'config.env');manifest['files']['config.env']=hashlib.sha256(self.config.read_bytes()).hexdigest()
        (snap/'manifest.json').write_text(json.dumps(manifest))
        key=self.tmp/'key.txt';subprocess.run(['age-keygen','-o',str(key)],check=True,capture_output=True)
        recipients=self.tmp/'recipients.txt'
        recipients.write_text(subprocess.run(['age-keygen','-y',str(key)],check=True,capture_output=True,text=True).stdout)
        work=self.tmp/'work';shutil.copytree(snap,work/snap.name)
        verify(work/snap.name);offsite.strip_config(work/snap.name);verify(work/snap.name)
        sealed=self.tmp/'offsite'/(snap.name+'.tgz.age');sealed.parent.mkdir()
        offsite.seal(work/snap.name,sealed,recipients)
        self.assertNotIn(b's3cret',sealed.read_bytes());self.assertNotIn(b'<!doctype',sealed.read_bytes())
        with self.assertRaises(subprocess.CalledProcessError):
            wrong=self.tmp/'wrong.txt';subprocess.run(['age-keygen','-o',str(wrong)],check=True,capture_output=True)
            offsite.restore(sealed,wrong,self.tmp/'nope')
        proof=offsite.restore(sealed,key,self.tmp/'back')
        self.assertEqual(proof['counts']['versions'],1);self.assertFalse((self.tmp/'back'/'config.env').exists())
        with self.assertRaises(ValueError):offsite.restore(sealed,key,self.tmp/'back')


if __name__=='__main__':unittest.main()
