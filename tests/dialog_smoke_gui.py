# -*- coding: utf-8 -*-
"""Verify the native dialog and its dimension-driven preview via guiTester."""

from pathlib import Path
import math
import sys
import traceback

root = Path.cwd()
sys.path.insert(0, str(root))
lines = []

try:
    from abaqusGui import getAFXApp
    from type3_builder_db import HEAD_LABELS, Type3BuilderForm
    from type3_builder_kernel import GUI_PRESET_PARAMS

    toolset = getAFXApp().getAFXMainWindow().getPluginToolset()
    form = Type3BuilderForm(toolset)
    dialog = form.getFirstDialog()
    dialog.show()
    assert form.length_by_neck and form.shoulder_by_thickness
    for head in HEAD_LABELS:
        dialog._applyHead(head)
        profile = dialog.refresh_preview()
        assert profile, dialog.error
        assert not dialog._preview_error_logged, 'live preview failed'
        assert math.isclose(profile['derived']['outerNeckStraight'],
                            GUI_PRESET_PARAMS['neckStraightLength'], abs_tol=1e-8)
        assert math.isclose(profile['derived']['shoulderThickness'],
                            GUI_PRESET_PARAMS['shoulderThickness'], abs_tol=1e-8)
        assert "'headType': %r" % head in form.getCommandString()
        lines.append('Preview OK: %s' % head)

    dialog.tabBook.setCurrent(1)
    dialog.length_mode.setCheck(True)
    dialog.shoulder_mode.setCheck(True)
    dialog.on_drive(None, None, None)
    dialog.fields['neckStraightLength'].setText('25')
    dialog.fields['shoulderThickness'].setText('30')
    assert form.doCustomChecks(), dialog.error
    command = form.getCommandString()
    assert "'neckStraightLength': 25.0" in command
    assert "'shoulderThickness': 30.0" in command
    assert "'modelDim': '3D'" in command
    assert "'overallLength':" not in command and "'neckFillet':" not in command
    lines.append('3D command uses the active length and shoulder dimensions')
    dialog.fields['sectorAngle'].setText('35')
    dialog.on_preset(None, None, None)
    restored = dialog.build_arguments()
    assert restored['neckStraightLength'] == GUI_PRESET_PARAMS['neckStraightLength']
    assert restored['shoulderThickness'] == GUI_PRESET_PARAMS['shoulderThickness']
    assert restored['sectorAngle'] == 35.0
    lines.append('Restore uses the common proportions and preserves the sector angle')
    lines.append('GUI CHECKS PASSED')
except Exception:
    lines.append(traceback.format_exc())
finally:
    (root / 'dialog_smoke_result.log').write_text('\n'.join(lines) + '\n', encoding='utf-8')

