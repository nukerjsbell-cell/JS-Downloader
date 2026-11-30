"""One-shot, explicitly armed queue completion power actions."""
import ctypes as ct
import os
from pathlib import Path
import subprocess
from engines import HIDDEN

ACTIONS=("Shut down","Sleep","Hibernate")

def eligible(selected,jobs,busy):
    if busy:return False
    states={job["id"]:job["state"] for job in jobs}
    return bool(selected) and all(states.get(id)=="Completed" for id in selected)

def invoke_power(action):
    if action=="Shut down":
        binary=Path(os.environ["SystemRoot"])/"System32/shutdown.exe"
        subprocess.run([binary,"/s","/t","0"],creationflags=HIDDEN,check=True,timeout=10)
    elif action in ("Sleep","Hibernate"):
        sleeper=ct.WinDLL("powrprof",use_last_error=True).SetSuspendState
        sleeper.argtypes=[ct.c_ubyte]*3
        sleeper.restype=ct.c_ubyte
        if not sleeper(action=="Hibernate",False,False):
            raise OSError("Windows refused the requested power action.")
    else:raise ValueError("Unknown power action.")
