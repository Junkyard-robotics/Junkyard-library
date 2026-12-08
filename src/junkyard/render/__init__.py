"""``junkyard.render``: pictures and animations drawn from the motion document.

Every renderer reads the same ``motion.json`` (invariant J2):

* ``svg``   plates as SVG, still or animated, themed for light and dark;
* ``gltf``  a 3D model with the animation baked in;
* ``png``   a small raster thumbnail, drawn without any external library.

``tokens`` holds the one visual language shared with the website.
"""
