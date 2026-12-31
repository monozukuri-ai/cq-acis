"""Analytic oracles for bounded UV trims and saved tolerant boundaries."""
from dataclasses import replace
import math
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import cq_acis as a
from cq_acis.cadquery import _Placement
from test_m4_topology import model, raw

N = a.NULL_REF
R = a.EntityRef


def surface_values():
    return (N, b"\x0b", b"\x0f", "exact_spl_sur", 22601, 0, "nubs", 1, 1, 0, 0, 0, 0, 2, 2,
            0., 1, 1., 1, 0., 1, 1., 1,
            0., 0., 0., 2., 0., 0., 0., 3., 0., 2., 3., 0.,
            0., 0, 0, 0, 0, 0, 0, b"\x0b", b"\x0a", 1., b"\x0a", 0.,
            b"\x0a", 1., b"\x0a", 0., 0, b"\x10", b"\x0b", b"\x0b", b"\x0b", b"\x0b")


def pcurve_values(start=(.2, .2), end=(.8, .2)):
    return (N, 0, b"\x0b", b"\x0f", "exp_par_cur", "nubs", 1, 0, 2, 0., 1, 1., 1,
            *start, *end, 0., "spline", b"\x0b", b"\x0f", "ref", 0, b"\x10",
            b"\x0b", b"\x0b", b"\x0b", b"\x0b", b"\x10", 0., 0.)


def cubic_pcurve_values(start=(.2, .2), end=(.8, .2), reverse=False, support_reverse=False):
    # Two independent cubic Bezier segments with an asymmetric knot, both
    # representing UV(t) = start + t*(end-start). Endpoint-only tests cannot
    # establish correct internal knot remapping when the direction is reversed.
    fractions = (0., .1, .2, .3, .3+.7/3, .3+1.4/3, 1.)
    poles = tuple(tuple(a + t*(b-a) for a, b in zip(start, end)) for t in fractions)
    knots = (0., .3, 1.)
    if reverse:
        poles = poles[::-1]
        knots = tuple(-k for k in knots[::-1])
    return (N, 0, b"\x0a" if reverse else b"\x0b", b"\x0f", "exp_par_cur", "nubs", 3, 0, 3,
            *(value for k in knots for value in (k, 3)),
            *(value for p in poles for value in p), 0., "spline",
            b"\x0a" if support_reverse else b"\x0b", b"\x0f", "ref", 0, b"\x10",
            b"\x0b", b"\x0b", b"\x0b", b"\x0b", b"\x10", 0., 0.)


def boundary(spline=False, edge_reversed=False, coedge_reversed=False):
    if spline:
        curve = a.BSplineCurveEntity(raw(0, "intcurve-curve"), N, 2, (0., 1.), (3, 3),
            (a.Vec3(1, 0, 0), a.Vec3(1, 1, 0), a.Vec3(0, 1, 0)),
            (1., math.sqrt(.5), 1.), None, 0.)
        first, last = .2, .8
    else:
        curve = a.EllipseCurveEntity(raw(0, "ellipse-curve"), N, a.Vec3(0, 0, 0),
            a.Vec3(0, 0, 1), a.Vec3(2, 0, 0), 1., None)
        first, last = 0., math.pi / 2
    parameters = (-last, -first) if edge_reversed else (first, last)
    sign = -1 if edge_reversed else 1
    points = [curve.evaluate(sign * t) for t in parameters]
    interval = tuple(sorted((-1 if coedge_reversed else 1) * t for t in parameters))
    return model([
        curve,
        raw(1, "tedge-edge", (N, R(2), parameters[0], R(4), parameters[1], R(6), R(0),
                               b"\x0a" if edge_reversed else b"\x0b", "tangent", 100., 22601, 0)),
        raw(2, "tvertex-vertex", (N, R(1), 1, R(3), -1., 100., 200., 0)),
        a.PointEntity(raw(3, "point"), N, points[0]),
        raw(4, "tvertex-vertex", (N, R(1), 1, R(5), -1., 100., 200., 0)),
        a.PointEntity(raw(5, "point"), N, points[1]),
        raw(6, "tcoedge-coedge", (N, R(6), R(6), N, R(1),
            b"\x0a" if coedge_reversed else b"\x0b", R(7), 0, N, *interval, N, 0, "null_curve", 0)),
        a.LoopEntity(raw(7, "loop"), N, N, R(6), N),
    ])


def polygon_face(uv=((.2, .2), (.8, .2), (.8, .8), (.2, .8)), bounds=(.1, .9, .1, .9), heights=None):
    # heights lifts single vertices off the support, which is the plane z = 0.
    surface = a.BSplineSurfaceEntity(raw(1, "spline-surface"), N, 1, 1,
        (0., 1.), (0., 1.), (2, 2), (2, 2), 2, 2,
        (a.Vec3(0, 0, 0), a.Vec3(2, 0, 0), a.Vec3(0, 3, 0), a.Vec3(2, 3, 0)),
        (1., 1., 1., 1.), False, a.ParameterRange(*bounds[:2]), a.ParameterRange(*bounds[2:]), 0.)
    face = a.FaceEntity(raw(0, "face"), N, N, R(2), N, N, R(1), False, False, None)
    entries = [face, surface, a.LoopEntity(raw(2, "loop"), N, N, R(3), R(0))]
    for i, (u, v) in enumerate(uv):
        j = (i + 1) % len(uv)
        prev = (i - 1) % len(uv)
        base, following = 3 + 5 * i, 3 + 5 * j
        point = a.Vec3(2 * u, 3 * v, heights[i] if heights else 0)
        end = a.Vec3(2 * uv[j][0], 3 * uv[j][1], heights[j] if heights else 0)
        entries.extend([
            a.CoedgeEntity(raw(base, "coedge"), N, R(following), R(3 + 5 * prev), N,
                           R(base + 1), False, R(2), N),
            a.EdgeEntity(raw(base + 1, "edge"), N, R(base + 2), 0., R(following + 2), 1.,
                         R(base), R(base + 4), False, None),
            a.VertexEntity(raw(base + 2, "vertex"), N, R(base + 1), R(base + 3)),
            a.PointEntity(raw(base + 3, "point"), N, point),
            a.StraightCurveEntity(raw(base + 4, "straight-curve"), N, point, end - point, None),
        ])
    return model(entries)


