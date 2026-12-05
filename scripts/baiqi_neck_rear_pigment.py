"""Shared mask for the upper rear neck transition in Blender and baked albedo."""
import numpy as np


REAR_PIGMENT_STRENGTH = 'baiqi_rear_neck_pigment_strength'
REAR_PIGMENT_SRGB = (239, 194, 173)
REAR_PIGMENT_ATTRIBUTE = 'BaiQi rear neck pigment blend'


def smoothstep(value):
    value = np.clip(value, 0., 1.)
    return np.square(value) * (3. - 2. * value)


def rear_pigment_mask(azimuth, height):
    angle = smoothstep((.225 - np.abs(azimuth - .75)) / .080)
    return angle * smoothstep((height - .70) / .25)
