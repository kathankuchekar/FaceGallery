"""Folder selection launched by the trusted desktop process."""
import json
import sys
import tkinter as tk
from tkinter import filedialog

if __name__ == "__main__":
    root = tk.Tk()
    root.withdraw()
    try:
        folder = filedialog.askdirectory(parent=root, mustexist=True, title=sys.argv[1])
        print(json.dumps(folder or None))
    finally:
        root.destroy()