class TolerantBoundaryTests(unittest.TestCase):
    def convert(self, source):
        converter = a.CadQueryConverter(source)
        coedge, = converter._coedges(source.entities[7])
        return converter, converter._edge(coedge, _Placement(None, 1.))

    def test_circle_and_rational_spline_keep_all_four_orientations(self):
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        from OCP.TopAbs import TopAbs_REVERSED
        for spline in (False, True):
            for edge_reversed in (False, True):
                for coedge_reversed in (False, True):
                    with self.subTest(spline=spline, edge=edge_reversed, coedge=coedge_reversed):
                        source = boundary(spline, edge_reversed, coedge_reversed)
                        converter, shape = self.convert(source)
                        self.assertTrue(shape.isValid())
                        self.assertEqual(shape.wrapped.Orientation() == TopAbs_REVERSED,
                                         edge_reversed ^ coedge_reversed)
                        adaptor = BRepAdaptor_Curve(shape.wrapped)
                        for fraction in (0., .25, .5, .75, 1.):
                            t = adaptor.FirstParameter() + fraction * (adaptor.LastParameter() - adaptor.FirstParameter())
                            p = adaptor.Value(t)
                            self.assertAlmostEqual(math.hypot(p.X(), p.Y()), 1. if spline else 2., places=12)
                        if not spline:
                            self.assertAlmostEqual(shape.Length(), math.pi, places=12)
                        self.assertEqual(len(converter.tolerant_boundaries), 1)
                        self.assertLessEqual(converter.tolerant_boundaries[0]["max_endpoint_deviation_mm"], 1e-6)
                        self.assertIsInstance(source.entities[1], a.RawEntity)

    def test_saved_scalars_never_expand_model_precision(self):
        source = boundary()
        point = replace(source.entities[3], location=a.Vec3(2.001, 0, 0))
        changed = replace(source, entities=tuple(point if e.index == 3 else e for e in source.entities))
        with self.assertRaises(a.CadQueryConversionError) as caught:
            self.convert(changed)
        self.assertEqual(caught.exception.code, "geometry.tolerant_endpoint_mismatch")

    def test_tolerant_line_uses_saved_curve_instead_of_fitting_the_vertex_chord(self):
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        for reversed_edge in (False, True):
            source = boundary(edge_reversed=reversed_edge)
            curve = a.StraightCurveEntity(raw(0, "straight-curve"), N,
                                         a.Vec3(4, 5, 6), a.Vec3(2, 0, 0), None)
            params = source.entities[1].values[2], source.entities[1].values[4]
            sign = -1 if reversed_edge else 1
            entries = list(source.entities)
            entries[0] = curve
            entries[3] = replace(entries[3], location=curve.origin+curve.direction*(sign*params[0]))
            entries[5] = replace(entries[5], location=curve.origin+curve.direction*(sign*params[1]))
            source = replace(source, entities=tuple(entries))
            _, shape = self.convert(source)
            self.assertAlmostEqual(shape.Length(), math.pi, places=12)
            adaptor = BRepAdaptor_Curve(shape.wrapped)
            point = adaptor.Value((adaptor.FirstParameter()+adaptor.LastParameter())/2)
            self.assertAlmostEqual(point.X(), 4+math.pi/2, places=12)
            self.assertAlmostEqual(point.Y(), 5., places=12)
            self.assertAlmostEqual(point.Z(), 6., places=12)
            changed = replace(curve, origin=a.Vec3(4.01, 5, 6))
            with self.assertRaises(a.CadQueryConversionError):
                self.convert(replace(source, entities=(changed, *source.entities[1:])))

    def test_extra_turn_wrong_interval_and_broken_topology_are_rejected(self):
        for position, value in [(9, -2 * math.pi), (10, 0.1), (2, N), (12, 1), (13, "intcurve")]:
            source = boundary()
            values = list(source.entities[6].values)
            values[position] = value
            changed = replace(source.entities[6], values=tuple(values))
            with self.subTest(position=position), self.assertRaises(a.CadQueryConversionError):
                self.convert(replace(source, entities=tuple(changed if e.index == 6 else e for e in source.entities)))


