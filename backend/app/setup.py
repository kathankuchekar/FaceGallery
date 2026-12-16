"""Native first-run dialog. Stdout is the private startup protocol."""

import json
import os
import sys
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from .storage import Layout, MIN_FREE, MIB, free_bytes, initialize, restore, recommended_parent


def choose(install: Path, config: Path, default: Path):
    root = tk.Tk()
    root.withdraw()
    try:
        while (config / "bootstrap.json").exists():
            try:
                if (config/"storage-move.json").exists():
                    from .storage_move import apply_pending
                    try:
                        apply_pending(install,config)
                    except TimeoutError:
                        messagebox.showerror("Storage in use","Quit the running app from its tray menu first.",parent=root)
                        return None
                return restore(install, config)
            except (OSError, ValueError, KeyError, TypeError):
                if not messagebox.askretrycancel("Storage unavailable",
                        "Reconnect your selected storage drive and retry. Your catalogue selection is preserved.",
                        parent=root):
                    return None

        root.title("Face Photo Manager — Storage setup")
        frame = ttk.Frame(root, padding=18)
        frame.grid(sticky="nsew")
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text="Choose storage locations").grid(row=0, sticky="w")
        suggested = recommended_parent(install,config) or default
        parents = [suggested, suggested]
        labels = [tk.StringVar(), tk.StringVar()]
        result = None

        def refresh():
            layout = Layout.proposed(*parents)
            for label, path in zip(labels, (layout.data, layout.cache)):
                try:
                    space = f"{free_bytes(path) / MIB:,.0f} MiB free"
                except OSError:
                    space = "Drive unavailable"
                label.set(f"{path}\n{space}")

        def browse(index):
            folder = filedialog.askdirectory(parent=root, mustexist=True, title="Choose parent folder")
            if folder:
                parents[index] = Path(folder) / "Face Photo Manager"
                refresh()

        def save():
            nonlocal result
            try:
                result = initialize(Layout.proposed(*parents), install, config)
            except (OSError, ValueError, TimeoutError) as error:
                messagebox.showerror("Storage setup", str(error), parent=root)
                return
            root.quit()

        for index, title in enumerate(("Persistent catalogue data", "Image cache, Scratch and WebView2")):
            row = 1 + index * 3
            ttk.Label(frame, text=title).grid(row=row, sticky="w", pady=(14, 0))
            ttk.Label(frame, textvariable=labels[index], wraplength=460).grid(row=row+1, sticky="w")
            ttk.Button(frame, text="Browse…", command=lambda i=index: browse(i)).grid(row=row+1, column=1)
        buttons = ttk.Frame(frame)
        buttons.grid(row=8, columnspan=2, sticky="e", pady=(16, 0))
        ttk.Button(buttons, text="Cancel", command=root.quit).pack(side="left")
        ttk.Button(buttons, text="Use these locations", command=save).pack(side="left")
        root.protocol("WM_DELETE_WINDOW", root.quit)
        refresh()
        root.deiconify()
        root.mainloop()
        return result
    finally:
        root.destroy()


if __name__ == "__main__":
    install, config, default = map(Path, sys.argv[1:])
    if not (config/"bootstrap.json").exists() and os.name == "nt" and free_bytes(default) < MIN_FREE:
        import ctypes
        for letter in "DEFGHIJKLMNOPQRSTUVWXYZ":
            drive = Path(f"{letter}:/")
            if ctypes.windll.kernel32.GetDriveTypeW(str(drive)) == 3 and free_bytes(drive) >= MIN_FREE:
                default = drive / "Face Photo Manager"
                break
    selected = choose(install, config, default)
    print(json.dumps(selected.wire() if selected else None))
