"""Collect real coronal film frames into a hand-controlled MRI volume."""
from typing import NamedTuple

BLINK_REQUIRED_SLICES = 3
AUTO_COMPLETE_SLICES = 20
AUTO_FLIGHT_INTERVAL = .085
FLIGHT_SECONDS = .64
EMPTY_PIXEL = np.iinfo(np.int32).max
CUBE_HALF = 108.
LIQUID_LIMIT = CUBE_HALF - 2.


class FilmTile(NamedTuple):
    layer: int
    quad: np.ndarray
    polygon: np.ndarray


def film_tile(point, state):
    data = state[0]
    corners, alpha = data[4, :2]
    if point is None or corners < 3 or alpha < .45:
        return None
    polygon = np.ascontiguousarray(data[:int(corners), :2])
    if cv2.pointPolygonTest(polygon, tuple(map(float, point)), False) < 0:
        return None
    # The registered portrait covers the contact sheet at the center of the face.
    if data[16, 3] > .80:
        x, y, c, s = data[15]
        dx, dy = point - (x, y)
        face = (np.array((dx * c + dy * s, -dx * s + dy * c)) / data[16, :2] + (0., 31.))
        if np.linalg.norm(face / (88., 115.)) < .86:
            return None
    origin = data[19, :2]
    right = data[19, 2:]
    basis = np.float32((right, (-right[1], right[0])))
    side = data[20, 0]
    col, row = np.floor((basis @ (point - origin)) / side + .5)
    page = np.floor((origin[1] - 360.) / 32. + .5)
    layer = int((32 + col + 7 * (row + page)) % len(CORONAL_LEVELS))
    offsets = np.float32(((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5)))
    quad = origin + ((offsets + (col, row)) * side) @ basis
    return FilmTile(layer, quad.astype(np.float32), polygon)


def atlas_tiles(path):
    atlas = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    size = ATLAS_COLUMNS * TILE
    if atlas is None or atlas.shape != (size, size):
        raise ValueError(f'Invalid coronal atlas: {path}')
    return [atlas[y+1:y+1+SLICE_SIZE, x+1:x+1+SLICE_SIZE].copy()
            for y in range(0, size, TILE) for x in range(0, size, TILE)][:len(CORONAL_LEVELS)]


def blend(dst, src, opacity=1.):
    """Composite a premultiplied byte layer in place."""
    alpha = (src[..., 3:4].astype(np.float32) / 255.) * opacity
    dst[:] = np.rint(dst * (1. - alpha) + src.astype(np.float32) * opacity).clip(0, 255).astype(np.uint8)


def rgba(rgb, opacity):
    alpha = np.broadcast_to(np.asarray(opacity, np.float32), rgb.shape[:2])[..., None]
    return np.uint8(np.rint(np.concatenate((rgb * alpha, 255. * alpha), axis=2)))


class CubeLiquid:
    def __init__(self, points, jitter, now):
        self.position = points.copy()
        self.velocity = np.zeros_like(points)
        self.foam = np.zeros(len(points), np.float32)
        self.last_frame = now
        self.release(points, jitter)

    @staticmethod
    def impulse(points, jitter):
        # The opening pulse lifts the center while driving the outside toward the walls.
        outward = points - np.float32((0., -13., 0.))
        return outward * np.float32((2.65, 2.1, 2.48)) + jitter * 27. + np.float32((34., 167., -21.))

    def release(self, points, jitter):
        self.age = 0.
        self.velocity[:] = self.velocity * .33 + self.impulse(points, jitter)

    def append(self, points, jitter):
        self.position = np.concatenate((self.position, points))
        self.velocity = np.concatenate((self.velocity, self.impulse(points, jitter)))
        self.foam = np.concatenate((self.foam, np.zeros(len(points), np.float32)))

    def advance(self, now, jitter):
        time_step = min(.064, max(0., now - self.last_frame))
        self.last_frame = now
        if time_step <= 0.:
            return
        steps = int(np.ceil(time_step / .018))
        dt = time_step / steps
        for _ in range(steps):
            self.age += dt
            phase = self.age * 2.48
            roll = np.clip((self.age - .20) * 1.95, 0., 1.)
            x, y, z = self.position.T
            crest = (-24. + 57. * np.sin(phase - .030 * x + .018 * z)
                     + 20. * np.sin(.71 * phase + .032 * z) + jitter[:, 1] * 24.)
            vx, vy, vz = self.velocity.T
            vx += dt * roll * (278. * sin(phase + .41) - .8 * z - .69 * x)
            vy += dt * ((1. - roll) * -146. + roll * (7.4 * (crest - y) - 54.))
            vz += dt * roll * (178. * cos(phase * .81 - .3) + .73 * x - .55 * z)
            self.velocity *= exp(-.93 * dt)
            self.position += self.velocity * dt
            collision = np.abs(self.position) > LIQUID_LIMIT
            strength = np.max(np.abs(self.velocity) * collision, axis=1)
            self.foam *= exp(-3.25 * dt)
            np.maximum(self.foam, np.minimum(1., strength / 245.), out=self.foam)
            # Mirror the overshoot and reverse just the velocity normal to the wall.
            beyond = self.position[collision]
            self.position[collision] = np.sign(beyond) * (2. * LIQUID_LIMIT - np.abs(beyond))
            self.velocity[collision] *= -.77


