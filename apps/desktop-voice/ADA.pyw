"""Double-click on Windows for the ADA owner window. No credentials are embedded."""

import sys
from tkinter import messagebox

from window import main

if __name__ == "__main__":
    sys.argv.append("--local-tailnet")
    try:
        main()
    except Exception:
        messagebox.showerror("ADA", "Could not start the protected desktop window. Check the interactive Windows session.")
