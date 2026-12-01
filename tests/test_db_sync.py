
# -*- coding: utf-8 -*-
"""Check that the UI defaults build the documented default geometry."""
import math
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(root))
import type3_builder_kernel as kernel
from type3_preview import field_defaults


def main():
    for head in kernel.HEAD_TYPES:
        defaults = field_defaults(head)
        readouts = {'overallLength', 'neckFillet'}
        inputs = {name: value for name, value in defaults.items() if name not in readouts}
        profile = kernel.generate_profile(dict(inputs, headType=head))
        design, actual = kernel.GUI_PRESET_PARAMS, profile['derived']
        assert defaults['barrelOuterDiameter'] == 373.0
        assert (defaults['neckInnerDiameter'], defaults['neckOuterDiameter']) == (44.0, 74.0)
        assert profile['params']['knuckleThickness'] == design['knuckleThickness']
        assert math.isclose(actual['outerNeckStraight'], design['neckStraightLength'], abs_tol=1e-8)
        assert math.isclose(actual['shoulderThickness'], design['shoulderThickness'], abs_tol=1e-8)
        for name in readouts:
            assert math.isclose(defaults[name], profile['params'][name], abs_tol=1e-8)
        assert not profile['warnings'], profile['warnings']
    dialog = (root / 'type3_builder_db.py').read_text(encoding='utf-8')
    assert 'in field_defaults().items()' in dialog
    assert "DEFAULT_PARAMS['headType']" in dialog
    assert "'modelDim', True, '2D'" in dialog
    assert "method='build_vessel'" in dialog
    assert "objectName='type3_builder_kernel'" in dialog
    print('DB SYNC OK')


if __name__ == '__main__':
    main()

