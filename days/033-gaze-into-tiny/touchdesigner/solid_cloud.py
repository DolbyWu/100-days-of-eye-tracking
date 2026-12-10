"""Depth-aware point cloud composite over the local Mac camera."""

import cv2
import numpy as np


_OCCLUSION = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
_SILHOUETTE = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (13, 13))
_FACE_MARGIN = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))


def _cloud_pixels(xy, depth, width, height, origin):
    points = np.rint(np.asarray(xy) - origin).astype(np.int32)
    x, y = points.T
    inside = (x >= 0) & (x < width) & (y >= 0) & (y < height) & np.isfinite(depth)
    grid = np.full((height, width), -1000, np.float32)
    indices = (x[inside] + y[inside] * width).astype(np.intp)
    values = np.asarray(depth, np.float32)[inside]
    np.maximum.at(grid.ravel(), indices, values)
    return inside, indices, values, grid


def _cloud_light(normals, axes):
    camera, right, up = axes
    view = np.clip(np.einsum("ij,j->i", normals, camera), -1., 1.)
    key = .62 * camera - .47 * right + .64 * up
    diffuse = np.clip(np.einsum("ij,j->i", normals, key), 0., 1.)
    rim = (1 - np.abs(view)) ** 2.1
    return view, diffuse, rim


