# -*- coding: utf-8 -*-
# ============================================================================
#  Type-III Vessel Builder
#  created by IY,China University of Petroleum (East China)
#  禁止商用 / Non-commercial use only
#  禁止商用：本软件仅供学习与研究使用，未经作者书面许可不得用于任何商业用途。
#  Non-commercial use only. Unauthorized commercial use is prohibited.
# ============================================================================

r"""Type-III Vessel Builder — 插件注册（Type-IV 插件同款骨架 + 载入日志）。

本文件任何异常都不会拖垮其他插件的加载，原因写入本目录 type3_load.log。
"""
from abaqusGui import *
from abaqusConstants import ALL
import os
import sys
import traceback

thisPath = os.path.realpath(os.path.abspath(__file__))
thisDir = os.path.dirname(thisPath)
if thisDir not in sys.path:
    sys.path.insert(0, thisDir)

LOG_PATH = os.path.join(thisDir, 'type3_load.log')


def _log(msg):
    try:
        with open(LOG_PATH, 'a', encoding='utf-8') as f:
            f.write(str(msg) + chr(10))
    except Exception:
        pass


try:
    import type3_builder_db
    toolset = getAFXApp().getAFXMainWindow().getPluginToolset()
    _form = type3_builder_db.Type3BuilderForm(toolset)
    # created by IY,China University of Petroleum (East China)
    toolset.registerGuiMenuButton(
        buttonText='Type-III Vessel Builder',
        object=_form,
        messageId=AFXMode.ID_ACTIVATE,
        icon=None,
        kernelInitString='import type3_builder_kernel',
        applicableModules=ALL,
        version='1.0',
        author='IY, China University of Petroleum (East China)',
        description='Parameterized Type-III vessel geometry: 2D axisymmetric '
                    '(default) or 3D solid with custom sector angle; integral '
                    'metal body (liner + boss unified), ellipsoidal and isotensoid heads, '
                    'knuckle gradient thickness, length and shoulder control, live dimensioned preview.',
        helpUrl='N/A')
    _log('registered OK (V1.0)')
except Exception:
    _log('REGISTER FAILED:' + chr(10) + traceback.format_exc())
