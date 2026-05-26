import os
import sys
import shutil

def get_bundled_dir():
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        return sys._MEIPASS
    else:
        return os.path.dirname(os.path.abspath(__file__))

def get_writable_dir():
    if getattr(sys, 'frozen', False):
        return os.path.dirname(sys.executable)
    else:
        return os.path.dirname(os.path.abspath(__file__))

BUNDLED_DIR = get_bundled_dir()
WRITABLE_DIR = get_writable_dir()

def ensure_config_in_writable_dir(filename):
    bundled_path = os.path.join(BUNDLED_DIR, filename)
    writable_path = os.path.join(WRITABLE_DIR, filename)
    if os.path.exists(bundled_path) and not os.path.exists(writable_path):
        shutil.copy2(bundled_path, writable_path)
    return writable_path

def ensure_dir_in_writable_dir(dirname):
    bundled_path = os.path.join(BUNDLED_DIR, dirname)
    writable_path = os.path.join(WRITABLE_DIR, dirname)
    if os.path.exists(bundled_path) and not os.path.exists(writable_path):
        shutil.copytree(bundled_path, writable_path)
    return writable_path

CONFIG_FILES = [
    'jammers_config.json',
    'targeting_strategies.json',
    'jamming_strategies.json',
    'input.json',
]

def initialize_writable_environment():
    for f in CONFIG_FILES:
        ensure_config_in_writable_dir(f)
    ensure_dir_in_writable_dir('strategy_encapsulations')