class BoundedSurfaceTests(unittest.TestCase):
    def test_bounded_nurbs_face_keeps_public_cube_solid_and_volume(self):
        from pathlib import Path
        source = a.parse_sat_model((Path(__file__).parents[1] / 'corpus/data/ezdxf/cube_sat_700.sat').read_bytes()).as_acis_model()
        plane = next(e for e in source.entities if isinstance(e, a.PlaneSurfaceEntity))
        poles = tuple(plane.origin + plane.u_direction*u + plane.v_direction*v
                      for v in (-1000, 1000) for u in (-1000, 1000))
        surface = a.BSplineSurfaceEntity(plane.raw, plane.pattern, 1, 1, (-1000, 1000), (-1000, 1000),
            (2, 2), (2, 2), 2, 2, poles, (1., 1., 1., 1.), False,
            a.ParameterRange(-900., 900.), a.ParameterRange(-900., 900.), 0.)
        changed = replace(source, entities=tuple(surface if e.index == plane.index else e for e in source.entities))
        converter = a.CadQueryConverter(changed)
        shape, = converter.convert()
        self.assertTrue(shape.isValid())
        self.assertEqual(len(shape.Solids()), 1)
        self.assertAlmostEqual(shape.Volume(), 777**3, delta=1e-5)
        self.assertEqual(len(converter.bounded_surface_faces), 1)

    def test_rectangular_and_diagonal_trims_keep_area_and_orientation(self):
        for uv, area in [(((.2, .2), (.8, .2), (.8, .8), (.2, .8)), 2.16),
                         (((.2, .2), (.8, .2), (.5, .8)), 1.08)]:
            for reverse in (False, True):
                source = polygon_face(uv)
                face = replace(source.entities[0], reversed=reverse)
                converter = a.CadQueryConverter(source)
                shape = converter._face(face, _Placement(None, 1.))
                self.assertTrue(shape.isValid())
                self.assertAlmostEqual(shape.Area(), area, places=9)
                self.assertAlmostEqual(shape.normalAt().z, -1. if reverse else 1., places=9)
                self.assertEqual(len(shape.Edges()), len(uv))
                self.assertEqual(converter.bounded_surface_faces[0]["uv_bounds"], (.1, .9, .1, .9))
                self.assertLessEqual(converter.pcurve_max_deviation, converter.tolerance)

    def test_finite_chart_survives_native_bridge_and_source_ranges(self):
        source = polygon_face()
        self.assertEqual(source.to_native().to_model(), source)
        for bounds in [(None, .9, .1, None), (0., 1., 0., 1.)]:
            source = polygon_face(bounds=bounds)
            shape = a.CadQueryConverter(source)._face(source.entities[0], _Placement(None, 1.))
            self.assertAlmostEqual(shape.Area(), 2.16, places=9)

    def test_face_trims_outside_saved_uv_are_not_clipped(self):
        source = polygon_face(bounds=(.3, .9, .1, .9))
        with self.assertRaises(a.CadQueryConversionError):
            a.CadQueryConverter(source)._face(source.entities[0], _Placement(None, 1.))

    def test_trim_within_the_model_resolution_of_the_saved_range_is_kept(self):
        from types import SimpleNamespace
        from OCP.Geom import Geom_RectangularTrimmedSurface
        from OCP.Geom2d import Geom2d_BezierCurve
        from OCP.TColgp import TColgp_Array1OfPnt2d
        from OCP.gp import gp_Pnt2d

        def trim(*points):
            poles = TColgp_Array1OfPnt2d(1, len(points))
            for i, point in enumerate(points, 1):
                poles.SetValue(i, gp_Pnt2d(*point))
            return Geom2d_BezierCurve(poles)

        source = polygon_face()
        converter = a.CadQueryConverter(source)
        self.assertEqual(converter.tolerance, 1e-6)
        support = converter._bspline_geometry(source.entities[1], _Placement(None, 1.))

        def chart(*bounds):
            return SimpleNamespace(surface=Geom_RectangularTrimmedSurface(support, *bounds),
                                   uv_bounds=bounds, source_surface=1)

        code = "geometry.spline_trim_outside_domain"
        geometry = chart(.1, .9, .1, .9)
        # The support is the plane (2u, 3v, 0): 3e-7 past the range in V is a
        # strip 9e-7 wide, inside the resolution of 1e-6.
        along = trim((.2, .9 + 3e-7), (.8, .9 + 3e-7))
        with self.assertRaises(a.CadQueryConversionError) as caught:
            a.CadQueryConverter._check_uv_trim(along, 0., 1., geometry.uv_bounds, 7)
        self.assertEqual(caught.exception.code, code)
        converter._check_trim_range(along, 0., 1., geometry, 7)
        record, = converter.trim_range_excesses
        self.assertEqual((record["loop"], record["surface"]), (7, 1))
        self.assertEqual(record["uv_excess"][0], 0.)
        self.assertAlmostEqual(record["uv_excess"][1], 3e-7, places=15)
        self.assertAlmostEqual(record["width_mm"], 9e-7, places=13)
        self.assertEqual(record["resolution_mm"], 1e-6)
        # A trim inside the range leaves no record.
        converter._check_trim_range(trim((.2, .9), (.8, .9)), 0., 1., geometry, 7)
        self.assertEqual(len(converter.trim_range_excesses), 1)
        for name, curve, bounds in [
                # 4e-7 in V is a strip 1.2e-6 wide.
                ("wider than the resolution", trim((.2, .9 + 4e-7), (.8, .9 + 4e-7)), (.1, .9, .1, .9)),
                # 3e-7 in U and in V: 6e-7 and 9e-7 at the corner.
                ("both directions add up", trim((.1 - 3e-7, .5), (.5, .9 + 3e-7)), (.1, .9, .1, .9)),
                # Only a control point leaves the range; the box of the strict check counts it.
                ("control point", trim((.2, .2), (.5, .9 + 1e-6), (.8, .2)), (.1, .9, .1, .9)),
                ("past the knots", trim((.2, 1. + 3e-7), (.8, 1. + 3e-7)), (0., 1., 0., 1.))]:
            with self.subTest(name), self.assertRaises(a.CadQueryConversionError) as caught:
                converter._check_trim_range(curve, 0., 1., chart(*bounds), 7)
            self.assertEqual(caught.exception.code, code)
        self.assertEqual(len(converter.trim_range_excesses), 1)

    def test_face_with_a_trim_at_the_edge_of_its_saved_range(self):
        # The apex of the triangle is 4e-7 past the saved range in V: a strip
        # 1.2e-6 mm wide for the apex alone, 7e-7 mm for the trims as OCCT
        # places them on the bounded support.
        triangle = ((.2, .2), (.8, .2), (.5, .8))
        source = polygon_face(triangle, bounds=(.1, .9, .1, .8 - 4e-7))
        converter = a.CadQueryConverter(source)
        shape = converter._face(source.entities[0], _Placement(None, 1.))
        self.assertTrue(shape.isValid())
        self.assertEqual(len(shape.Edges()), 3)
        self.assertAlmostEqual(shape.Area(), 1.08, places=6)
        self.assertEqual(len(converter.trim_range_excesses), 2)
        for record in converter.trim_range_excesses:
            self.assertGreater(record["uv_excess"][1], 1e-10)
            self.assertLessEqual(record["width_mm"], converter.tolerance)
        self.assertLessEqual(converter.pcurve_max_deviation, converter.tolerance)
        # Past the resolution the trim is turned down as before.
        source = polygon_face(triangle, bounds=(.1, .9, .1, .8 - 1e-6))
        with self.assertRaises(a.CadQueryConversionError):
            a.CadQueryConverter(source)._face(source.entities[0], _Placement(None, 1.))

    def test_interior_excursion_cannot_pass_endpoint_only_validation(self):
        from OCP.Geom2d import Geom2d_BezierCurve
        from OCP.TColgp import TColgp_Array1OfPnt2d
        from OCP.gp import gp_Pnt2d
        poles = TColgp_Array1OfPnt2d(1, 3)
        for i, point in enumerate(((.2, .2), (2., .5), (.2, .8)), 1):
            poles.SetValue(i, gp_Pnt2d(*point))
        curve = Geom2d_BezierCurve(poles)
        self.assertGreater(curve.Value(.5).X(), 1.)
        with self.assertRaises(a.CadQueryConversionError) as caught:
            a.CadQueryConverter._check_uv_trim(curve, 0., 1., (0., 1., 0., 1.), 7)
        self.assertEqual(caught.exception.code, "geometry.spline_trim_outside_domain")

    def test_invalid_ranges_are_rejected_in_both_directions(self):
        surface = polygon_face().entities[1]
        for lower, upper in [(-.01, 1.), (0., 1.01), (.5, .5), (.8, .2), (math.nan, 1.), (0., math.inf)]:
            for direction in ("u_range", "v_range"):
                with self.subTest(direction=direction, bounds=(lower, upper)), self.assertRaises(ValueError):
                    replace(surface, **{direction: a.ParameterRange(lower, upper)}).validate()


