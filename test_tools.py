import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import threading
import unittest
import zipfile
from adapters import ADAPTERS, engine
from queue_service import Queue
from storage import Store, protect
from archives import volume

class Tools(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.db=Store(self.root/"db")
        self.q=Queue(self.db,ADAPTERS)
    def tearDown(self):
        self.q.close()
        self.db.db.close()
        self.tmp.cleanup()
    def job(self,path,kind,name,opts=None):
        id=self.db.add(str(path),kind,self.root/"out",name,opts)
        self.q.work(id,threading.Event())
        return self.db.get(id)
    def test_zip_and_unsafe(self):
        for filename,result in [("nested/item.txt","Completed"),("../escape.txt","Failed"),("C:/escape.txt","Failed")]:
            path=self.root/(hashlib.sha256(filename.encode()).hexdigest()[:10]+".zip")
            with zipfile.ZipFile(path,"w") as z:
                z.writestr(filename,"fixture")
            job=self.job(path,"Archive",path.stem)
            self.assertEqual(job["state"],result,job["message"])
            if result=="Completed":
                self.assertEqual((Path(job["final"])/filename).read_text(),"fixture")
        corrupt=self.root/"corrupt.zip"
        corrupt.write_bytes(b"damaged")
        self.assertEqual(self.job(corrupt,"Archive","bad")["state"],"Failed")
    def test_7z_and_missing_volume_and_password(self):
        source=self.root/"fixture.txt"
        source.write_bytes(bytes(range(256))*3000)
        archive=self.root/"split.7z"
        exe=engine("7-Zip")
        subprocess.run([exe,"a","-mx0","-v200k",archive,source],check=True,stdout=subprocess.DEVNULL)
        self.assertEqual(volume("split.7z.002"),("split.7z",2))
        job=self.job(str(archive)+".001","Archive","split")
        self.assertEqual(job["state"],"Completed",job["message"])
        self.assertEqual((Path(job["final"])/source.name).read_bytes(),source.read_bytes())
        Path(str(archive)+".002").unlink()
        self.assertNotEqual(self.job(str(archive)+".001","Archive","missing",{"attempt":2})["state"],"Completed")
        protected=self.root/"protected.7z"
        subprocess.run([exe,"a","-pfixture",protected,source],check=True,stdout=subprocess.DEVNULL)
        self.assertNotEqual(self.job(protected,"Archive","wrong",{"password":protect("wrong")})["state"],"Completed")
        good=self.job(protected,"Archive","correct",{"password":protect("fixture"),"attempt":2})
        self.assertEqual(good["state"],"Completed",good["message"])
        self.assertEqual((Path(good["final"])/source.name).read_bytes(),source.read_bytes())
    def test_exact_renamed_volume_set(self):
        data=self.root/"important.txt"
        data.write_bytes(bytes(range(256))*1000)
        archive=self.root/"part.7z"
        subprocess.run([engine("7-Zip"),"a","-mx0","-v100k",archive,data],check=True,stdout=subprocess.DEVNULL)
        volumes=[]
        for file in sorted(self.root.glob("part.7z.*")):
            name=file.name
            moved=file.with_name("renamed-"+name)
            file.rename(moved)
            volumes.append([str(moved),name,hashlib.sha256(moved.read_bytes()).hexdigest()])
            file.write_bytes(b"unrelated volume")
        j=self.job(volumes[0][0],"Archive","manifest",{"volumes":volumes})
        self.assertEqual(j["state"],"Completed",j["message"])
        self.assertEqual((Path(j["final"])/data.name).read_bytes(),data.read_bytes())
    def test_convert_and_inspect(self):
        src=self.root/"audio.wav"
        subprocess.run([engine("FFmpeg"),"-loglevel","error","-f","lavfi","-i","sine=frequency=440:duration=1",src],check=True)
        job=self.job(src,"Conversion","output.flac",{"ext":"flac"})
        self.assertEqual(job["state"],"Completed",job["message"])
        self.assertTrue(Path(job["final"]).read_bytes().startswith(b"fLaC"))

