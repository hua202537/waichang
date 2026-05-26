import os
import sys

# 在导入任何内容之前强制设置环境变量
os.environ['MPLBACKEND'] = 'Agg'
os.environ['QT_QPA_PLATFORM'] = 'offscreen'
os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = ''

# 强制 matplotlib 使用 Agg
import matplotlib
matplotlib.use('Agg')

# 修改 PyQt5 导入来绕过 Qt 绑定检查
import sys
original_import = __builtins__.__import__

def custom_import(name, *args, **kwargs):
    if 'matplotlib' in name or 'PyQt5' in name:
        # 确保环境变量在导入前设置
        return original_import(name, *args, **kwargs)
    return original_import(name, *args, **kwargs)

__builtins__.__import__ = custom_import