class SampledTrimTests(unittest.TestCase):
    """Surface parameters sampled along a boundary, where the projector's own curve is not usable."""

    triangle = ((.2, .2), (.8, .2), (.5, .8))

    @staticmethod
    def shifted_projector(u=0., v=0.):
        # OCCT's projector, with its result moved in UV: an approximation that is off.
        from OCP.GeomProjLib import GeomProjLib
        from OCP.gp import gp_Vec2d
        real = GeomProjLib.Curve2d_s

        def project(*arguments):
            pcurve = real(*arguments)
            if pcurve is not None:
                pcurve.Translate(gp_Vec2d(u, v))
            return pcurve
        return patch.object(GeomProjLib, "Curve2d_s", project)

    @staticmethod
    def collapsing_patch():
        # A bilinear patch whose edge u = 1 is the single point (10, 5, 0):
        # there every v gives that point. Across it the patch is 10 (1 - u) wide.
        from OCP.Geom import Geom_BSplineSurface
        from OCP.TColgp import TColgp_Array2OfPnt
        from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal
        from OCP.gp import gp_Pnt
        poles = TColgp_Array2OfPnt(1, 2, 1, 2)
        for (i, j), point in {(1, 1): (0, 0, 0), (1, 2): (0, 10, 0),
                              (2, 1): (10, 5, 0), (2, 2): (10, 5, 0)}.items():
            poles.SetValue(i, j, gp_Pnt(*point))
        knots, multiplicities = TColStd_Array1OfReal(1, 2), TColStd_Array1OfInteger(1, 2)
        for index, knot in enumerate((0., 1.), 1):
            knots.SetValue(index, knot)
            multiplicities.SetValue(index, 2)
        return Geom_BSplineSurface(poles, knots, knots, multiplicities, multiplicities, 1, 1)

    @staticmethod
    def polyline(*points, dimension=2):
        # A degree 1 spline through the points, one span between two of them.
        from OCP.Geom import Geom_BSplineCurve
        from OCP.Geom2d import Geom2d_BSplineCurve
        from OCP.TColgp import TColgp_Array1OfPnt, TColgp_Array1OfPnt2d
        from OCP.TColStd import TColStd_Array1OfInteger, TColStd_Array1OfReal
        from OCP.gp import gp_Pnt, gp_Pnt2d
        poles = (TColgp_Array1OfPnt2d if dimension == 2 else TColgp_Array1OfPnt)(1, len(points))
        knots = TColStd_Array1OfReal(1, len(points))
        multiplicities = TColStd_Array1OfInteger(1, len(points))
        for index, point in enumerate(points, 1):
            poles.SetValue(index, (gp_Pnt2d if dimension == 2 else gp_Pnt)(*point))
            knots.SetValue(index, float(index - 1))
            multiplicities.SetValue(index, 2 if index in (1, len(points)) else 1)
        return (Geom2d_BSplineCurve if dimension == 2 else Geom_BSplineCurve)(poles, knots, multiplicities, 1)

    def test_sample_where_the_support_runs_out_to_a_point_takes_its_free_parameter_from_its_neighbour(self):
        from OCP.Geom import Geom_Line, Geom_TrimmedCurve
        from OCP.gp import gp_Dir, gp_Pnt

        surface = self.collapsing_patch()
        # The boundary is the line v = 0.25 of the patch, to the point and from it.
        for name, start, end in (("to the point", (0, 2.5, 0), (10, 5, 0)),
                                 ("from the point", (10, 5, 0), (0, 2.5, 0))):
            with self.subTest(name):
                length = math.dist(start, end)
                direction = gp_Dir(*((e - s) / length for s, e in zip(start, end)))
                curve = Geom_TrimmedCurve(Geom_Line(gp_Pnt(*start), direction), 0., length)
                pcurve = a.CadQueryConverter._sampled_pcurve(
                    curve, surface, 0., length, (None, None), 1e-6, 33)
                deviation = 0.
                for i in range(401):
                    t = length * i / 400
                    uv = pcurve.Value(t)
                    self.assertAlmostEqual(uv.Y(), .25, places=9)
                    deviation = max(deviation, curve.Value(t).Distance(surface.Value(uv.X(), uv.Y())))
                self.assertLess(deviation, 1e-9)

    def test_control_points_of_sampled_parameters_are_held_to_the_saved_range(self):
        from OCP.Bnd import Bnd_Box2d
        from OCP.BndLib import BndLib_Add2dCurve

        source = polygon_face()
        converter = a.CadQueryConverter(source)
        support = converter._bspline_geometry(source.entities[1], _Placement(None, 1.))
        # A boundary that climbs to the edge v = 0.9 of the saved range and
        # runs along it: (2u, 3v, 0) through (0.2, 0.2), (0.4, 0.9), (0.8, 0.9).
        curve = self.polyline((.4, .6, 0.), (.8, 2.7, 0.), (1.6, 2.7, 0.), dimension=3)
        bounds = (.1, .9, .1, .9)

        def top(pcurve):
            box = Bnd_Box2d()
            BndLib_Add2dCurve.Add_s(pcurve, 0., 2., 0., box)
            box.SetGap(0.)
            return box.Get()[3]

        free = a.CadQueryConverter._sampled_pcurve(curve, support, 0., 2., (None, None), 1e-6, 33)
        held = a.CadQueryConverter._sampled_pcurve(
            curve, support, 0., 2., (None, None), 1e-6, 33, bounds=bounds)
        # The interpolation overshoots the corner of the boundary, past the range.
        overshoot = top(free) - .9
        self.assertGreater(overshoot, 1e-3)
        with self.assertRaises(a.CadQueryConversionError):
            a.CadQueryConverter._check_uv_trim(free, 0., 2., bounds, 7)
        self.assertLessEqual(top(held), .9 + 1e-12)
        a.CadQueryConverter._check_uv_trim(held, 0., 2., bounds, 7)
        # Only the overshoot moved, and no further than it reached.
        moved = max(free.Value(2. * i / 400).Distance(held.Value(2. * i / 400)) for i in range(401))
        self.assertGreater(moved, 0.)
        self.assertLessEqual(moved, overshoot)
        for t in (0., 2.):
            self.assertLess(free.Value(t).Distance(held.Value(t)), 1e-12)
        # A boundary that is itself past the range keeps its excess: the
        # interpolation is held to what the samples reach, here v = 0.9.
        narrow = (.1, .9, .1, .9 - 1e-3)
        past = a.CadQueryConverter._sampled_pcurve(
            curve, support, 0., 2., (None, None), 1e-6, 33, bounds=narrow)
        self.assertAlmostEqual(top(past), .9, places=12)
        with self.assertRaises(a.CadQueryConversionError):
            a.CadQueryConverter._check_uv_trim(past, 0., 2., narrow, 7)
        # A direction that is periodic is left alone: the caller places it by its period.
        turned = a.CadQueryConverter._sampled_pcurve(
            curve, support, 0., 2., (None, 1.), 1e-6, 33, bounds=bounds)
        self.assertAlmostEqual(top(turned), top(free), places=12)

    def test_parameters_sampled_for_a_saved_range_stay_inside_the_knot_domain(self):
        source = polygon_face()
        converter = a.CadQueryConverter(source)
        support = converter._bspline_geometry(source.entities[1], _Placement(None, 1.))
        # A boundary 3e-7 mm outside the edge v = 1 of the support (2u, 3v, 0):
        # past the knots the support has nothing, and its nearest point is on the edge.
        curve = self.polyline((.4, 3. + 3e-7, 0.), (1.6, 3. + 3e-7, 0.), dimension=3)
        whole = (0., 1., 0., 1.)

        def reach(pcurve):
            top, deviation = 0., 0.
            for i in range(101):
                uv = pcurve.Value(i / 100)
                top = max(top, uv.Y())
                deviation = max(deviation, curve.Value(i / 100).Distance(support.Value(uv.X(), uv.Y())))
            return top, deviation

        for name, sample in (
                ("evenly spaced", lambda **bounds: a.CadQueryConverter._sampled_pcurve(
                    curve, support, 0., 1., (None, None), 1e-6, 33, **bounds)),
                ("span by span", lambda **bounds: a.CadQueryConverter._span_sampled_pcurve(
                    curve, support, 0., 1., (None, None), 1e-6, **bounds))):
            with self.subTest(name):
                top, deviation = reach(sample(bounds=whole))
                self.assertLessEqual(top, 1.)
                self.assertAlmostEqual(deviation, 3e-7, places=12)
                converter._check_trim_range(sample(bounds=whole), 0., 1., SimpleNamespace(
                    surface=support, uv_bounds=whole, source_surface=1), 7)
                # Without a range to hold, the parameters are those of the projection, as before.
                top, deviation = reach(sample())
                self.assertAlmostEqual(top, 1. + 1e-7, places=12)
                self.assertLess(deviation, 1e-12)
        self.assertEqual(converter.trim_range_excesses, [])

    def test_span_by_span_parameters_leave_a_boundary_that_ends_on_a_collapsed_edge_to_the_even_samples(self):
        surface = self.collapsing_patch()
        # The line v = 0.25 of the patch, to 1e-7 mm before the point: the
        # patch is 1e-7 mm wide there, so v and its derivative mean nothing.
        end = 1. - 1e-8
        curve = self.polyline((0., 2.5, 0.), (5., 3.75, 0.), (10. * end, 2.5 + 2.5 * end, 0.), dimension=3)
        self.assertIsNone(a.CadQueryConverter._span_sampled_pcurve(
            curve, surface, 0., 2., (None, None), 1e-6))
        pcurve = a.CadQueryConverter._sampled_pcurve(curve, surface, 0., 2., (None, None), 1e-6, 33)
        for i in range(201):
            self.assertAlmostEqual(pcurve.Value(i / 100).Y(), .25, places=6)
        # Away from the point the span by span parameters are used as before.
        short = self.polyline((0., 2.5, 0.), (5., 3.75, 0.), (8., 4.5, 0.), dimension=3)
        self.assertIsNotNone(a.CadQueryConverter._span_sampled_pcurve(
            short, surface, 0., 2., (None, None), 1e-6))

    def test_strip_past_the_saved_range_is_measured_span_by_span(self):
        from types import SimpleNamespace
        from OCP.Geom2d import Geom2d_BezierCurve
        from OCP.TColgp import TColgp_Array1OfPnt2d
        from OCP.gp import gp_Pnt2d

        def line(start, end):
            poles = TColgp_Array1OfPnt2d(1, 2)
            poles.SetValue(1, gp_Pnt2d(*start))
            poles.SetValue(2, gp_Pnt2d(*end))
            return Geom2d_BezierCurve(poles)

        source = polygon_face()
        converter = a.CadQueryConverter(source)
        self.assertEqual(converter.tolerance, 1e-6)
        code = "geometry.spline_trim_outside_domain"
        # The patch is 10 (1 - u) wide. A trim along the edge v = 0.25 of the
        # saved range that leaves it by 5e-4 on its last span, where u is past
        # 0.9999: the strip it enters is at most 5e-7 mm wide there.
        narrowing = SimpleNamespace(surface=self.collapsing_patch(), uv_bounds=(0., 1., 0., .25), source_surface=1)
        trim = self.polyline((0., .25), (.9999, .25), (1., .25 + 5e-4))
        converter._check_trim_range(trim, 0., 2., narrowing, 7)
        record, = converter.trim_range_excesses
        self.assertAlmostEqual(record["uv_excess"][1], 5e-4, places=12)
        self.assertAlmostEqual(record["width_mm"], 5e-7, places=12)
        # The same excess on one span that starts at u = 0: there the strip is 5e-3 mm wide.
        with self.assertRaises(a.CadQueryConversionError) as caught:
            converter._check_trim_range(line((0., .25), (1., .25 + 5e-4)), 0., 1., narrowing, 7)
        self.assertEqual(caught.exception.code, code)
        # A last span that leaves the range further, into a wider strip.
        with self.assertRaises(a.CadQueryConversionError) as caught:
            converter._check_trim_range(
                self.polyline((0., .25), (.9999, .25), (1., .25 + 5e-3)), 0., 2., narrowing, 7)
        self.assertEqual(caught.exception.code, code)
        # On the plane (2u, 3v, 0): 3e-7 past the range in U on one span and in
        # V on another are strips of 6e-7 and 9e-7, each inside the resolution.
        # On one span the two add up to 1.5e-6, as before.
        support = converter._bspline_geometry(source.entities[1], _Placement(None, 1.))
        plane = SimpleNamespace(surface=support, uv_bounds=(.1, .9, .1, .9), source_surface=1)
        converter._check_trim_range(
            self.polyline((.1 - 3e-7, .5), (.3, .7), (.5, .9 + 3e-7)), 0., 2., plane, 7)
        self.assertAlmostEqual(converter.trim_range_excesses[-1]["width_mm"], 9e-7, places=13)
        with self.assertRaises(a.CadQueryConversionError) as caught:
            converter._check_trim_range(line((.1 - 3e-7, .5), (.5, .9 + 3e-7)), 0., 1., plane, 7)
        self.assertEqual(caught.exception.code, code)
        self.assertEqual(len(converter.trim_range_excesses), 2)

    def test_projected_trim_past_the_saved_range_is_replaced_by_sampled_parameters(self):
        # The boundary itself is inside the range: its apex is 1e-9 below the
        # edge v = 0.8 + 1e-9. The projector's curve is 5e-7 past it, a strip
        # 1.5e-6 mm wide, more than the resolution of 1e-6.
        bounds = (.1, .9, .1, .8 + 1e-9)
        source = polygon_face(self.triangle, bounds=bounds)
        converter = a.CadQueryConverter(source)
        with self.shifted_projector(v=5e-7):
            shape = converter._face(source.entities[0], _Placement(None, 1.))
        self.assertTrue(shape.isValid())
        self.assertEqual(len(shape.Edges()), 3)
        self.assertAlmostEqual(shape.Area(), 1.08, places=6)
        self.assertEqual(converter.trim_range_excesses, [])
        self.assertLess(converter.pcurve_max_deviation, 1e-12)
        # A boundary that is itself past the range stops the face as before.
        source = polygon_face(self.triangle, bounds=(.1, .9, .1, .8 - 1e-6))
        with self.shifted_projector(v=5e-7), self.assertRaises(a.CadQueryConversionError) as caught:
            a.CadQueryConverter(source)._face(source.entities[0], _Placement(None, 1.))
        self.assertEqual(caught.exception.code, "geometry.spline_trim_outside_domain")

    def test_sampled_parameters_are_tried_again_under_the_bound_of_a_tolerant_edge(self):
        def face(lift, bound, shift):
            # The apex is lifted off the support; the two edges to it leave
            # the support by up to that height.
            source = polygon_face(self.triangle, heights=(0., 0., lift))
            converter = a.CadQueryConverter(source)

            def saved_bound(coedge, saved, placement):
                if bound is None:
                    return converter.tolerance, None
                return bound, {"edge": coedge.edge.index, "coedge": coedge.index, "limit_mm": bound}

            with self.shifted_projector(u=shift), \
                    patch.object(converter, "_saved_pcurve_tolerance", saved_bound):
                return converter, converter._face(source.entities[0], _Placement(None, 1.))

        # The projector's curve is 2e-5 mm off, outside the bound of 1e-5 of
        # the tolerant edge. The boundary is 3e-6 off the support: outside the
        # resolution of 1e-6 the sampled parameters are first held to, inside
        # the bound of the edge.
        converter, shape = face(3e-6, 1e-5, 1e-5)
        self.assertTrue(shape.isValid())
        self.assertEqual(len(shape.Edges()), 3)
        self.assertAlmostEqual(shape.Area(), 1.08, places=6)
        self.assertAlmostEqual(converter.pcurve_max_deviation, 3e-6, places=9)
        self.assertEqual([record["limit_mm"] for record in converter.source_edge_tolerances], [1e-5, 1e-5])
        self.assertTrue(all(record["max_deviation_mm"] <= 1e-5 for record in converter.source_edge_tolerances))
        for name, lift, bound, code in [
                ("no bound of a tolerant edge", 3e-6, None, "geometry.pcurve_mismatch"),
                ("boundary outside the bound", 2e-5, 1e-5, "geometry.pcurve_projection")]:
            with self.subTest(name), self.assertRaises(a.CadQueryConversionError) as caught:
                face(lift, bound, 1e-5)
            self.assertEqual(caught.exception.code, code)