def _solid_shape(depth):
    seeds = (depth > -999).astype(np.uint8) * 255
    coverage = cv2.dilate(seeds, _OCCLUSION)
    coverage = cv2.morphologyEx(coverage, cv2.MORPH_CLOSE, _SILHOUETTE)
    contours, _ = cv2.findContours(coverage, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    mask = np.zeros_like(seeds)
    if contours:
        cv2.drawContours(mask, [max(contours, key=cv2.contourArea)], 0, 255, -1)
    return cv2.GaussianBlur(mask, (5, 5), .89)


def _solid_shell(depth, indices, z, normals, axes):
    height, width = depth.shape
    nearer = cv2.dilate(depth, _OCCLUSION).ravel()[indices]
    view, diffuse, rim = _cloud_light(normals, axes)
    visible = np.exp(-15. * np.maximum(nearer - z, 0))
    visible *= np.clip(.7 + .35 * view, .26, 1.)
    samples = np.column_stack((visible, visible * diffuse, visible * rim))
    lighting = np.zeros((height, width, 3), np.float32)
    np.add.at(lighting.reshape(-1, 3), indices, samples)
    light = cv2.GaussianBlur(lighting, (19, 19), 4.3)
    weight = light[..., 0]
    diffuse_field = (light[..., 1] + .003) / (weight + .035)
    rim_field = light[..., 2] / (weight + .043)
    graphite = (
        np.array([4, 8, 14], np.float32)
        + diffuse_field[..., None] * np.array([19, 33, 47], np.float32)
        + rim_field[..., None] * np.array([7, 20, 33], np.float32)
    )
    grains = np.zeros((height, width), np.float32)
    grain = visible * (10. + 29. * diffuse + 52. * rim)
    np.maximum.at(grains.ravel(), indices, grain)
    grain_overlay = grains[..., None] * np.array([.41, .78, 1.], np.float32)
    return np.clip(graphite + grain_overlay, 0, 255).astype(np.uint8)


def _solid_cortex(xy, depth, normals, colors, axes, width, height, origin, mode):
    inside, indices, z, source_depth = _cloud_pixels(xy, depth, width, height, origin)
    colors = np.asarray(colors, np.float32)[inside]
    if not len(indices):
        return np.zeros((height, width, 3), np.uint8)
    nearer = cv2.dilate(source_depth, _OCCLUSION).ravel()[indices]
    view, diffuse, rim = _cloud_light(np.asarray(normals)[inside], axes)
    visible = np.exp(-13. * np.maximum(nearer - z, 0))
    visible *= np.clip(.53 + .53 * view, .13, 1.)
    if mode == "mri":
        anatomy = np.array([23, 38, 55], np.float32)
        emission = colors * .51
    elif mode == "ieeg":
        anatomy = np.array([42, 32, 67], np.float32)
        emission = colors * .63
    else:
        anatomy = np.array([27, 104, 158], np.float32)
        emission = colors * (1.06 if mode == "tiny" else .86)
    lighting = .23 + .68 * diffuse + .44 * rim
    energy = (anatomy * lighting[:, None] + emission) * visible[:, None]
    rays = np.zeros((height, width, 3), np.float32)
    np.maximum.at(rays.reshape(-1, 3), indices, energy)
    sharp = np.clip(rays, 0, 255).astype(np.uint8)
    bloom = cv2.GaussianBlur(sharp, (9, 9), 1.28)
    return cv2.addWeighted(sharp, .94, bloom, .79, 0)


def _extend_shell(shell, opacity, contour):
    """Fill cheek and jaw mismatches using the nearest shaded shell surface."""
    face = np.zeros_like(opacity)
    cv2.fillConvexPoly(face, contour, 255)
    face = cv2.dilate(face, _FACE_MARGIN)
    face = cv2.GaussianBlur(face, (3, 3), .65)
    fringe = face > opacity
    opaque = opacity == 255
    if fringe.any() and opaque.any():
        _, labels = cv2.distanceTransformWithLabels((~opaque).astype(np.uint8), cv2.DIST_L2, 5,
                                                     labelType=cv2.DIST_LABEL_PIXEL)
        shaded = cv2.GaussianBlur(shell, (7, 7), 1.2)
        nearest = np.zeros((int(labels.max()) + 1, 3), dtype=np.uint8)
        nearest[labels[opaque]] = shaded[opaque]
        shell[fringe] = nearest[labels[fringe]]
    return np.maximum(opacity, face)


def solid_camera_cloud(background, head_xy, head_depth, head_normals,
                       cortex_xy, cortex_depth, cortex_normals, axes, colors,
                       *, mode="tiny", opacity_out=None, face_outline=None):
    """Composite a sculptural, depth-occluded projection.

    Head and cortex use independent visibility passes. This preserves the
    cranium's silhouette while displaying the cortex as an inner cutaway.
    """
    canvas = np.ascontiguousarray(background).copy()
    if opacity_out is not None:
        opacity_out.fill(0)
    points = np.asarray(head_xy, np.float32)
    if not len(points) or not np.isfinite(points).all():
        return canvas
    height, width = canvas.shape[:2]
    bounds = points if face_outline is None else np.vstack((points, face_outline))
    xmin, ymin = np.maximum(np.floor(bounds.min(axis=0)).astype(int) - 10, 0)
    xmax, ymax = np.minimum(np.ceil(bounds.max(axis=0)).astype(int) + 11, (width, height))
    if xmax - xmin < 4 or ymax - ymin < 4:
        return canvas
    roi = canvas[ymin:ymax, xmin:xmax]
    shape = (xmax - xmin, ymax - ymin)
    origin = np.array((xmin, ymin), np.float32)
    inside, ids, z, depths = _cloud_pixels(points, head_depth, *shape, origin)
    if not len(ids) and face_outline is None:
        return canvas
    opacity = _solid_shape(depths)
    shell = _solid_shell(depths, ids, z, np.asarray(head_normals)[inside], axes)
    if face_outline is not None:
        contour = np.rint(face_outline - origin).astype(np.int32)
        opacity = _extend_shell(shell, opacity, contour)
    if opacity_out is not None:
        opacity_out[ymin:ymax, xmin:xmax] = opacity
    cortex = _solid_cortex(cortex_xy, cortex_depth, cortex_normals, colors, axes, *shape, origin, mode)
    sculpture = cv2.add(shell, cortex)
    # The camera remains untouched outside the projected geometry.
    alpha = opacity[..., None].astype(np.float32) * (1. / 255.)
    roi[:] = np.rint(roi * (1. - alpha) + sculpture * alpha).astype(np.uint8)
    return canvas
