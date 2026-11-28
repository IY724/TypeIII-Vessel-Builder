# -*- coding: utf-8 -*-
# ============================================================================
#  Type-III Vessel Builder
#  created by IY,China University of Petroleum (East China)
#  禁止商用 / Non-commercial use only
#  禁止商用：本软件仅供学习与研究使用，未经作者书面许可不得用于任何商业用途。
#  Non-commercial use only. Unauthorized commercial use is prohibited.
# ============================================================================

"""Abaqus/CAE dialog for Type-III liner geometry and its dimensioned preview."""

import os
import tempfile
import textwrap
import traceback

from abaqusGui import *

from type3_builder_kernel import DEFAULT_PARAMS, GUI_PRESET_PARAMS, ProfileError, generate_profile
from type3_preview import field_defaults, render_preview


_THIS_DIR = os.path.dirname(os.path.abspath(__file__))
TYPE3_AUTHOR_CREDIT = '(created by IY, China University of Petroleum (East China))'
TYPE3_WINDOW_TITLE = 'Type-III Vessel Builder V1.2 ' + TYPE3_AUTHOR_CREDIT
MODEL_NAME = {'2D': 'TypeIII_Vessel_Axi', '3D': 'TypeIII_Vessel'}
HEAD_LABELS = {'semiellipsoidal': 'Ellipsoidal',
               'isotensoid': 'Isotensoid'}
FIELD_LABELS = {
    'barrelOuterDiameter': 'D  Barrel OD',
    'linerThickness': 't1  Wall',
    'barrelLength': 'l1  Barrel length',
    'overallLength': 'L  Overall',
    'neckStraightLength': 'Ln  Straight neck',
    'ellipRatio': 'k  Ellipsoid ratio',
    'alpha0Deg': 'a0  Angle (deg)',
    'knuckleThickness': 'tk  Dome wall',
    'knuckleLength': 'Lk  Knuckle length',
    'neckInnerDiameter': 'Di  Neck ID',
    'neckOuterDiameter': 'Do  Neck OD',
    'neckFillet': 'Rnf  Outer radius',
    'shoulderThickness': 'S  Axial shoulder',
    'poleFillet': 'Rp  End fillet',
    'boreFillet': 'Rb  Bore fillet',
    'sectorAngle': 'Sector angle (deg)',
}
FIELD_HELP = {
    'barrelOuterDiameter': '直筒段的外径。按设计外径填写。\n筒身内径 D − 2 × t1 须大于瓶口外径 Do。',
    'linerThickness': '直筒段的壁厚。填正值，且不大于主封头壁厚 tk。',
    'barrelLength': '两侧封头赤道之间的轴向距离，包含两端折边。\n每端须留出至少 Lk 再加 5 mm。',
    'overallLength': '两端瓶口端面之间的距离。\n指定总长时，取消勾选 Drive overall length with Ln。',
    'neckStraightLength': '外直颈的轴向净长，量取外肩圆角与端面圆角之间的直线段。\n'
                          '勾选 Drive overall length with Ln 后填写。',
    'ellipRatio': '径向半轴与轴向半轴之比。填 1 得到半球封头。\n同一筒径下，k 越大，封头越浅。',
    'alpha0Deg': '等张力封头的赤道缠绕角，仅等张力封头可填。\n若轨迹到不了极孔，减小角度或在接口允许时增大 Di。',
    'knuckleThickness': '主封头的法向壁厚。填写值至少等于筒身壁厚 t1。',
    'knuckleLength': '单端从封头赤道向筒身过渡的长度。壁厚从 tk 渐变到 t1。\n填写范围为 5 至 l1/2 − 5 mm。',
    'neckInnerDiameter': '瓶口直段的孔径，按接口孔径填写。\nDi 须为正且小于 Do。',
    'neckOuterDiameter': '瓶口外侧直段的外径。\nDo 须大于 Di，且小于直筒内径 D − 2 × t1。',
    'neckFillet': '外直颈与封头外轮廓之间的圆角半径，填正值。\n'
                  '指定外圆角时，取消勾选 Drive outer radius with shoulder S。',
    'shoulderThickness': '在半径 Do/2 处，从内表面量到外肩圆角与直颈切点的轴向厚度。\n'
                         '勾选 Drive outer radius with shoulder S 后填写。',
    'poleFillet': '瓶口端面两缘共用的圆角半径。\n填 0 保留折角，正值须小于 (Do − Di)/4。',
    'boreFillet': '孔壁与封头内表面相接处的圆角半径。\n填 0 保留折角，提示无法相切时减小半径。',
    'sectorAngle': '3D 实体的旋转角。填写大于 0 且不超过 360 的角度。\n填 360 建完整气瓶，较小角度生成扇区。',
}