class SavedPcurveTests(unittest.TestCase):
    def source(self):
        alias = (N, b"\x0b", b"\x0f", "ref", 0, b"\x10", b"\x0b", b"\x0b", b"\x0b", b"\x0b")
        return model([raw(0, "spline-surface", surface_values()),
                      raw(1, "pcurve", pcurve_values()), raw(2, "spline-surface", alias)])

    def test_view_is_bound_to_its_source_surface_and_keeps_raw_record(self):
        source = self.source()
        native = source.to_native()
        view = native.linear_surface_pcurve(1, 2)
        self.assertEqual(view.raw, source.entities[1])
        self.assertEqual(view.support.index, 0)
        self.assertEqual(view.uv_endpoints, ((.2, .2), (.8, .2)))
        self.assertIsInstance(native.resolve_subtype(2).geometry, a.BSplineSurfaceEntity)
        alias = replace(source.entities[2], index=3, values=(N, b"\x0b", b"\x0f", "ref", 2,
                        b"\x10", b"\x0b", b"\x0b", b"\x0b", b"\x0b"))
        wrong = model([*source.entities[:2], raw(2, "spline-surface", surface_values()), alias])
        with self.assertRaisesRegex(a.AcisModelError, "different spline"):
            wrong.to_native().linear_surface_pcurve(1, 3)
        with self.assertRaisesRegex(a.AcisModelError, "different spline"):
            wrong.to_native().spline_surface_pcurve(1, 3)
        self.assertIsNone(model(source.entities, 22600).to_native().linear_surface_pcurve(1, 2))

    def test_incomplete_extended_and_nonfinite_charts_never_return_a_view(self):
        source = self.source()
        values = source.entities[1].values
        variants = [values[:n] for n in range(len(values))]
        variants.append((*values, 0))
        for position, value in [(9, 1.), (10, 2), (13, math.nan), (17, -1.), (29, .1)]:
            changed = list(values)
            changed[position] = value
            variants.append(tuple(changed))
        for changed in variants:
            entries = (source.entities[0], replace(source.entities[1], values=changed), source.entities[2])
            try:
                view = model(entries).to_native().linear_surface_pcurve(1, 2)
            except a.AcisModelError:
                continue
            self.assertIsNone(view)

    def face_with_saved_pcurves(self):
        source = polygon_face()
        entries = list(source.entities)
        entries[1] = replace(entries[1], raw=raw(1, "spline-surface", surface_values()))
        for coedge in [e for e in entries if isinstance(e, a.CoedgeEntity)]:
            edge = entries[coedge.edge.index]
            curve = entries[edge.curve.index]
            entries[curve.index] = a.BSplineCurveEntity(curve.raw, N, 1, (0., 1.), (2, 2),
                (curve.origin, curve.origin + curve.direction), (1., 1.), None, 0.)
            entries[coedge.index] = replace(coedge, pcurve=R(len(entries)))
            start = (curve.origin.x / 2, curve.origin.y / 3)
            end = ((curve.origin.x + curve.direction.x) / 2, (curve.origin.y + curve.direction.y) / 3)
            entries.append(raw(len(entries), "pcurve", pcurve_values(start, end)))
        return replace(source, entities=tuple(entries))

    def test_saved_trims_construct_the_face_without_projecting_and_detect_wrong_uv(self):
        from unittest.mock import patch
        source = self.face_with_saved_pcurves()
        converter = a.CadQueryConverter(source)
        with patch("OCP.GeomProjLib.GeomProjLib.Curve2d_s", side_effect=AssertionError("unexpected projection")):
            shape = converter._face(source.entities[0], _Placement(None, 1.))
        self.assertTrue(shape.isValid())
        self.assertAlmostEqual(shape.Area(), 2.16, places=9)
        self.assertEqual(len(converter.saved_pcurves), 4)
        self.assertTrue(all(p["max_deviation_mm"] <= p["tolerance_mm"] for p in converter.saved_pcurves))
        bad = list(source.entities[-1].values)
        bad[13] += .01
        changed = replace(source, entities=(*source.entities[:-1], replace(source.entities[-1], values=tuple(bad))))
        with self.assertRaises(a.CadQueryConversionError):
            a.CadQueryConverter(changed)._face(changed.entities[0], _Placement(None, 1.))


