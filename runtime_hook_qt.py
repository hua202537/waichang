import os
import sys
import importlib

if getattr(sys, 'frozen', False):
    _base = sys._MEIPASS
    _bin = os.path.join(_base, 'bin')
    _qt5_bin = os.path.join(_base, 'PyQt5', 'Qt5', 'bin')
    
    _path = [_base, _bin]
    if os.path.isdir(_qt5_bin):
        _path.append(_qt5_bin)
    
    os.environ['PATH'] = ';'.join(_path) + ';' + os.environ.get('PATH', '')
    os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = os.path.join(_bin, 'platforms')
    os.environ['QT_PLUGIN_PATH'] = _bin
    
    sys.path.insert(0, _base)
    
    # 强制设置 QT_API 环境变量
    os.environ['QT_API'] = 'pyqt5'
    
    # 清理模块缓存
    for mod in list(sys.modules.keys()):
        if mod.startswith('PyQt5') or mod.startswith('matplotlib.backends'):
            del sys.modules[mod]
    
    # 预先导入 PyQt5
    try:
        from PyQt5 import QtCore, QtGui, QtWidgets
        print(f"PyQt5 imported successfully: {QtCore.PYQT_VERSION_STR}")
    except Exception as e:
        print(f"PyQt5 import failed: {e}")
