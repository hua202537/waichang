import sys
import os

if getattr(sys, 'frozen', False):
    if hasattr(sys, '_MEIPASS'):
        app_dir = sys._MEIPASS
        os.chdir(app_dir)
        sys.path.insert(0, app_dir)
