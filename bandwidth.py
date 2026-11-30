"""A shared, round-robin HTTP byte budget with cancellable waiters."""
from collections import deque
import threading
import time

class Bandwidth:
    def __init__(self):
        self.condition=threading.Condition()
        self.waiters=deque()
        self.rate=0
        self.credit=0
        self.last=time.monotonic()

    def set_limit(self,kib):
        with self.condition:
            rate=max(0,kib)*1024
            if rate!=self.rate:
                self.rate=rate
                self.credit=min(self.credit,rate/4)
                self.condition.notify_all()

    def acquire(self,count,stop):
        ticket=object()
        with self.condition:
            if not self.rate:return True
            self.waiters.append(ticket)
            try:
                while count:
                    if stop.is_set():return False
                    if not self.rate:return True
                    now=time.monotonic()
                    self.credit=min(self.rate/4,self.credit+(now-self.last)*self.rate)
                    self.last=now
                    if self.waiters[0] is ticket and self.credit>=1:
                        used=min(count,int(self.credit),65536)
                        count-=used
                        self.credit-=used
                        if count:self.waiters.rotate(-1)
                        self.condition.notify_all()
                    if count:self.condition.wait(.035)
                return True
            finally:
                self.waiters.remove(ticket)
                self.condition.notify_all()