class CoronalCube:
    def __init__(self, scans, masks, geometry):
        self.project = geometry['project_points']
        self.center = geometry['unproject'](np.float32(((1062., 373.),)), np.float32((90.,)))[0]
        yaw, pitch = -.62, -.18
        ry = np.float32(((cos(yaw), 0., sin(yaw)), (0., 1., 0.), (-sin(yaw), 0., cos(yaw))))
        rx = np.float32(((1., 0., 0.), (0., cos(pitch), -sin(pitch)), (0., sin(pitch), cos(pitch))))
        self.axes = rx @ ry
        sides = (-CUBE_HALF, CUBE_HALF)
        corners = np.float32([(x, y, z) for x in sides for y in sides for z in sides])
        projected = self.project(self.world(corners))
        lo = np.maximum(0, np.floor(projected.min(axis=0)).astype(int) - 9)
        hi = np.minimum(SIZE.astype(int), np.ceil(projected.max(axis=0)).astype(int) + 10)
        self.x, self.y = lo
        self.width, self.height = hi - lo
        self.roi = np.s_[self.y:hi[1], self.x:hi[0]]
        self.origin = np.float32(lo)
        self.wire = np.zeros((self.height, self.width, 4), np.uint8)
        vertices = np.rint(projected - self.origin).astype(int)
        self.wave_mask = np.zeros(self.wire.shape[:2], np.uint8)
        cv2.fillConvexPoly(self.wave_mask, cv2.convexHull(np.int32(vertices)), 255, cv2.LINE_AA)
        depth = self.world(corners)[:, 2]
        for a in range(8):
            for b in range(a + 1, 8):
                if a ^ b in (1, 2, 4):
                    gray = 119 if (depth[a] + depth[b]) * .5 < self.center[2] else 71
                    cv2.line(self.wire, tuple(vertices[a]), tuple(vertices[b]), (*((gray,) * 3), gray),
                             1, cv2.LINE_AA)
        for i, vertex in enumerate(vertices):
            gray = 229 if depth[i] < self.center[2] else 156
            cv2.circle(self.wire, tuple(vertex), 2, (gray, gray, gray, gray), -1, cv2.LINE_AA)

        self.scans = scans
        self.layers = []
        self.seeds = []
        self.deposited = set()
        self.stack = np.zeros_like(self.wire)
        self.particle_base = np.zeros_like(self.wire)
        self.particle_tone = np.ones(self.wire.shape[:2], np.float32)
        self.particle = np.zeros_like(self.wire)
        self.settled = np.zeros_like(self.wire)
        self.wave = np.zeros_like(self.wire)
        self.liquid = None
        self.palm_was_open = False
        self.depth_map = np.empty(self.wire.shape[:2], np.int32)
        self.ink = np.empty(self.wire.shape[:2], np.uint8)
        self.count_position = tuple(np.rint((projected[:, 0].mean() - 27, projected[:, 1].max() + 21)).astype(int))
        rng = np.random.default_rng(24)
        for level, (scan, mask) in enumerate(zip(scans, masks)):
            z = -(.88 * (CORONAL_LEVELS[level] + 15.))
            plane = np.float32(((-86.4, 86.4, z), (86.4, 86.4, z),
                                (86.4, -86.4, z), (-86.4, -86.4, z))) * 1.10
            world = self.world(plane)
            quad = self.project(world)
            rows, cols = np.where(mask > 127)
            sample = rng.choice(len(cols), size=min(len(cols), 620), replace=False)
            y, x = rows[sample], cols[sample]
            u, v = np.float32(x) / (SLICE_SIZE - 1), np.float32(y) / (SLICE_SIZE - 1)
            points = plane[0] + u[:, None] * (plane[1] - plane[0]) + v[:, None] * (plane[3] - plane[0])
            jitter = rng.uniform(-1., 1., size=points.shape).astype(np.float32)
            tissue = np.clip((scan[y, x].astype(np.float32) - 123.) / 105., 0., 1.)
            values = np.uint8(np.rint(7. + 232. * tissue**1.19))
            self.seeds.append((points, jitter, values))
            self.layers.append((quad, float(world[:, 2].mean()), mask))
        self.particle_data = None

    def world(self, points):
        return np.einsum('...j,ij->...i', points, self.axes) + self.center

    def clear(self):
        self.deposited.clear()
        self.particle_data = self.liquid = None
        self.palm_was_open = False
        for image in (self.stack, self.particle_base, self.particle, self.settled, self.wave):
            image.fill(0)
        self.particle_tone.fill(1.)

    def deposit(self, layers):
        added = sorted(set(layers) - self.deposited)
        if not added:
            return
        self.deposited.update(added)
        self.stack.fill(0)
        plan = sorted(self.deposited, key=lambda i: self.layers[i][1], reverse=True)
        opacity = float(np.clip(.79 / np.sqrt(len(plan)), .17, .68))
        for i in plan:
            quad, _, mask = self.layers[i]
            gray = self.scans[i].astype(np.float32)
            film = rgba(np.repeat(gray[..., None], 3, axis=2), mask * (opacity / 255.))
            self.warp(self.stack, film, quad - self.origin)
        coverage = self.stack[..., 3].astype(np.float32) / 255.
        scan = self.stack[..., 0] / np.maximum(coverage, 1. / 255.)
        detail = scan - cv2.GaussianBlur(scan, (0, 0), 2.)
        tissue = np.clip((scan + np.where(coverage > .76, detail, 0.) - 143.) / 83., 0., 1.)
        shade = 5. + 151. * tissue**1.18
        self.particle_base[:] = rgba(np.broadcast_to(shade[..., None], self.wire.shape[:2] + (3,)),
                                     np.minimum(.96, coverage * 1.25))
        self.particle_tone[:] = np.where(coverage > .72, .58 + .75 * tissue, 1.)
        seeds = tuple(np.concatenate([self.seeds[i][field] for i in added]) for field in range(3))
        if self.particle_data is None:
            self.particle_data = seeds
        else:
            self.particle_data = tuple(np.concatenate((old, new)) for old, new in zip(self.particle_data, seeds))
        if self.liquid is not None:
            self.liquid.append(*seeds[:2])
        self.settled[:] = self.particle_base
        if len(self.particle_data[0]):
            blend(self.settled, self.draw_settled_particles())

    @staticmethod
    def warp(dst, image, quad):
        h, w = image.shape[:2]
        pl, pt = np.maximum(np.floor(quad.min(axis=0)).astype(int), 0)
        pr, pb = np.minimum(np.ceil(quad.max(axis=0)).astype(int) + 1, dst.shape[1::-1])
        if pr <= pl or pb <= pt:
            return
        source = np.float32(((0, 0), (w - 1, 0), (w - 1, h - 1), (0, h - 1)))
        target = np.asarray(quad, np.float32) - np.float32((pl, pt))
        matrix = cv2.getPerspectiveTransform(source, target)
        patch = cv2.warpPerspective(image, matrix, (pr - pl, pb - pt))
        blend(dst[pt:pb, pl:pr], patch)

    def draw_settled_particles(self):
        points, jitter, values = self.particle_data
        world = self.world(points + 1.1 * jitter)
        projected = np.rint(self.project(world) - self.origin).astype(np.int32)
        x = np.clip(projected[:, 0], 0, self.width - 1)
        y = np.clip(projected[:, 1], 0, self.height - 1)
        # Limit projection to a shallow band of samples so distant bright tissue cannot fill the dark grooves.
        depth = np.rint(world[:, 2] * 32.).astype(np.int32)
        self.depth_map.fill(EMPTY_PIXEL)
        np.minimum.at(self.depth_map, (y, x), depth)
        front = depth <= self.depth_map[y, x] + 12 * 32
        self.ink.fill(0)
        np.maximum.at(self.ink, (y[front], x[front]), values[front])
        ink = np.minimum(255., self.ink * self.particle_tone)
        glow = .12 * cv2.GaussianBlur(np.maximum(0., ink - 156.), (3, 3), .62)
        alpha = np.where(ink > 0., .40 + .49 * ink / 255., 0.)
        light = ink * alpha + glow
        self.particle[..., :3] = light[..., None]
        self.particle[..., 3] = alpha * 255. + glow
        return self.particle

    def draw_wave(self, points, values, mix):
        liquid = self.liquid
        travel = min(1., mix * 1.18)
        front = points + (liquid.position - points) * travel
        tail = np.clip(front - liquid.velocity * (.030 * travel), -LIQUID_LIMIT, LIQUID_LIMIT)
        gray = values.astype(np.float32) / 255.
        weights = .35 + .71 * gray + .88 * liquid.foam
        density = np.zeros(self.wave_mask.shape, np.float32)
        signal = np.zeros_like(density)
        for samples, energy in ((front, weights), ((front + tail) * .5, weights * .40), (tail, weights * .22)):
            xy = np.rint(self.project(self.world(samples)) - self.origin).astype(np.int32)
            x = np.clip(xy[:, 0], 0, self.width - 1)
            y = np.clip(xy[:, 1], 0, self.height - 1)
            np.add.at(density, (y, x), energy)
            np.add.at(signal, (y, x), energy * gray)
        film = cv2.GaussianBlur(density, (7, 7), 1.16)
        haze = cv2.GaussianBlur(density, (13, 13), 2.25)
        alpha = (1. - np.exp(-(.32 * density + .85 * film + .36 * haze))) * (self.wave_mask / 255.)
        local_signal = signal + .55 * cv2.GaussianBlur(signal, (7, 7), 1.16)
        tone = local_signal / np.maximum(1e-6, density + .55 * film)
        sheen = (1. - np.exp(-.66 * film)) * .18
        light = np.clip(tone * (1.25 + sheen) - .035, 0., 1.) * (255. * alpha)
        self.wave[..., :3] = light[..., None]
        self.wave[..., 3] = alpha * 255.
        return self.wave

    def draw(self, canvas, now, mix, palm_open):
        pane = canvas[self.roi]
        if self.particle_data is not None and len(self.particle_data[0]):
            points, jitter, values = self.particle_data
            if palm_open and not self.palm_was_open:
                if self.liquid is None:
                    self.liquid = CubeLiquid(points, jitter, now)
                else:
                    self.liquid.release(points, jitter)
            if self.liquid is not None:
                if palm_open or mix > .006:
                    self.liquid.advance(now, jitter)
                else:
                    self.liquid = None
            pane[:] = np.rint(self.settled * (1. - mix))
            if self.liquid is not None and mix > .001:
                blend(pane, self.draw_wave(points, values, mix), mix)
            self.palm_was_open = palm_open
        blend(pane, self.wire)
        count = f'{len(self.deposited):02d}/{len(self.scans):02d}'
        cv2.putText(canvas, count, self.count_position, cv2.FONT_HERSHEY_SIMPLEX,
                    .37, (208, 208, 208, 230), 1, cv2.LINE_AA)

    def draw_flight(self, canvas, layer, origin, progress):
        destination = self.layers[layer][0]
        center = origin.mean(axis=0)
        if progress < .29:
            t = progress / .29
            quad = center + (origin - center) * (1. + .44 * sin(t * np.pi / 2.))
        else:
            t = (progress - .29) / .71
            step = t * t * (3. - 2. * t)
            quad = (center + (origin - center) * 1.44) * (1. - step) + destination * step
            quad[:, 1] -= 26. * sin(t * np.pi)
        gray = self.scans[layer].astype(np.float32) * .91 + 15.
        seal = rgba(np.repeat(gray[..., None], 3, axis=2), .92 - .46 * progress**3)
        seal[[0, -1], :, :] = (164, 183, 188, 196)
        seal[:, [0, -1], :] = (164, 183, 188, 196)
        self.warp(canvas, seal, quad.astype(np.float32))