def _gui_log(message):
    try:
        with open(os.path.join(_THIS_DIR, 'type3_gui_load.log'), 'a', encoding='utf-8') as stream:
            stream.write(message + '\n')
    except OSError:
        pass


class Type3BuilderForm(AFXForm):

    def __init__(self, owner):
        AFXForm.__init__(self, owner)
        self._dialog = None
        self.length_by_neck = True
        self.shoulder_by_thickness = True
        self.cmd = AFXGuiCommand(mode=self, method='build_vessel',
                                 objectName='type3_builder_kernel', registerQuery=False)
        self.kwModel = AFXStringKeyword(self.cmd, 'modelName', True, MODEL_NAME['2D'])
        self.kwDim = AFXStringKeyword(self.cmd, 'modelDim', True, '2D')
        self.kwHead = AFXStringKeyword(self.cmd, 'headType', True, DEFAULT_PARAMS['headType'])
        self.keywords = {name: AFXFloatKeyword(self.cmd, name, True, value)
                         for name, value in field_defaults().items()}

    def getFirstDialog(self):
        # Each activation has fresh native widgets. Keywords live on the form.
        self._dialog = Type3BuilderDialog(self)
        self._dialog.move(20, 30)
        return self._dialog

    def okToCancel(self):
        return False

    def deactivate(self):
        self._dialog = None
        AFXForm.deactivate(self)

    def doCustomChecks(self):
        if self._dialog.refresh_preview():
            return True
        showAFXErrorDialog(self._dialog, self._dialog.error)
        return False

    def getCommandString(self):
        # Use the exact same active fields as the preview. Disabled values
        # are derived readouts and must not become a second geometry constraint.
        arguments = self._dialog.build_arguments()
        return ('import type3_builder_kernel\n'
                'type3_builder_kernel.build_vessel(**%r)' % arguments)


