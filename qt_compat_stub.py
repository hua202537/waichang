"""
Qt binding stub for PyInstaller - forces PyQt5
"""
import os
os.environ['QT_QPA_PLATFORM'] = 'offscreen'

try:
    from PyQt5 import QtCore, QtGui, QtWidgets
    QT_API = 'PyQt5'
except ImportError:
    QT_API = None
    QtCore = None
    QtGui = None
    QtWidgets = None

def _setDevicePixelRatioF(obj):
    try:
        return obj.devicePixelRatioF() or 1
    except (AttributeError, TypeError):
        return 1
