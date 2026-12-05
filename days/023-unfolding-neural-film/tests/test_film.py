"""Independent checks for fingertip constraints, screen gaze and real slices."""
import tempfile
import unittest
from math import tau
from pathlib import Path
from runpy import run_path

import cv2
import numpy as np

import geometry
from gaze import CALIBRATION, ScreenGaze, Selection, gaze_packet_stamp
from geometry import (ATLAS_GRID, ATLAS_TILE, GUIDE_TAGS, SIZE, SLICES, TAG_LEVELS, TAG_LOCALS, inspection_cage,
                      TIP_JOINTS, TIP_SLOTS, cage_anchor, deform, demo_cage, film_opening,
                      hand_section, particle_stock, project_points)
from marks import JitterStroke, film_texture


class FilmTest(unittest.TestCase):
    def test_each_end_is_anchored_at_all_five_fingertips(self):
        hand=np.zeros((21,3),np.float32)
        hand[:,2]=1.
        hand[[0,5,9,17],:2]=((.31,.63),(.29,.51),(.32,.50),(.36,.54))
        tips=np.float32(((.24,.54),(.27,.38),(.32,.35),(.37,.42),(.40,.48)))
        hand[list(TIP_JOINTS),:2]=tips
        left=hand_section(hand,-100.)
        hand[:,0]+=.34
        right=hand_section(hand,110.)
        cage=np.asarray((left,right))
        cage_coordinates=np.column_stack((np.repeat((-1,1),5),np.tile(TIP_SLOTS,(2,1))))
        anchors=project_points(deform(cage,cage_coordinates))/SIZE
        np.testing.assert_allclose(anchors,np.vstack((tips,tips+(.34,0.))),atol=1e-6)

    def test_perspective_and_depth_vary(self):
        a,b=(deform(demo_cage(t),TAG_LOCALS) for t in (0.,2.6))
        self.assertGreater(np.ptp(a[:,2]),70.)
        self.assertGreater(np.mean(np.abs(project_points(b)-project_points(a))),14.)
        self.assertGreater(np.mean(np.abs(a[:,2]-b[:,2])),40.)

    def test_spreading_hands_separates_sheets_along_the_hand_axis(self):
        wide=demo_cage(.55)
        narrow=wide.copy()
        midpoint=wide[:,0].mean(0)
        narrow[:,0]=midpoint+(wide[:,0]-midpoint)*.30
        self.assertGreater(film_opening(wide),film_opening(narrow)+.35)
        centers=np.float32(((-.5,0.,0.),(.5,0.,0.)))
        wide_gap=np.diff(deform(wide,centers),axis=0)[0]
        narrow_gap=np.diff(deform(narrow,centers),axis=0)[0]
        hand_axis=wide[1,0]-wide[0,0]
        cosine=np.dot(wide_gap,hand_axis)/(np.linalg.norm(wide_gap)*np.linalg.norm(hand_axis))
        self.assertGreater(cosine,.98)
        self.assertGreater(np.linalg.norm(wide_gap),np.linalg.norm(narrow_gap)+30.)

    def test_all_tags_reference_the_same_sheet_coordinate(self):
        np.testing.assert_allclose(TAG_LOCALS[:,0],2*TAG_LEVELS/(SLICES-1)-1,atol=1e-6)
        with np.load(Path(__file__).parents[1]/'assets/sagittal-cards.npz') as cards:
            np.testing.assert_array_equal(cards['levels'],TAG_LEVELS)
        np.testing.assert_array_equal(TAG_LEVELS[GUIDE_TAGS],(20,30,42,56,66,78,88,102,114,128,135))

    def test_green_segments_stay_straight_and_shorten_with_the_hand_span(self):
        source=Path(__file__).parents[1]/'marks.py'
        film_paths=run_path(str(source),init_globals=vars(geometry))['film_paths']
        paths=np.asarray([path for path,*_ in film_paths()])
        wide=demo_cage(1.5)
        close=wide.copy()
        center=wide[:,0].mean(0)
        close[:,0]=center+.34*(wide[:,0]-center)
        self.assertEqual(paths.shape,(15,2,3))
        for cage in (wide,close):
            segments=project_points(cage_anchor(cage,paths))
            np.testing.assert_allclose(segments[::3],project_points(deform(cage,paths[::3])),atol=1e-6)
            np.testing.assert_allclose(segments[1::3,0],segments[::3,0],atol=1e-6)
            np.testing.assert_allclose(segments[2::3,0],segments[::3,1],atol=1e-6)
        span=lambda cage: np.linalg.norm(np.diff(project_points(cage_anchor(cage,paths[::3])),axis=1),axis=-1)
        self.assertTrue(np.all(span(close)<.65*span(wide)))

    def test_wider_hands_activate_particle_stock(self):
        cage=demo_cage(0.)
        for gap in (140.,390.,650.,920.):
            cage[:,0]=((-gap/2,0.,0.),(gap/2,0.,0.))
            stock=particle_stock(cage)
            if gap==140.:
                self.assertEqual(stock,0.)
            else:
                self.assertGreater(stock,previous)
            previous=stock

    def test_palms_together_latches_until_two_open_hands_separate(self):
        base=Path(__file__).parents[2]/'022-mri-folio/skull_cycle/fixture.py'
        marks=run_path(str(base))['marks']
        reset=geometry.PalmReset()
        together=(marks(630,390,'palm'),marks(645,390,'palm'))
        apart=(marks(385,390,'palm'),marks(740,390,'palm'))
        self.assertFalse(reset.update(apart,1.))
        self.assertFalse(reset.update(together,1.1))
        self.assertTrue(reset.update(together,1.36))
        self.assertTrue(reset.paused)
        self.assertFalse(reset.update([],1.6))
        self.assertTrue(reset.paused)
        self.assertFalse(reset.update(apart,1.7))
        self.assertFalse(reset.update(apart,1.86))
        self.assertFalse(reset.paused)
        self.assertFalse(reset.update(together,2.))
        self.assertFalse(reset.update(together,2.14))
        self.assertTrue(reset.update(together[:1],2.24))
        self.assertTrue(reset.paused)

    def test_cube_accumulates_only_scanned_slices_in_their_anatomical_positions(self):
        folder=Path(__file__).parents[1]
        namespace=vars(geometry).copy()
        namespace.update(run_path(str(folder/'cube.py'),init_globals=namespace))
        marks=run_path(str(folder/'marks.py'),init_globals=namespace)['Marks'](folder)
        cube=marks.cube
        cage=inspection_cage()
        np.testing.assert_equal(cube.corners.shape,(8,2))
        self.assertEqual(len(cube.edges),12)
        marks.launch(75,1.,cage)
        marks.launch(2,1.10,cage)
        marks.launch(75,1.2,cage)
        self.assertEqual(marks.films[75].started,1.)
        self.assertEqual(len(marks.films),2)
        marks.settle(1.65,.6)
        np.testing.assert_array_equal(np.flatnonzero(cube.deposited),[TAG_LEVELS[75]])
        marks.launch(75,1.66,cage)
        self.assertNotIn(75,marks.films)
        marks.settle(10.,.6)
        np.testing.assert_array_equal(np.flatnonzero(cube.deposited),TAG_LEVELS[[2,75]])
        sagittal=cube.axes[:,0]
        planes=(cube.plane(TAG_LEVELS[2]),cube.plane(TAG_LEVELS[75]))
        self.assertLess((planes[0]-cube.center).mean(0)@sagittal,(planes[1]-cube.center).mean(0)@sagittal)
        for step,tag in enumerate(reversed(range(len(TAG_LEVELS)))):
            now=11.+step*.7
            marks.launch(tag,now,cage)
            marks.settle(now+.65,.6)
        marks.settle(20.,.6)
        np.testing.assert_array_equal(np.flatnonzero(cube.deposited),TAG_LEVELS)
        marks.clear()
        self.assertFalse(cube.deposited.any())
        self.assertFalse(marks.films)

    def test_only_a_single_right_hand_maps_the_gap_to_one_turn(self):
        scope=run_path(str(Path(__file__).parents[1]/'cube.py'),init_globals=vars(geometry))
        measure=scope['right_hand_turn']
        hand=np.ones((21,3),np.float32)
        hand[[0,9,4],:2]=np.float32(((700,420),(700,360),(700,300)))/SIZE
        angles=[]
        for fraction in (0.,.25,.5,.75,1.):
            gap=scope['CUBE_PINCH_CLOSED']+fraction*(scope['CUBE_PINCH_OPEN']-scope['CUBE_PINCH_CLOSED'])
            hand[8,:2]=np.float32((700+60*gap,300))/SIZE
            angles.append(measure([hand],['left']))
        np.testing.assert_allclose(angles,np.linspace(0.,tau,5),atol=1e-5)
        self.assertIsNone(measure([hand],['right']))
        self.assertIsNone(measure([hand],['unknown']))
        self.assertIsNone(measure([hand,hand],['left','right']))
        hand[8,2]=.1
        self.assertIsNone(measure([hand],['left']))

    def test_cube_rotation_moves_the_docking_planes_and_particle_basis_together(self):
        scope=run_path(str(Path(__file__).parents[1]/'cube.py'),init_globals=vars(geometry))
        cube=scope['CubeAssembly']()
        resting_corners=cube.corners.copy()
        resting_plane=cube.plane(78)
        cube.set_yaw(tau/4)
        self.assertFalse(np.allclose(cube.corners,resting_corners))
        np.testing.assert_allclose(cube.basis(),(cube.axes*scope['CUBE_EXTENT']).T,atol=1e-6)
        np.testing.assert_allclose(cube.plane(78)[:,1],resting_plane[:,1],atol=1e-5)
        np.testing.assert_allclose((cube.plane(78)-cube.center)[:,0],(resting_plane-cube.center)[:,2],atol=2e-5)
        cube.set_yaw(tau)
        np.testing.assert_allclose(cube.corners,resting_corners,atol=1e-5)
        np.testing.assert_allclose(cube.plane(78),resting_plane,atol=1e-5)

    def test_inspection_tags_remain_inside_the_screen_marker_area(self):
        positions=project_points(deform(inspection_cage(),TAG_LOCALS))
        self.assertTrue(np.all(positions>150.))
        self.assertTrue(np.all(positions<SIZE-150.))

    def test_jitter_keeps_line_ends_while_animating(self):
        source=np.float32(((18.,35.),(97.,47.),(188.,27.)))
        image=np.zeros((72,210,4),np.uint8)
        stroke=JitterStroke(59)
        stroke.draw(image,source,1.25,(235,237,228),.44,5.2)
        repeat=np.zeros_like(image)
        stroke.draw(repeat,source,1.25,(235,237,228),.44,5.2)
        np.testing.assert_array_equal(image,repeat)
        repeat.fill(0)
        stroke.draw(repeat,source,1.41,(235,237,228),.44,5.2)
        self.assertGreater(np.count_nonzero(image[:,:,3]!=repeat[:,:,3]),40)
        for x,y in source[[0,-1]].astype(int):
            self.assertGreater(image[y-1:y+2,x-1:x+2,3].max(),20)
            self.assertGreater(repeat[y-1:y+2,x-1:x+2,3].max(),20)

    def test_screen_registration_and_tracking_loss(self):
        with tempfile.TemporaryDirectory() as path:
            gaze=ScreenGaze(Path(path)/'calibration.json')
            gaze.start()
            actual=CALIBRATION*.65+.13
            for i,(x,y) in enumerate(actual):
                for j in range(12):
                    now=1.+i+j*.02
                    gaze.observe(now,1,now,True,x,1-y)
                gaze.sample(now)
            self.assertIsNotNone(gaze.matrix)
            x,y=actual[2]
            np.testing.assert_allclose(gaze.observe(6.,1,6.,True,x,1-y),CALIBRATION[2],atol=.001)
            self.assertIsNone(gaze.observe(6.12,1,6.12,False,x,1-y))
            self.assertIsNone(gaze.screen)
            gaze.observe(6.2,2,6.2,True,x,1-y)
            self.assertEqual(gaze.status(6.2),'Neon: live / calibrated')
            self.assertEqual(gaze.status(7.),'Neon: waiting for gaze stream')

    def test_surface_contact_uses_current_point_without_cursor_smoothing(self):
        with tempfile.TemporaryDirectory() as path:
            gaze=ScreenGaze(Path(path)/'calibration.json')
            gaze.matrix=np.diag((2.,2.,1.))
            pt=gaze.observe(1.,5,1.,True,.30,.65,mapped=True)
            np.testing.assert_allclose(pt,(.30,.35),atol=1e-6)
            self.assertEqual(gaze.status(1.,4,True),'AprilTags 4/4 / screen mapped')
            pt=gaze.observe(1.03,5,1.03,True,.60,.65,mapped=True)
            np.testing.assert_allclose(gaze.screen,(.60,.35),atol=1e-6)
            self.assertLess(pt[0],gaze.screen[0])
            repeated=gaze.observe(1.04,5,1.03,True,.60,.65,mapped=True)
            np.testing.assert_array_equal(repeated,pt)
            self.assertEqual(gaze.received,1.03)
            self.assertIsNone(gaze.observe(1.08,5,1.08,False,.60,.65,mapped=True))

    def test_blink_counter_requires_a_new_event_in_the_same_session(self):
        with tempfile.TemporaryDirectory() as path:
            gaze=ScreenGaze(Path(path)/'calibration.json')
            gaze.observe(1.,5,1.,True,.30,.65,mapped=True)
            self.assertFalse(gaze.completed_blink(12))
            self.assertFalse(gaze.completed_blink(12))
            self.assertTrue(gaze.completed_blink(13))
            self.assertFalse(gaze.completed_blink(13))
            gaze.observe(2.,6,2.,True,.30,.65,mapped=True)
            self.assertFalse(gaze.completed_blink(20))
            self.assertTrue(gaze.completed_blink(21))

    def test_live_bridge_heartbeat_recovers_a_quantized_gaze_timestamp(self):
        absolute=float(np.float32(1796419328.))
        self.assertEqual(gaze_packet_stamp(absolute,118.7),118.7)
        self.assertEqual(gaze_packet_stamp(.12,118.7),.12)
        self.assertIsNone(gaze_packet_stamp(None,118.7))
        self.assertEqual(gaze_packet_stamp(absolute,None),absolute)

    def test_gaze_selects_immediately_and_launches_only_after_one_second(self):
        state=Selection()
        positions=np.float32(((200,280),(220,280),(np.inf,np.inf)))
        for now in (1.,1.125,1.25,1.5,1.75,1.999):
            self.assertIsNone(state.focus(now,positions[1],positions,32.))
            self.assertEqual(state.hover,1)
        self.assertEqual(state.focus(2.,positions[1],positions,32.),1)
        self.assertIsNone(state.focus(2.125,positions[1],positions,32.))
        self.assertEqual(state.progress,1.)

    def test_gaze_switch_tracking_loss_and_stale_sample_reset_hold(self):
        state=Selection()
        positions=np.float32(((200,280),(203,280)))
        for now in (1.,1.25,1.5,1.75):
            self.assertIsNone(state.focus(now,positions[0],positions,32.))
        self.assertIsNone(state.focus(1.875,positions[1],positions,32.))
        self.assertEqual(state.hover,1)
        self.assertEqual(state.progress,0.)
        self.assertIsNone(state.focus(2.,None,positions,32.))
        self.assertIsNone(state.hover)
        for now in (2.125,2.375,2.625,2.875):
            self.assertIsNone(state.focus(now,positions[1],positions,32.))
        self.assertGreater(state.progress,0.)
        self.assertIsNone(state.focus(3.25,positions[1],positions,32.))
        self.assertEqual(state.progress,0.)
        for now in (3.5,3.75,4.):
            self.assertIsNone(state.focus(now,positions[1],positions,32.))
        self.assertEqual(state.focus(4.25,positions[1],positions,32.),1)

    def test_blink_confirms_a_selected_tag_through_brief_gaze_loss(self):
        state=Selection()
        points=np.float32(((200,280),(240,280)))
        self.assertIsNone(state.confirm_blink(1.))
        self.assertIsNone(state.focus(1.,points[1],points,24.))
        self.assertIsNone(state.focus(1.12,None,points,24.,preserve_blink=True))
        self.assertEqual(state.confirm_blink(1.29),1)
        self.assertIsNone(state.confirm_blink(1.30))
        state.focus(2.,points[1],points,24.)
        state.focus(2.12,(500,500),points,24.)
        self.assertIsNone(state.confirm_blink(2.18))
        state.focus(3.,points[1],points,24.)
        self.assertIsNone(state.confirm_blink(3.6))
        state.focus(4.,points[1],points,24.)
        self.assertEqual(state.confirm_blink(4.2),1)
        for now in (4.23,4.45,4.67,4.89,5.11,5.33):
            self.assertIsNone(state.focus(now,points[1],points,24.))

    def test_completed_dwell_consumes_the_pending_blink_target(self):
        state=Selection()
        points=np.float32(((200,280),))
        for now in (1.,1.25,1.5,1.75):
            self.assertIsNone(state.focus(now,points[0],points,24.))
        self.assertEqual(state.focus(2.,points[0],points,24.),0)
        self.assertIsNone(state.confirm_blink(2.04))

    def test_real_sagittal_tiles_are_present_and_different(self):
        atlas=cv2.imread(str(Path(__file__).parents[1]/'assets/sagittal.png'),cv2.IMREAD_GRAYSCALE)
        size = ATLAS_GRID*ATLAS_TILE
        self.assertEqual(atlas.shape,(size,size))
        tiles=[]
        for index in TAG_LEVELS:
            y,x=(ATLAS_GRID-1-index//ATLAS_GRID)*ATLAS_TILE,index%ATLAS_GRID*ATLAS_TILE
            tile=atlas[y:y+ATLAS_TILE,x:x+ATLAS_TILE]
            self.assertGreater(np.count_nonzero(tile>4),16)
            tiles.append(tile)
        self.assertTrue(all(not np.array_equal(a,b) for a,b in zip(tiles,tiles[1:])))

    def test_extracted_slice_keeps_black_film_and_scan_gray_values(self):
        pixels=np.zeros((40,40),np.uint8)
        pixels[10:30,10:30]=205
        card=film_texture(pixels)
        self.assertEqual(card[0,0,0],0.)
        self.assertTrue(np.all(card[:,:,1]==1.))
        np.testing.assert_allclose(card[:,:,0],pixels/255.)


if __name__=='__main__':
    unittest.main()
