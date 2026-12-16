"""One native change notification per registered root, with periodic reconciliation."""
import ctypes
import os
from pathlib import Path
from time import monotonic

from .catalogue import identity


def on_battery():
    if os.name != "nt":
        return False
    status = (ctypes.c_ubyte * 12)()
    return bool(ctypes.windll.kernel32.GetSystemPowerStatus(status) and status[0] == 0)


class Monitor:
    def __init__(self):
        self.handles = {}
        self.due = {}
        self.online = {}
        self.next_check = monotonic()+900
        if os.name == "nt":
            kernel = ctypes.windll.kernel32
            self.watch = kernel.FindFirstChangeNotificationW
            self.watch.argtypes = [ctypes.c_wchar_p,ctypes.c_int,ctypes.c_uint]
            self.watch.restype = ctypes.c_void_p
            self.again = kernel.FindNextChangeNotification
            self.again.argtypes = [ctypes.c_void_p]
            self.wait = kernel.WaitForSingleObject
            self.wait.argtypes = [ctypes.c_void_p,ctypes.c_uint]
            self.release = kernel.FindCloseChangeNotification
            self.release.argtypes = [ctypes.c_void_p]

    def drop(self,source):
        if source in self.handles:
            self.release(self.handles.pop(source))

    def close(self):
        for source in list(self.handles):
            self.drop(source)
        self.due.clear()
        self.online.clear()

    def poll(self,rows,excluded=()):
        now = monotonic()
        periodic = now >= self.next_check
        if periodic:
            self.next_check = now+900
        for source in set(self.online)-{r["id"] for r in rows}:
            self.drop(source)
            self.online.pop(source)
            self.due.pop(source,None)
        for row in rows:
            source = row["id"]
            path = Path(row["path"])
            try:
                online = path.resolve(strict=True)==path and identity(path.stat())==row["identity"]
            except (OSError, RuntimeError):
                online = False
            state = (row["path"],online)
            if state != self.online.get(source,state):
                self.drop(source)
                self.due[source] = now+2
            self.online[source] = state
            if not online:
                if row["status"]!="offline":
                    self.due.setdefault(source,now)
                continue
            if periodic or row["status"]=="offline":
                self.due.setdefault(source,now)
            # A recursive watch on our own database would trigger scans on every commit.
            if any(p.is_relative_to(path) for p in excluded):
                self.drop(source)
                self.due.setdefault(source,now+60)
                continue
            if os.name=="nt":
                if source not in self.handles:
                    handle = self.watch(str(path),row["recursive"],0x1|0x2|0x8|0x10)
                    if handle and handle != ctypes.c_void_p(-1).value:
                        self.handles[source] = handle
                if source in self.handles:
                    handle = self.handles[source]
                    result = self.wait(handle,0)
                    if result == 0:
                        self.due[source] = now+3
                    if (result==0 and not self.again(handle)) or result not in (0,258):
                        self.drop(source)
            if source not in self.handles:
                self.due.setdefault(source,now+60)
        return {s for s,t in self.due.items() if t<=now}
