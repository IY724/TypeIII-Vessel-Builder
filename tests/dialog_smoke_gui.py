# -*- coding: utf-8 -*-
"""Verify the native dialog and its dimension-driven preview via guiTester."""

from pathlib import Path
import math
import sys
import traceback
from hashlib import sha256

root = Path.cwd()
sys.path.insert(0, str(root))
lines = []
app = None
form = None


def settle(dialog):
    # Dispatch native layout and update events before reading widget sizes.
    for _ in range(4):
        app.forceRefresh()
        app.runWhileEvents()
    assert abs(dialog.input_scroll.getWidth() - dialog.preview.getWidth()) <= 1, (
        dialog.input_scroll.getWidth(), dialog.preview.getWidth())
    assert dialog._preview_key and dialog._preview_key[0] == dialog._snapshot()
    width, height = dialog._preview_key[1:]
    assert (width, height) == (dialog.preview.getWidth(), dialog.preview.getHeight())
    assert dialog._preview_icon and (dialog._preview_icon.getWidth(),
                                     dialog._preview_icon.getHeight()) == (width, height)
    return width, height


def check_field_help(dialog):
    from abaqusGui import MKUINT, SEL_COMMAND
    import type3_builder_db as gui
    from type3_builder_kernel import DEFAULT_PARAMS, GUI_PRESET_PARAMS

    shown = {}
    original = gui.showAFXInformationDialog
    before = dialog.build_arguments()
    try:
        for name, field in dialog.fields.items():
            received = []
            gui.showAFXInformationDialog = lambda owner, text: received.append((owner, text))
            button = field.getNext()
            selector = button.getSelector()
            assert dialog._help_fields.get(selector) == name, (name, selector, button.getClassName())
            assert dialog.handle(button, MKUINT(selector, SEL_COMMAND), None) == 1
            assert len(received) == 1 and received[0][0] is dialog
            text = received[0][1]
            assert text.startswith(gui.FIELD_LABELS[name] + '\n\n')
            assert 'V1.0 预置值' in text
            shown[name] = text
    finally:
        gui.showAFXInformationDialog = original
    assert dialog.build_arguments() == before
    assert len(shown) == 16
    assert 'Drive overall length with Ln' in shown['overallLength']
    assert shown['neckStraightLength'].endswith('%.6g mm' % GUI_PRESET_PARAMS['neckStraightLength'])
    assert shown['sectorAngle'].endswith('%.6g°' % DEFAULT_PARAMS['sectorAngle'])
    assert 'Do/2' in shown['shoulderThickness']
    assert '填 1 得到半球封头' in shown['ellipRatio']


def select_head(dialog, head):
    from abaqusGui import MKUINT, SEL_COMMAND

    button = dialog.head_buttons[head]
    assert dialog.handle(button, MKUINT(button.getSelector(), SEL_COMMAND), None) == 1
    settle(dialog)


