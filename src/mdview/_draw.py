"""Diagram drawing, run in worker processes.

resvg-py holds Python's global lock while it draws, and drawing is most of
a diagram's cost, so threads can't overlap it; processes can. This module
imports nothing but resvg, to keep the workers light.
"""


def draw(svg, zoom, font_dir):
    import resvg_py
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, zoom=zoom, font_dirs=[font_dir],
                                       font_family="Inter", sans_serif_family="Inter"))


def ready():
    """Load the rasterizer in a worker ahead of the first uncached diagram."""
    import resvg_py
