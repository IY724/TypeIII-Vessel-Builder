# -*- coding: utf-8 -*-
"""Regenerate the three reference images from the CAE preview renderer."""
from pathlib import Path

from type3_builder_kernel import GUI_PRESET_PARAMS, HEAD_TYPES, generate_profile
from type3_preview import render_preview


if __name__ == '__main__':
    directory = Path(__file__).resolve().parent
    for head in HEAD_TYPES:
        profile = generate_profile(dict(GUI_PRESET_PARAMS, headType=head))
        path = directory / ('type3_schematic_%s.png' % head)
        render_preview(profile, path)
        print(path.name)