try:
    from abaqusGui import getAFXApp
    from type3_builder_db import HEAD_LABELS, Type3BuilderForm
    from type3_builder_kernel import DEFAULT_PARAMS, GUI_PRESET_PARAMS, generate_profile

    app = getAFXApp()
    toolset = app.getAFXMainWindow().getPluginToolset()
    form = Type3BuilderForm(toolset)
    form.activate()
    dialog = form._dialog
    assert dialog is not None
    settle(dialog)
    assert form.length_by_neck and form.shoulder_by_thickness
    assert not hasattr(dialog, 'readout')
    assert tuple(dialog.head_buttons) == ('semiellipsoidal', 'isotensoid')
    assert dialog.head_fields.getCurrent() == 0
    assert dialog.build_arguments()['ellipRatio'] == DEFAULT_PARAMS['ellipRatio']
    for index, head in enumerate(HEAD_LABELS):
        select_head(dialog, head)
        assert dialog.head_fields.getCurrent() == index
        assert dialog.head_fields.getFirst().shown() == (index == 0)
        assert dialog.head_fields.getLast().shown() == (index == 1)
        arguments = dialog.build_arguments()
        assert ('ellipRatio' in arguments) == (head == 'semiellipsoidal')
        assert ('alpha0Deg' in arguments) == (head == 'isotensoid')
        profile = dialog.refresh_preview()
        assert profile, dialog.error
        assert not dialog._preview_error_logged, 'live preview failed'
        assert math.isclose(profile['derived']['outerNeckStraight'],
                            GUI_PRESET_PARAMS['neckStraightLength'], abs_tol=1e-8)
        assert math.isclose(profile['derived']['shoulderThickness'],
                            GUI_PRESET_PARAMS['shoulderThickness'], abs_tol=1e-8)
        assert "'headType': %r" % head in form.getCommandString()
        lines.append('Preview OK: %s' % head)

    select_head(dialog, 'semiellipsoidal')
    dialog._set_field('ellipRatio', 1.0)
    settle(dialog)
    reference = generate_profile(dict(GUI_PRESET_PARAMS, headType='hemispherical'))
    assert dialog._profile['segments'] == reference['segments']
    select_head(dialog, 'isotensoid')
    select_head(dialog, 'semiellipsoidal')
    assert dialog.build_arguments()['ellipRatio'] == 1.0
    lines.append('k=1 matches the legacy hemisphere. Switching heads preserves k.')

    dialog.tabBook.setCurrent(1)
    check_field_help(dialog)
    lines.append('All 16 native help commands open field-specific information')
    dialog.length_mode.setCheck(True)
    dialog.shoulder_mode.setCheck(True)
    dialog.on_drive(None, None, None)
    initial_area = settle(dialog)
    preview_file = Path(dialog._preview_path)
    initial_image = sha256(preview_file.read_bytes()).digest()
    dialog._set_field('neckStraightLength', 25.0)
    dialog._set_field('shoulderThickness', 30.0)
    assert settle(dialog) == initial_area
    assert dialog._profile['designInputs']['neckStraightLength'] == 25.0
    assert sha256(preview_file.read_bytes()).digest() != initial_image
    assert form.doCustomChecks(), dialog.error
    command = form.getCommandString()
    assert "'neckStraightLength': 25.0" in command
    assert "'shoulderThickness': 30.0" in command
    assert "'modelDim': '3D'" in command
    assert "'overallLength':" not in command and "'neckFillet':" not in command
    lines.append('3D command uses the active length and shoulder dimensions')
    dialog._set_field('sectorAngle', 35.0)
    dialog.on_preset(None, None, None)
    restored = dialog.build_arguments()
    assert restored['neckStraightLength'] == GUI_PRESET_PARAMS['neckStraightLength']
    assert restored['shoulderThickness'] == GUI_PRESET_PARAMS['shoulderThickness']
    assert restored['ellipRatio'] == DEFAULT_PARAMS['ellipRatio']
    assert restored['sectorAngle'] == 35.0
    lines.append('Restore uses the common proportions and preserves the sector angle')

    dialog.resize(990, 690)
    expanded = settle(dialog)
    dialog.resize(760, 510)
    smaller = settle(dialog)
    assert expanded[0] > smaller[0] and expanded[1] > smaller[1], (expanded, smaller)
    lines.append('Two equal-width columns. Preview follows resize: %s -> %s' %
                 (expanded, smaller))

    dialog._set_field('neckInnerDiameter', 100.0)
    settle(dialog)
    assert dialog.error and dialog._profile is None
    assert dialog.status.getParent() != dialog.preview.getParent()
    dialog._set_field('neckInnerDiameter', 44.0)
    settle(dialog)
    assert dialog._profile and not dialog.error
    lines.append('Invalid geometry shows a diagnostic in the input column and recovers')
    lines.append('GUI CHECKS PASSED')
except Exception:
    lines.append(traceback.format_exc())
finally:
    (root / 'dialog_smoke_result.log').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    if form is not None and form._dialog is not None:
        form.deactivate()
    if app is not None and '--finish' in sys.argv:
        app.stop(0)

