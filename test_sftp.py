import hashlib
import io
from pathlib import Path
import socket
import stat
import tempfile
import threading
import unittest
try:
    import paramiko
except ImportError:
    paramiko=None
from adapters import ADAPTERS
from queue_service import Queue
from storage import Store,protect

@unittest.skipIf(paramiko is None,"Install requirements-qa.txt for the SFTP server fixture")
class SFTP(unittest.TestCase):
    def test_pinned_local_sftp(self):
        data=b"authorized SFTP bytes"*100
        class Login(paramiko.ServerInterface):
            def check_auth_password(self,user,password):
                return paramiko.AUTH_SUCCESSFUL if (user,password)==("reader","fixture") else paramiko.AUTH_FAILED
            def check_channel_request(self,kind,chanid):
                return paramiko.OPEN_SUCCEEDED if kind=="session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
        class Files(paramiko.SFTPServerInterface):
            def stat(self,path):
                if path!="/fixture.bin":return paramiko.SFTP_NO_SUCH_FILE
                attr=paramiko.SFTPAttributes()
                attr.st_mode=stat.S_IFREG|0o444
                attr.st_size=len(data)
                attr.st_mtime=attr.st_atime=1700000000
                return attr
            lstat=stat
            def open(self,path,flags,attr):
                if path!="/fixture.bin":return paramiko.SFTP_NO_SUCH_FILE
                handle=paramiko.SFTPHandle(flags)
                handle.readfile=io.BytesIO(data)
                handle.stat=lambda:self.stat(path)
                return handle
        key=paramiko.RSAKey.generate(2048)
        done=threading.Event()
        srv=socket.socket()
        srv.bind(("127.0.0.1",0))
        srv.listen()
        srv.settimeout(.3)
        transports=[]
        def accept():
            while not done.is_set():
                try: sock,_=srv.accept()
                except socket.timeout:continue
                except OSError:return
                conn=paramiko.Transport(sock)
                options=conn.get_security_options()
                options.kex=tuple(k for k in options.kex if "group-exchange" not in k)
                conn.add_server_key(key)
                conn.set_subsystem_handler("sftp",paramiko.SFTPServer,Files)
                transports.append(conn)
                conn.start_server(event=threading.Event(),server=Login())
        t=threading.Thread(target=accept,daemon=True)
        t.start()
        try:
            with tempfile.TemporaryDirectory() as tmp:
                db=Store(Path(tmp)/"db")
                try:
                    for correct in (True,False):
                        opts=dict(sshuser=protect("reader"),sshpassword=protect("fixture"),hostkey=hashlib.sha1(key.asbytes()).hexdigest() if correct else "0"*40)
                        id=db.add(f"sftp://127.0.0.1:{srv.getsockname()[1]}/fixture.bin","SFTP",Path(tmp)/"out","SFTP job",opts)
                        stop=threading.Event()
                        timer=threading.Timer(30,stop.set)
                        timer.start()
                        try:Queue(db,ADAPTERS).work(id,stop)
                        finally:timer.cancel()
                        job=db.get(id)
                        if correct:
                            self.assertEqual(job["state"],"Completed",job["message"])
                            self.assertEqual((Path(job["final"])/"fixture.bin").read_bytes(),data)
                        else:
                            self.assertEqual(job["state"],"Failed")
                            self.assertFalse(job["final"])
                finally: db.db.close()
        finally:
            done.set()
            srv.close()
            for conn in transports: conn.close()
            t.join()

