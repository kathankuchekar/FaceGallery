"""Folder selection launched by the trusted desktop process."""
import json
import os
import threading
import sys
import tkinter as tk
from tkinter import filedialog

def watch_desktop():
    """The native dialog can remain open after the desktop exits on Windows."""
    if sys.platform != "win32":
        return
    import _winapi

    try:
        parent = _winapi.OpenProcess(_winapi.SYNCHRONIZE, False, os.getppid())
    except OSError:
        # The desktop already exited. This process owns no catalogue or files.
        raise SystemExit(1)

    def wait_for_exit():
        if _winapi.WaitForSingleObject(parent, _winapi.INFINITE) == _winapi.WAIT_OBJECT_0:
            os._exit(0)

    threading.Thread(target=wait_for_exit, daemon=True).start()


if __name__ == "__main__":
    watch_desktop()
    root = tk.Tk()
    root.withdraw()
    try:
        folder = filedialog.askdirectory(parent=root, mustexist=True, title=sys.argv[1])
        print(json.dumps(folder or None))
    finally:
        root.destroy()