class SplinePcurveTests(unittest.TestCase):
    def source(self, reverse=False, support_reverse=False):
        source = SavedPcurveTests().face_with_saved_pcurves()
        entries = list(source.entities)
        for pc in source.entities:
            if isinstance(pc, a.RawEntity) and pc.type_name == "pcurve":
                entries[pc.index] = replace(pc, values=cubic_pcurve_values(
                    pc.values[13:15], pc.values[15:17], reverse, support_reverse))
        return replace(source, entities=tuple(entries))

    def test_cubic_knots_and_independent_senses_keep_uv_and_face_area(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        for reverse in (False, True):
            for support_reverse in (False, True):
                with self.subTest(reverse=reverse, support=support_reverse):
                    source = self.source(reverse, support_reverse)
                    converter = a.CadQueryConverter(source)
                    coedge = source.entities[3]
                    view = source.to_native().spline_surface_pcurve(coedge.pcurve, 1)
                    self.assertEqual(view.raw, source.resolve(coedge.pcurve))
                    self.assertEqual(view.parameter_interval, (0., 1.))
                    self.assertEqual(view.multiplicities, (4, 3, 4))
                    self.assertEqual(view.reversed, reverse)
                    self.assertEqual(view.support_reversed, support_reverse)
                    self.assertIsNone(source.to_native().linear_surface_pcurve(coedge.pcurve, 1))
                    for reverse_3d in (False, True):
                        pc, _ = converter._saved_surface_pcurve(
                            coedge, SimpleNamespace(source_surface=1), 2., 7., reverse_3d)
                        for fraction in (0., .1, .3, .5, .7, .9, 1.):
                            uv = pc.Value(2+5*fraction)
                            self.assertAlmostEqual(uv.X(), .2+.6*(1-fraction if reverse_3d else fraction), places=12)
                            self.assertAlmostEqual(uv.Y(), .2, places=12)
                    with patch("OCP.GeomProjLib.GeomProjLib.Curve2d_s", side_effect=AssertionError("projection")):
                        shape = converter._face(source.entities[0], _Placement(None, 1.))
                    self.assertTrue(shape.isValid())
                    self.assertAlmostEqual(shape.Area(), 2.16, places=9)
                    self.assertEqual(len(converter.saved_pcurves), 4)

    def test_unqualified_and_truncated_splines_never_return_a_view(self):
        source = self.source(True, True)
        original = source.entities[-1]
        values = original.values
        variants = [values[:n] for n in range(len(values))] + [(*values, 0)]
        for pos, value in [(2, b"\x09"), (5, "nurbs"), (6, 2), (7, 1), (8, 10**100),
                           (9, math.nan), (10, 2), (11, 0.), (12, 4), (15, math.inf),
                           (29, -1.), (31, b"\x09"), (34, 99), (42, .1)]:
            changed = list(values)
            changed[pos] = value
            variants.append(tuple(changed))
        for changed in variants:
            with self.subTest(values=changed):
                native = replace(source, entities=(*source.entities[:-1], replace(original, values=changed))).to_native()
                try:
                    view = native.spline_surface_pcurve(original.index, 1)
                except a.AcisModelError:
                    continue
                self.assertIsNone(view)
        self.assertIsNone(replace(source, metadata=replace(source.metadata, save_version=22600))
                          .to_native().spline_surface_pcurve(original.index, 1))

    def test_cubic_interior_excursion_rejects_despite_valid_endpoints(self):
        from types import SimpleNamespace
        source = self.source()
        pc = source.entities[-1]
        values = list(pc.values)
        values[17] = 4.  # Interior U control point, endpoints remain in bounds.
        source = replace(source, entities=(*source.entities[:-1], replace(pc, values=tuple(values))))
        converter = a.CadQueryConverter(source)
        coedge = next(e for e in source.entities if isinstance(e, a.CoedgeEntity) and e.pcurve.index == pc.index)
        curve, _ = converter._saved_surface_pcurve(coedge, SimpleNamespace(source_surface=1), 0., 1., False)
        self.assertGreater(curve.Value(.1).X(), .9)
        with self.assertRaises(a.CadQueryConversionError) as caught:
            converter._check_uv_trim(curve, 0., 1., (.1, .9, .1, .9), 2)
        self.assertEqual(caught.exception.code, "geometry.spline_trim_outside_domain")

    def test_inconsistent_curve_sense_cannot_reuse_the_saved_interval(self):
        source = self.source()
        values = list(source.entities[23].values)
        values[2] = b"\x0a"
        source = replace(source, entities=tuple(replace(e, values=tuple(values)) if e.index == 23 else e
                                                for e in source.entities))
        with self.assertRaises(a.CadQueryConversionError) as caught:
            a.CadQueryConverter(source)._face(source.entities[0], _Placement(None, 1.))
        self.assertEqual(caught.exception.code, "geometry.saved_pcurve_parameter_mismatch")


class SavedEdgeToleranceTests(unittest.TestCase):
    def source(self, gap=.001, allowance=.001, units=1.):
        source = SavedPcurveTests().face_with_saved_pcurves()
        entries = list(source.entities)
        for entity in source.entities:
            if isinstance(entity, a.BSplineCurveEntity):
                entries[entity.index] = replace(entity, poles=tuple(p+a.Vec3(0, 0, gap) for p in entity.poles))
            elif isinstance(entity, a.PointEntity):
                entries[entity.index] = replace(entity, location=entity.location+a.Vec3(0, 0, gap))
            elif isinstance(entity, a.EdgeEntity):
                entries[entity.index] = raw(entity.index, "tedge-edge", (N, entity.start_vertex, 0.,
                    entity.end_vertex, 1., entity.coedge, entity.curve, b"\x0b", "tangent", allowance, 22601, 0))
            elif isinstance(entity, a.CoedgeEntity):
                entries[entity.index] = raw(entity.index, "tcoedge-coedge", (N, entity.next_coedge,
                    entity.previous_coedge, entity.partner_coedge, entity.edge, b"\x0b", entity.loop,
                    0, entity.pcurve, 0., 1., N, 0, "null_curve", 0))
        return replace(source, entities=tuple(entries), metadata=replace(source.metadata, units_mm=units))

    def test_local_bound_scales_but_source_curves_vertices_and_model_resolution_stay_fixed(self):
        from OCP.BRepAdaptor import BRepAdaptor_Curve
        from OCP.BRep import BRep_Tool
        for units in (1., 10.):
            source = self.source(units=units)
            original = source.to_native().to_model()
            converter = a.CadQueryConverter(source)
            shape = converter._face(source.entities[0], _Placement(None, units))
            self.assertTrue(shape.isValid())
            self.assertEqual(source, original)
            self.assertEqual(converter.tolerance, 1e-6*units)
            self.assertEqual(len(converter.source_edge_tolerances), 4)
            self.assertAlmostEqual(shape.Area(), 2.16*units**2, places=7)
            for row in converter.source_edge_tolerances:
                self.assertAlmostEqual(row['limit_mm'], .001001*units, places=12)
                self.assertAlmostEqual(row['max_deviation_mm'], .001*units, places=12)
            for edge in shape.Edges():
                curve = BRepAdaptor_Curve(edge.wrapped)
                for t in (0., .25, .5, .75, 1.):
                    self.assertAlmostEqual(curve.Value(t).Z(), .001*units, places=12)
                self.assertAlmostEqual(BRep_Tool.Tolerance_s(edge.wrapped), .001001*units, places=12)
            for vertex in shape.Vertices():
                self.assertAlmostEqual(vertex.Center().z, .001*units, places=12)

    def test_underreported_edge_bound_or_ordinary_topology_remains_rejected(self):
        ordinary = SavedPcurveTests().face_with_saved_pcurves()
        for variant in ('underreported', 'ordinary_coedge', 'ordinary_edge', 'projected', 'huge_fit'):
            source = self.source(allowance=.0001 if variant in ('underreported', 'huge_fit') else .001)
            entries = list(source.entities)
            if variant in ('ordinary_coedge', 'ordinary_edge'):
                index = 3 if variant == 'ordinary_coedge' else 4
                entries[index] = ordinary.entities[index]
            elif variant == 'projected':
                values = list(entries[3].values)
                values[8] = N
                entries[3] = replace(entries[3], values=tuple(values))
            elif variant == 'huge_fit':
                values = list(entries[23].values)
                values[17] = 100.
                entries[23] = replace(entries[23], values=tuple(values))
            source = replace(source, entities=tuple(entries))
            with self.subTest(variant=variant), self.assertRaises(a.CadQueryConversionError) as caught:
                a.CadQueryConverter(source)._face(source.entities[0], _Placement(None, 1.))
            self.assertEqual(caught.exception.code, 'geometry.pcurve_projection' if variant == 'projected'
                             else 'geometry.pcurve_mismatch')

    def test_large_edge_bound_cannot_expand_finite_uv_domain(self):
        source = self.source(allowance=100.)
        values = list(source.entities[23].values)
        values[13] = 1.1
        source = replace(source, entities=tuple(replace(e, values=tuple(values)) if e.index == 23 else e
                                                for e in source.entities))
        with self.assertRaises(a.CadQueryConversionError) as caught:
            a.CadQueryConverter(source)._face(source.entities[0], _Placement(None, 1.))
        self.assertEqual(caught.exception.code, 'geometry.spline_trim_outside_domain')

    def test_similarity_transform_scales_bound_and_shear_rejects_local_allowance(self):
        transform = a.TransformEntity(raw(27, 'transform'),
            (0., 1., 0., -1., 0., 0., 0., 0., 1., 10., 20., 30.), 3., True, False, False)
        source = self.source(units=10.)
        converter = a.CadQueryConverter(source)
        shape = converter._face(source.entities[0], _Placement(transform, 10.))
        self.assertTrue(shape.isValid())
        self.assertAlmostEqual(shape.Area(), 2.16*30**2, places=6)
        for row in converter.source_edge_tolerances:
            self.assertAlmostEqual(row['scale_to_mm'], 30.)
            self.assertAlmostEqual(row['saved_deviation_mm'], .03)
            self.assertAlmostEqual(row['limit_mm'], .03001)
        shear = replace(transform, matrix_values=(1., 0., 0., .1, 1., 0., 0., 0., 1., 0., 0., 0.), sheared=True)
        with self.assertRaises(a.CadQueryConversionError) as caught:
            a.CadQueryConverter(source)._face(source.entities[0], _Placement(shear, 10.))
        self.assertEqual(caught.exception.code, 'geometry.tolerant_transform_unsupported')

    def test_only_one_original_resolution_is_added_to_the_saved_bound(self):
        for gap, accepted in ((.0010005, True), (.001002, False)):
            source = self.source(gap=gap)
            converter = a.CadQueryConverter(source)
            if accepted:
                self.assertTrue(converter._face(source.entities[0], _Placement(None, 1.)).isValid())
            else:
                with self.assertRaises(a.CadQueryConversionError) as caught:
                    converter._face(source.entities[0], _Placement(None, 1.))
                self.assertEqual(caught.exception.code, 'geometry.pcurve_mismatch')


if __name__ == "__main__":
    unittest.main()
