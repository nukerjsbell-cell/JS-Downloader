"""Child process lifetime and bounded pipe readers for the Windows adapters."""
import ctypes as ct
from ctypes import wintypes as wt
import os
import subprocess
import threading
import time
from engines import HIDDEN
from transfer import Issue, check

kernel = ct.WinDLL("kernel32",use_last_error=True)
class Basic(ct.Structure):
    _fields_ = [("process_time",ct.c_longlong),("job_time",ct.c_longlong),("flags",wt.DWORD),("working_min",ct.c_size_t),("working_max",ct.c_size_t),("processes",wt.DWORD),("affinity",ct.c_size_t),("priority",wt.DWORD),("schedule",wt.DWORD)]
class Extended(ct.Structure):
    _fields_ = [("basic",Basic),("io",ct.c_uint64*6),("sizes",ct.c_size_t*4)]
kernel.CreateJobObjectW.restype = wt.HANDLE
kernel.SetInformationJobObject.argtypes = [wt.HANDLE,ct.c_int,ct.c_void_p,wt.DWORD]
kernel.AssignProcessToJobObject.argtypes = [wt.HANDLE,wt.HANDLE]
kernel.CloseHandle.argtypes = [wt.HANDLE]

class Child:
    def __init__(self,args,folder=None,stdin=None):
        self.handle = kernel.CreateJobObjectW(None,None)
        info = Extended()
        info.basic.flags = 0x2000
        if not self.handle or not kernel.SetInformationJobObject(self.handle,9,ct.byref(info),ct.sizeof(info)):
            raise OSError("Could not create process group.")
        try:
            self.p = subprocess.Popen(list(map(str,args)),cwd=folder,stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,creationflags=HIDDEN)
            if not kernel.AssignProcessToJobObject(self.handle,int(self.p._handle)):
                self.p.kill()
                self.p.wait()
                raise OSError("Could not supervise engine.")
            if stdin is not None:
                self.p.stdin.write(stdin)
                self.p.stdin.close()
        except BaseException:
            kernel.CloseHandle(self.handle)
            raise
    def close(self):
        kernel.CloseHandle(self.handle)
        self.p.wait()
        self.p.stdout.close()

def execute(args,stop,folder=None,sink=None,cap=8*1024*1024,timeout=None,stdin=None,pulse=None,grace=None):
    child=Child(args,folder,stdin)
    data=bytearray()
    errors=[]
    def read():
        try:
            while chunk:=child.p.stdout.read1(65536):
                if sink:
                    sink(chunk)
                elif len(data)+len(chunk)<=cap:
                    data.extend(chunk)
                else:
                    raise Issue("Failed","Engine output exceeded the inspection limit.")
        except BaseException as exc:
            errors.append(exc)
            child.p.kill()
    reader=threading.Thread(target=read,daemon=True)
    start=time.monotonic()
    reader.start()
    try:
        while child.p.poll() is None:
            if stop.is_set() and grace:
                grace()
            check(stop)
            if timeout and time.monotonic()-start>timeout:
                raise Issue("Failed","The engine timed out.")
            if pulse:
                pulse()
            stop.wait(.2)
        reader.join(5)
        if errors:
            raise errors[0]
        check(stop)
        return child.p.returncode,bytes(data)
    finally:
        child.close()
        reader.join(2)