class Type3BuilderDialog(AFXDataDialog):

    ID_SPACE = AFXMode.ID_LAST + 201
    ID_HEAD = AFXMode.ID_LAST + 202
    ID_LENGTH_MODE = AFXMode.ID_LAST + 205
    ID_SHOULDER_MODE = AFXMode.ID_LAST + 206
    ID_PRESET = AFXMode.ID_LAST + 207
    ID_FIELD_HELP = AFXMode.ID_LAST + 220
    COLUMN_SPACING = 12

    def __init__(self, form):
        AFXDataDialog.__init__(self, form, TYPE3_WINDOW_TITLE,
                               self.OK | self.APPLY | self.CANCEL,
                               DIALOG_ACTIONS_SEPARATOR | DECOR_RESIZE)
        self.form = form
        self.fields = {}
        self._help_fields = {}
        self.head_buttons = {}
        self._preview_icon = None
        self._preview_path = os.path.join(tempfile.gettempdir(), 'type3_preview_%d.png' % os.getpid())
        self._last_snapshot = None
        self._profile = None
        self._preview_error_logged = False
        self._preview_key = None
        self.error = ''
        self._initializing = True

        self.columns = FXHorizontalFrame(p=self, opts=LAYOUT_FILL_X | LAYOUT_FILL_Y,
                                         pl=0, pr=0, hs=self.COLUMN_SPACING)
        self.input_scroll = FXScrollWindow(p=self.columns,
                                           opts=LAYOUT_FIX_WIDTH | LAYOUT_FILL_Y | SCROLLERS_NORMAL)
        left = FXVerticalFrame(p=self.input_scroll, opts=LAYOUT_TOP | LAYOUT_FILL_X)
        self.preview = FXLabel(p=self.columns, text='', opts=LAYOUT_FILL_X | LAYOUT_FILL_Y,
                               pl=0, pr=0, pt=0, pb=0)
        self.preview.setBackColor(FXRGB(255, 255, 255))

        self.tabBook = FXTabBook(p=left, tgt=self, sel=self.ID_SPACE, opts=LAYOUT_FILL_X)
        FXTabItem(p=self.tabBook, text='2D Axisymmetric')
        FXHorizontalFrame(p=self.tabBook, opts=LAYOUT_FILL_X)
        FXTabItem(p=self.tabBook, text='3D Solid')
        tab3d = FXHorizontalFrame(p=self.tabBook, opts=LAYOUT_FILL_X)
        self._row(tab3d, 'sectorAngle')
        self.tabBook.setCurrent(1 if form.kwDim.getValue() == '3D' else 0)

        self.status = FXLabel(p=left, text='', opts=JUSTIFY_LEFT | LAYOUT_FILL_X)
        self.status.hide()

        head = self._group(left, 'Head type')
        choices = FXHorizontalFrame(p=head, opts=LAYOUT_FILL_X)
        for offset, (name, title) in enumerate(HEAD_LABELS.items()):
            item_id = self.ID_HEAD + offset
            self.head_buttons[name] = FXRadioButton(p=choices, text=title, tgt=self, sel=item_id)
            FXMAPFUNC(self, SEL_COMMAND, item_id, getattr(Type3BuilderDialog, 'on_' + name))
        self.head_fields = FXSwitcher(p=head, opts=LAYOUT_FILL_X, pl=0, pr=0, pt=0, pb=0)
        self._row(self.head_fields, 'ellipRatio')
        self._row(self.head_fields, 'alpha0Deg')
        FXButton(p=head, text='Restore geometry preset', tgt=self, sel=self.ID_PRESET,
                 opts=BUTTON_NORMAL | LAYOUT_LEFT)

        barrel = self._group(left, 'Barrel and length (mm)')
        self._row(barrel, 'barrelOuterDiameter', 'linerThickness')
        self._row(barrel, 'barrelLength')
        self.length_mode = FXCheckButton(p=barrel, text='Drive overall length with Ln',
                                         tgt=self, sel=self.ID_LENGTH_MODE)
        self.length_mode.setCheck(form.length_by_neck)
        self._row(barrel, 'overallLength', 'neckStraightLength')

        dome = self._group(left, 'Dome and knuckle (mm)')
        self._row(dome, 'knuckleThickness', 'knuckleLength')

        neck = self._group(left, 'Neck and shoulder (mm)')
        self._row(neck, 'neckInnerDiameter', 'neckOuterDiameter')
        self.shoulder_mode = FXCheckButton(p=neck, text='Drive outer radius with shoulder S',
                                           tgt=self, sel=self.ID_SHOULDER_MODE)
        self.shoulder_mode.setCheck(form.shoulder_by_thickness)
        self._row(neck, 'neckFillet', 'shoulderThickness')
        self._row(neck, 'poleFillet', 'boreFillet')

        FXMAPFUNC(self, SEL_COMMAND, self.ID_SPACE, Type3BuilderDialog.on_space)
        FXMAPFUNC(self, SEL_COMMAND, self.ID_LENGTH_MODE, Type3BuilderDialog.on_drive)
        FXMAPFUNC(self, SEL_COMMAND, self.ID_SHOULDER_MODE, Type3BuilderDialog.on_drive)
        FXMAPFUNC(self, SEL_COMMAND, self.ID_PRESET, Type3BuilderDialog.on_preset)
        self._sync_controls()
        app = getAFXApp()
        width_limit = app.getAFXMainWindow().getWidth()
        height_limit = app.getAFXMainWindow().getHeight()
        if hasattr(app, 'getRootWindow'):
            screen = app.getRootWindow()
            width_limit = max(width_limit, screen.getWidth())
            height_limit = max(height_limit, screen.getHeight())
        width = min(max(1130, 2 * left.getDefaultWidth() + 54), max(450, width_limit - 48))
        height = min(max(630, left.getDefaultHeight() + 93), max(330, height_limit - 102))
        self.input_scroll.setWidth((width - self.COLUMN_SPACING - 24) // 2)
        self.resize(width, height)
        self._initializing = False
        self.refresh_preview()
        _gui_log('V1.2 dialog %s x %s' % (width, height))

    @staticmethod
    def _group(parent, label):
        return FXGroupBox(p=parent, text=label, opts=FRAME_GROOVE | LAYOUT_FILL_X)

    def _row(self, parent, *names):
        row = FXHorizontalFrame(p=parent, opts=LAYOUT_FILL_X)
        for name in names:
            cell = FXHorizontalFrame(p=row, opts=LAYOUT_FILL_X, pl=0, pr=0, pt=0, pb=0, hs=4)
            keyword = self.form.keywords[name]
            field = AFXTextField(p=cell, ncols=8, labelText=FIELD_LABELS[name],
                                 tgt=keyword, sel=0, opts=JUSTIFY_LEFT | LAYOUT_FILL_X)
            field.setText(format(keyword.getValue(), '.8g'))
            self.fields[name] = field
            selector = self.ID_FIELD_HELP + len(self._help_fields)
            self._help_fields[selector] = name
            FXButton(p=cell, text='?', tgt=self, sel=selector, w=22, pl=0, pr=0,
                     opts=BUTTON_NORMAL | LAYOUT_CENTER_Y | LAYOUT_FIX_WIDTH)
            FXMAPFUNC(self, SEL_COMMAND, selector, Type3BuilderDialog.on_field_help)

    def on_field_help(self, sender, selector, ptr):
        name = self._help_fields[SELID(selector)]
        value = field_defaults(self.form.kwHead.getValue())[name]
        unit = {'ellipRatio': '', 'alpha0Deg': '°', 'sectorAngle': '°'}.get(name, ' mm')
        message = '%s\n\n%s\n\nV1.2 预置值  %.6g%s' % (
            FIELD_LABELS[name], FIELD_HELP[name], value, unit)
        showAFXInformationDialog(self, message)
        return 1

    def _set_field(self, name, value):
        self.form.keywords[name].setValue(value)
        self.fields[name].setText(format(value, '.8g'))

    def _sync_controls(self):
        head = self.form.kwHead.getValue()
        for name, button in self.head_buttons.items():
            button.setCheck(name == head)
        self.head_fields.setCurrent(1 if head == 'isotensoid' else 0)
        controls = {
            'ellipRatio': head == 'semiellipsoidal',
            'alpha0Deg': head == 'isotensoid',
            'overallLength': not self.form.length_by_neck,
            'neckStraightLength': self.form.length_by_neck,
            'neckFillet': not self.form.shoulder_by_thickness,
            'shoulderThickness': self.form.shoulder_by_thickness,
        }
        for name, editable in controls.items():
            field = self.fields[name]
            if editable:
                field.enable()
            else:
                field.disable()

    def on_space(self, sender, selector, ptr):
        self.refresh_preview()
        return 1

    def on_drive(self, sender, selector, ptr):
        self.form.length_by_neck = bool(self.length_mode.getCheck())
        self.form.shoulder_by_thickness = bool(self.shoulder_mode.getCheck())
        self._sync_controls()
        self.refresh_preview()
        return 1

    def on_preset(self, sender, selector, ptr):
        self.length_mode.setCheck(True)
        self.shoulder_mode.setCheck(True)
        for name, value in field_defaults(self.form.kwHead.getValue()).items():
            if name != 'sectorAngle':
                self._set_field(name, value)
        return self.on_drive(sender, selector, ptr)

    def on_semiellipsoidal(self, sender, selector, ptr):
        return self._applyHead('semiellipsoidal')

    def on_isotensoid(self, sender, selector, ptr):
        return self._applyHead('isotensoid')

    def _applyHead(self, head):
        self.form.kwHead.setValue(head)
        self._sync_controls()
        self.refresh_preview()
        return 1

    def _snapshot(self):
        dim = '3D' if self.tabBook.getCurrent() == 1 else '2D'
        self.form.kwDim.setValue(dim)
        self.form.kwModel.setValue(MODEL_NAME[dim])
        head = self.form.kwHead.getValue()
        inactive = {
            'overallLength' if self.form.length_by_neck else 'neckStraightLength',
            'neckFillet' if self.form.shoulder_by_thickness else 'shoulderThickness',
        }
        if head != 'semiellipsoidal':
            inactive.add('ellipRatio')
        if head != 'isotensoid':
            inactive.add('alpha0Deg')
        if dim == '2D':
            inactive.add('sectorAngle')
        return dim, head, tuple((name, field.getText().strip())
                                for name, field in self.fields.items() if name not in inactive)

    @staticmethod
    def _active_values(snapshot):
        _, head, values = snapshot
        fields = {'headType': head}
        for name, text in values:
            try:
                fields[name] = float(text)
            except ValueError:
                raise ProfileError('%s requires a number.' % FIELD_LABELS[name])
        return fields

    def build_arguments(self):
        snapshot = self._snapshot()
        arguments = self._active_values(snapshot)
        arguments.update(modelDim=snapshot[0], modelName=MODEL_NAME[snapshot[0]])
        return arguments

    def processUpdates(self):
        if getattr(self, '_initializing', True):
            return
        self.refresh_preview()

        left_width = (self.columns.getWidth() - self.COLUMN_SPACING) // 2
        if left_width < 1:
            return
        if self.input_scroll.getWidth() != left_width:
            self.input_scroll.setWidth(left_width)
            self.columns.recalc()
            return
        width = min(self.preview.getWidth(), 1600)
        height = min(self.preview.getHeight(), 1400)
        if min(width, height) >= 32:
            self._render_preview(width, height)

    def refresh_preview(self):
        snapshot = self._snapshot()
        if snapshot == self._last_snapshot:
            return self._profile
        self._last_snapshot = snapshot
        try:
            self._profile = generate_profile(self._active_values(snapshot))
        except ProfileError as exc:
            self._profile = None
            self.error = str(exc)
            self._set_status(self.error + ' Showing head preset for reference.')
            return None

        self.error = ''
        p, d = self._profile['params'], self._profile['derived']
        self._set_field('overallLength' if self.form.length_by_neck else 'neckStraightLength',
                        p['overallLength'] if self.form.length_by_neck else d['outerNeckStraight'])
        self._set_field('neckFillet' if self.form.shoulder_by_thickness else 'shoulderThickness',
                        p['neckFillet'] if self.form.shoulder_by_thickness else d['shoulderThickness'])
        warnings = self._profile['warnings']
        self._set_status(warnings[0] if warnings else '')
        return self._profile

    def _set_status(self, message):
        self.status.setText('\n'.join(textwrap.wrap(message, 47)))
        if message:
            self.status.show()
        else:
            self.status.hide()

    def _render_preview(self, width, height):
        key = (self._last_snapshot, width, height)
        if key == self._preview_key:
            return
        head = self._last_snapshot[1]
        try:
            profile = self._profile or generate_profile(dict(GUI_PRESET_PARAMS, headType=head))
            render_preview(profile, self._preview_path, width, height)
            self._show_icon(self._preview_path, width, height)
        except Exception:
            if not self._preview_error_logged:
                _gui_log('Live preview fallback:\n' + traceback.format_exc())
                self._preview_error_logged = True
            path = os.path.join(_THIS_DIR, 'type3_schematic_%s.png' % head)
            self._show_icon(path, width, height)
            self._set_status(self.error or 'Showing head preset for reference.')
        self._preview_key = key

    def _show_icon(self, path, width, height):
        icon = afxCreateIcon(path)
        if not icon:
            raise IOError('Cannot load preview %s' % path)
        scale = min(1.0, width / icon.getWidth(), height / icon.getHeight())
        if scale < 1.0:
            icon.scale(max(1, int(icon.getWidth() * scale)), max(1, int(icon.getHeight() * scale)))
        icon.create()
        self.preview.setIcon(icon)
        self._preview_icon = icon
        self.preview.update()