class MRIArchive:
    def __init__(self, folder, scope):
        prior = folder.parent / '023-unfolding-neural-film'
        gaze = run_path(str(prior / 'gaze.py'))
        self.gaze = gaze['ScreenGaze'](folder / '.neon-calibration.json')
        self.packet_stamp = gaze['gaze_packet_stamp']
        self.max_gap = gaze['MAX_GAZE_GAP']
        self.blink_gap = gaze['BLINK_TARGET_WINDOW']
        self.palm_reset = scope.geom['PalmReset']()
        ink = {key: scope.ink[key] for key in ('point', 'rgba', 'TAG_SHADOW', 'PULSE')}
        eye_hud = run_path(str(prior / 'eye_inset.py'), init_globals={
            **ink, 'cv2': cv2, 'np': np, 'Path': Path, 'EyeReceiver': EyeReceiver,
        })
        self.eye_inset = eye_hud['EYE_INSET']
        self.eyes = eye_hud['NeonEyes'](folder)
        self.draw_eyes = eye_hud['draw_eye_inset']
        self.draw_capture = eye_hud['draw_gaze_capture']
        skull = run_path(str(folder.parent / '022-mri-folio/skull_cycle/gestures.py'))
        self.read_hand = skull['skull_hand']
        self.cube = CoronalCube(atlas_tiles(folder / 'assets/coronal.png'),
                                atlas_tiles(folder / 'assets/coronal-mask.png'), scope.geom)
        markers = cv2.imread(str(prior / 'assets/screen-apriltags.png'), cv2.IMREAD_UNCHANGED)
        self.markers = cv2.cvtColor(markers, cv2.COLOR_BGRA2RGBA)
        self.marker_regions = [np.s_[y:y+146, x:x+146] for y in (0, 574) for x in (0, 1134)]
        self.canvas = np.zeros((720, 1280, 4), np.uint8)
        self.previous_source = None
        self.pending_gesture = None
        self.gesture_started = self.gesture_sample = self.last_frame = -float('inf')
        self.scatter = self.mix = 0.
        self.flights = {}
        self.autofilling = False
        self.clear_focus()

    def clear_focus(self):
        self.focus = self.blink_tile = None
        self.last_contact = -float('inf')

    def observe_hands(self, hands, stamp):
        if stamp - self.gesture_sample > self.max_gap:
            self.pending_gesture = None
            self.palm_reset.update((), stamp)
        self.gesture_sample = stamp
        if self.palm_reset.update(hands, stamp):
            self.cube.clear()
            self.flights.clear()
            self.autofilling = False
            self.scatter = self.mix = 0.
            self.pending_gesture = None
            self.clear_focus()
            return True
        if self.palm_reset.paused:
            return False
        hand = self.read_hand(hands[0], *SIZE) if len(hands) == 1 and self.cube.deposited else None
        target = (1. if hand.palm else 0.) if hand is not None and (hand.palm or hand.fist) else None
        if target != self.pending_gesture:
            self.pending_gesture, self.gesture_started = target, stamp
        elif target is not None and stamp - self.gesture_started >= .115:
            self.scatter = target
        return False

    def select(self, tile, now):
        if tile.layer not in self.flights and tile.layer not in self.cube.deposited:
            self.flights[tile.layer] = (tile.quad, now)

    def advance_flights(self, now):
        landed = [layer for layer, (_, start) in self.flights.items() if now - start >= FLIGHT_SECONDS]
        if not landed:
            return
        origin = self.flights[landed[-1]][0]
        self.cube.deposit(landed)
        for layer in landed:
            del self.flights[layer]
        if not self.autofilling and len(self.cube.deposited) >= AUTO_COMPLETE_SLICES:
            self.autofilling = True
            remaining = [layer for layer in range(len(self.cube.scans))
                         if layer not in self.cube.deposited and layer not in self.flights]
            for step, layer in enumerate(remaining, 1):
                self.flights[layer] = (origin, now + step * AUTO_FLIGHT_INTERVAL)

    def follow(self, root, state, now, show_eyes):
        osc = root.op('neon')
        scanning = len(self.cube.deposited) >= BLINK_REQUIRED_SLICES

        def channel(name):
            value = osc[name]
            if value is None:
                value = osc['/' + name]
            return float(value[0]) if value is not None and np.isfinite(value[0]) else None

        surface = root.par.Gazesource.eval() == 'surface'
        session = channel('session') if surface else None
        source = (surface, session)
        if source != self.previous_source:
            self.clear_focus()
            self.previous_source = source
        if surface:
            visible = channel('surface_visible') == 1
            valid = visible and channel('surface_on') == 1 and channel('valid') == 1
            stamp = self.packet_stamp(channel('gaze_t'), channel('clock'))
            filtered = self.gaze.observe(now, session, stamp, valid, channel('gx'), channel('gy'), mapped=True)
            coords = self.gaze.screen if scanning else filtered
            blink = session is not None and self.gaze.completed_blink(channel('blink'))
            fresh = self.gaze.received == now
            status = self.gaze.status(now, int(channel('marker_count') or 0), visible)
        else:
            panel = root.parent().panel
            coords = np.float32((float(panel.u), 1. - float(panel.v))) if panel.inside else None
            blink, fresh, visible = False, True, True
            status = 'Mouse preview'
        status_node = root.op('neon_status')
        if status_node.text != status:
            status_node.text = status
        if self.palm_reset.paused:
            return None
        point = coords * SIZE if coords is not None else None
        x, y, width, height = self.eye_inset
        over_eyes = (show_eyes and point is not None and
                     x <= point[0] < x + width and y <= point[1] < y + height)
        over_marker = (surface and point is not None and np.all((point >= 0) & (point < SIZE)) and
                       self.markers[int(point[1]), int(point[0]), 3] == 255)
        tile = None if over_eyes or over_marker else film_tile(point, state)
        pane_open = state[0, 4, 1] >= .45
        if (not scanning and not self.flights and blink and pane_open and visible
                and self.blink_tile is not None and now - self.last_contact <= self.blink_gap):
            if coords is None or (tile is not None and tile.layer == self.blink_tile.layer):
                self.select(tile if tile is not None else self.blink_tile, now)
                self.blink_tile = None
        if tile is None:
            self.focus = None
            if coords is not None or not visible or not pane_open or now-self.last_contact > self.blink_gap:
                self.blink_tile = None
            return
        self.focus = tile
        if fresh:
            if scanning:
                self.select(tile, now)
            else:
                self.blink_tile, self.last_contact = tile, now
        return point

    def draw(self, root, state, now):
        self.advance_flights(now)
        show_eyes = root.par.Showeyes.eval()
        point = self.follow(root, state, now, show_eyes)
        target = self.scatter
        elapsed = min(.12, now - self.last_frame)
        self.mix += (target - self.mix) * (1. - exp(-elapsed / (.10 if target else .16)))
        self.last_frame = now
        canvas = self.canvas
        canvas.fill(0)
        self.cube.draw(canvas, now, self.mix, bool(target))
        if (self.focus is not None and self.focus.layer not in self.flights
                and self.focus.layer not in self.cube.deposited):
            area, polygon = cv2.intersectConvexConvex(self.focus.polygon, self.focus.quad)
            if area > 12.:
                edge = np.rint(polygon).astype(np.int32)
                cv2.polylines(canvas, [edge], True, (170, 190, 194, 194), 1, cv2.LINE_AA)
        if point is not None:
            self.draw_capture(canvas, point, show_eyes, target=point)
        for layer, (origin, start) in self.flights.items():
            if now >= start:
                self.cube.draw_flight(canvas, layer, origin, (now - start) / FLIGHT_SECONDS)
        eyes = self.eyes.frame(now, show_eyes, root.par.Eyeurl.eval())
        if show_eyes:
            self.draw_eyes(canvas, eyes)
        if root.par.Gazesource.eval() == 'surface':
            for roi in self.marker_regions:
                marker = self.markers[roi]
                mask = marker[..., 3] == 255
                canvas[roi][mask] = marker[mask]
        return canvas


def archive_cook(node):
    root = node.parent()
    show = window_instance(root)
    image = show.archive.draw(root, show.model.state, monotonic())
    node.copyNumpyArray(np.ascontiguousarray(image[::-1]))
