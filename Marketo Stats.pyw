"""Double-click this file (Windows) to open the Marketo Stats app.

No terminal or Git Bash needed. Requires Python 3.9+ from python.org
(the standard installer includes Tkinter, which this app uses).
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from marketo_stats.gui import main

if __name__ == "__main__":
    raise SystemExit(main())
