"""Atomic, project-wide host reservations shared across independent state roots."""
import fcntl
import json
import os
import re
import sqlite3
import time
from contextlib import contextmanager
from datetime import datetime,timedelta,timezone
from pathlib import Path

from .policy import ROOT,digest

GLOBAL_BUDGET = ROOT/'staging/legal_dataset/host_budget.sqlite'


def allowed_delay(windows,instant=None):
    """UTC windows, half-open. Empty means unrestricted; no local timezone guesses."""
    if not windows:return 0
    dt=instant or datetime.now(timezone.utc)
    minute=dt.hour*60+dt.minute
    for window in windows:
        start,end=window['start'],window['end']
        a=int(start[:2])*60+int(start[3:]);b=int(end[:2])*60+int(end[3:])
        if dt.weekday() in window['weekdays'] and a<=minute<b:return 0
    waits=[]
    for days in range(8):
        day=dt+timedelta(days=days)
        for w in windows:
            if day.weekday() not in w['weekdays']:continue
            target=day.replace(hour=int(w['start'][:2]),minute=int(w['start'][3:]),second=0,microsecond=0)
            if target>dt:waits.append((target-dt).total_seconds())
    return min(waits) if waits else 86400


class HostLimiter:
    def __init__(self,path=GLOBAL_BUDGET):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True,mode=0o700)
        self.db=sqlite3.connect(self.path,timeout=10)
        os.chmod(self.path,0o600)
        self.db.execute('CREATE TABLE IF NOT EXISTS budgets(host TEXT PRIMARY KEY,next_at REAL NOT NULL,delay REAL NOT NULL,latency REAL NOT NULL DEFAULT 0)')
        self.db.commit()

    def close(self):self.db.close()

    @contextmanager
    def serial(self,host,timeout=30):
        folder=self.path.parent/(self.path.stem+'-locks');folder.mkdir(exist_ok=True,mode=0o700)
        lock=folder/digest(host)
        with lock.open('a') as f:
            os.chmod(lock,0o600);end=time.monotonic()+timeout
            while True:
                try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB);break
                except BlockingIOError:
                    if time.monotonic()>=end:raise ValueError('host_concurrency_deferred')
                    time.sleep(.05)
            try:yield
            finally:fcntl.flock(f,fcntl.LOCK_UN)

    def reserve(self,host,delay,clock=None):
        if not re.fullmatch('[a-z0-9.-]+',host) or not 2<=delay<=86400:raise ValueError('invalid_host_budget')
        instant=time.time() if clock is None else clock
        self.db.execute('BEGIN IMMEDIATE')
        try:
            row=self.db.execute('SELECT next_at,delay FROM budgets WHERE host=?',(host,)).fetchone()
            # Capacity one leaky/token bucket: reservations cannot burst after idle time.
            effective=max(delay,row[1]) if row else delay
            slot=max(instant,row[0]) if row else instant
            wait=slot-instant
            if wait<=60:
                self.db.execute('INSERT INTO budgets(host,next_at,delay) VALUES(?,?,?) ON CONFLICT(host) DO UPDATE SET next_at=excluded.next_at,delay=excluded.delay',
                                (host,slot+effective,effective))
            self.db.commit()
            return wait
        except BaseException:self.db.rollback();raise

    def observe(self,host,seconds,threshold):
        if seconds<0:return
        with self.db:
            row=self.db.execute('SELECT latency,delay FROM budgets WHERE host=?',(host,)).fetchone()
            if row:
                latency=.8*row[0]+.2*seconds
                delay=min(60,max(row[1],seconds*2)) if seconds>threshold else row[1]
                self.db.execute('UPDATE budgets SET latency=?,delay=? WHERE host=?',(latency,delay,host))
