"""Closed groups of faces that touch along an edge are sewn one by one.

Two blocks that touch along an edge are saved in one shell, and the edge has
four coedges. The bodies here are written as SAT text: axis-aligned boxes in
one shell, where boxes that share an edge share one edge entity.
"""
from __future__ import annotations

import importlib.util
import os
from pathlib import Path
import subprocess
import sys
import unittest

import cq_acis as a
from cq_acis.cadquery import CadQueryConverter

ROOT = Path(__file__).resolve().parents[1]
CADQUERY_AVAILABLE = importlib.util.find_spec("cadquery") is not None

HEADER = (
    "700 0 1 0 \n"
    "@7 cq-acis @8 ACIS 7.0 @24 Thu Jan 01 00:00:00 2027 \n"
    "1 9.9999999999999995e-007 1e-010 \n"
)
# Corners of a box: bit 0 is x, bit 1 is y, bit 2 is z. Each face lists its
# corners counter-clockwise seen from outside, its outward normal and a u direction.
BOX_FACES = (
    ((0, 2, 3, 1), (0, 0, -1), (1, 0, 0)),
    ((4, 5, 7, 6), (0, 0, 1), (1, 0, 0)),
    ((0, 1, 5, 4), (0, -1, 0), (1, 0, 0)),
    ((2, 6, 7, 3), (0, 1, 0), (1, 0, 0)),
    ((0, 4, 6, 2), (-1, 0, 0), (0, 1, 0)),
    ((1, 3, 7, 5), (1, 0, 0), (0, 1, 0)),
)
SIZE = 10.0


def box(x: int, y: int) -> tuple[float, ...]:
    """A cube of SIZE mm whose lower corner is at (x, y, 0) cubes."""
    return (x * SIZE, y * SIZE, 0.0, (x + 1) * SIZE, (y + 1) * SIZE, SIZE)


# Four cubes around an empty cell: each touches the next along one vertical edge.
RING = (box(0, 0), box(1, 1), box(2, 0), box(1, -1))


def boxes_sat(boxes, *, inside_out=(), walls=(), partners=None) -> str:
    """SAT text of one body with one shell that holds ``boxes``.

    ``inside_out`` lists the boxes whose faces point inwards. ``walls`` adds
    rectangles, each given by four corners, that belong to no box.
    ``partners`` may rewrite the partner fields: it receives the coedges of
    every edge that has a partner ring, edge by edge, and the coedge that each
    partner field names, and returns the fields to write.
    """
    records: list[str | None] = []

    def add(text: str | None = None) -> int:
        records.append(text)
        return len(records) - 1

    body, lump, shell = add(), add(), add()
    points: dict[tuple, int] = {}
    vertices: dict[tuple, int] = {}
    vertex_edge: dict[int, int] = {}
    edges: dict[tuple, dict] = {}
    faces: list[dict] = []

    def add_face(corners, normal, u_direction) -> None:
        face = {"index": add(), "loop": add(), "surface": add(), "coedges": []}
        records[face["surface"]] = (
            "plane-surface $-1 -1 $-1 "
            + " ".join(repr(float(v)) for v in (*corners[0], *normal, *u_direction))
            + " forward_v I I I I #"
        )
        for position, start in enumerate(corners):
            end = corners[(position + 1) % len(corners)]
            key = (min(start, end), max(start, end))
            edge = edges.get(key)
            if edge is None:
                edge = edges[key] = {"index": add(), "curve": add(), "coedges": []}
                for point in key:
                    if point not in vertices:
                        points[point] = add()
                        vertices[point] = add()
                        vertex_edge[vertices[point]] = edge["index"]
            coedge = {"index": add(), "edge": key, "forward": key[0] == start}
            edge["coedges"].append(coedge["index"])
            face["coedges"].append(coedge)
        faces.append(face)

    for number, (x0, y0, z0, x1, y1, z1) in enumerate(boxes):
        corners = [
            (x1 if i & 1 else x0, y1 if i & 2 else y0, z1 if i & 4 else z0) for i in range(8)
        ]
        for ring, normal, u_direction in BOX_FACES:
            if number in inside_out:
                # The normal points into the box and the loop runs the other way.
                ring, normal = ring[::-1], tuple(-v for v in normal)
            add_face([corners[i] for i in ring], normal, u_direction)
    for corners, normal, u_direction in walls:
        add_face(list(corners), normal, u_direction)

    rings = [tuple(edge["coedges"]) for edge in edges.values() if len(edge["coedges"]) > 1]
    partner_of = {c: ring[(i + 1) % len(ring)] for ring in rings for i, c in enumerate(ring)}
    if partners is not None:
        partner_of = partners(rings, partner_of)
    records[body] = f"body $-1 -1 $-1 ${lump} $-1 $-1 #"
    records[lump] = f"lump $-1 -1 $-1 $-1 ${shell} ${body} #"
    records[shell] = f"shell $-1 -1 $-1 $-1 $-1 ${faces[0]['index']} $-1 ${lump} #"
    for position, face in enumerate(faces):
        following = faces[position + 1]["index"] if position + 1 < len(faces) else -1
        records[face["index"]] = (
            f"face $-1 -1 $-1 ${following} ${face['loop']} ${shell} $-1 ${face['surface']} "
            "forward single #"
        )
        records[face["loop"]] = (
            f"loop $-1 -1 $-1 $-1 ${face['coedges'][0]['index']} ${face['index']} #"
        )
        count = len(face["coedges"])
        for at, coedge in enumerate(face["coedges"]):
            sense = "forward" if coedge["forward"] else "reversed"
            records[coedge["index"]] = (
                f"coedge $-1 -1 $-1 ${face['coedges'][(at + 1) % count]['index']} "
                f"${face['coedges'][at - 1]['index']} ${partner_of.get(coedge['index'], -1)} "
                f"${edges[coedge['edge']]['index']} {sense} ${face['loop']} $-1 #"
            )
    for (start, end), edge in edges.items():
        length = sum((b - c) ** 2 for b, c in zip(end, start)) ** 0.5
        direction = tuple((b - c) / length for b, c in zip(end, start))
        records[edge["index"]] = (
            f"edge $-1 -1 $-1 ${vertices[start]} 0 ${vertices[end]} {length!r} "
            f"${edge['coedges'][0]} ${edge['curve']} forward @7 unknown #"
        )
        records[edge["curve"]] = (
            "straight-curve $-1 -1 $-1 "
            + " ".join(repr(float(v)) for v in (*start, *direction))
            + " I I #"
        )
    for point, index in points.items():
        records[index] = "point $-1 -1 $-1 " + " ".join(repr(float(v)) for v in point) + " #"
    for point, index in vertices.items():
        records[index] = f"vertex $-1 -1 $-1 ${vertex_edge[index]} ${points[point]} #"
    return HEADER + "\n".join(records) + "\nEnd-of-ACIS-data \n"


def shell_faces(converter, model):
    """The body, the shell and the faces of the one shell of a model written by ``boxes_sat``."""
    body, = model.bodies()
    lump = model.resolve(body.lump)
    shell = model.resolve(lump.shell)
    faces = converter._linked_entities(shell.face, a.FaceEntity, "next_face", context="faces")
    return body, shell, faces


def outcome(converter, body):
    """What converting a body gives: the sorted volumes of its solids, or the error code."""
    try:
        shape = converter.convert_body(body)
    except a.CadQueryConversionError as error:
        return error.code
    return sorted(round(solid.Volume(), 6) for solid in shape.Solids())


# Walls that share the edge where the first two cubes of RING touch, one on
# each side of it and each on a face of one of the cubes. Their other three
# edges are free.
WALL_EDGE = ((SIZE, SIZE, 0.0), (SIZE, SIZE, SIZE))
WALL = ((*WALL_EDGE, (2 * SIZE, SIZE, SIZE), (2 * SIZE, SIZE, 0.0)), (0, 1, 0), (1, 0, 0))
OTHER_WALL = ((*WALL_EDGE, (0.0, SIZE, SIZE), (0.0, SIZE, 0.0)), (0, -1, 0), (1, 0, 0))


@unittest.skipUnless(CADQUERY_AVAILABLE, "CadQuery is not installed")
class TestEdgeContactShells(unittest.TestCase):
    def convert(self, text: str):
        model = a.parse_sat_model(text.encode("ascii"))
        converter = CadQueryConverter(model)
        body, shell, faces = shell_faces(converter, model)
        return converter, body, shell, faces

    def test_two_boxes_that_share_an_edge_become_two_solids(self):
        converter, body, shell, faces = self.convert(boxes_sat(RING[:2]))
        shape = converter.convert_body(body)
        self.assertTrue(shape.isValid())
        self.assertEqual([round(s.Volume(), 6) for s in shape.Solids()], [SIZE**3] * 2)
        for solid in shape.Solids():
            self.assertTrue(solid.isValid())
            self.assertEqual(len(solid.Faces()), 6)
        self.assertEqual(converter.split_shells,
                         [{"shell": shell.index, "faces": 12, "groups": [6, 6]}])

    def test_a_ring_of_four_boxes_becomes_four_solids(self):
        converter, body, shell, faces = self.convert(boxes_sat(RING))
        shape = converter.convert_body(body)
        self.assertTrue(shape.isValid())
        self.assertEqual([round(s.Volume(), 6) for s in shape.Solids()], [SIZE**3] * 4)
        self.assertEqual(converter.split_shells,
                         [{"shell": shell.index, "faces": 24, "groups": [6, 6, 6, 6]}])
        # Every face of the result still names the source face it was built from.
        sources = converter.source_faces(shape)
        self.assertEqual(sorted(sources.values()), sorted(face.index for face in faces))
        # The closure checks number the closed shells of the source shell in order.
        self.assertEqual([check["component"] for check in converter.shell_closure_checks],
                         [0, 1, 2, 3])

    def test_the_result_is_the_same_in_every_process(self):
        # The solids that sewing the whole shell gave depended on the
        # addresses of the shapes, which change from process to process.
        code = (
            "import sys; sys.path.insert(0, sys.argv[1]);"
            "import test_edge_contact_shells as t, cq_acis as a;"
            "from cq_acis.cadquery import CadQueryConverter;"
            "model = a.parse_sat_model(t.boxes_sat(t.RING).encode('ascii'));"
            "converter = CadQueryConverter(model);"
            "print(t.outcome(converter, model.bodies()[0]))"
        )
        environment = dict(os.environ)
        environment["PYTHONPATH"] = os.pathsep.join(
            [str(ROOT / "src"), environment.get("PYTHONPATH", "")])
        results = set()
        for _ in range(3):
            done = subprocess.run(
                [sys.executable, "-c", code, str(Path(__file__).parent)],
                env=environment, check=False, capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, done.stderr)
            results.add(done.stdout.strip())
        self.assertEqual(results, {str([SIZE**3] * 4)})

    def test_a_shell_without_such_an_edge_is_sewn_whole(self):
        converter, body, shell, faces = self.convert(boxes_sat(RING[:1]))
        self.assertIsNone(converter._edge_contact_groups(faces))
        shape = converter.convert_body(body)
        self.assertEqual(round(shape.Volume(), 6), SIZE**3)
        self.assertEqual(converter.split_shells, [])

    def test_groups_keep_the_order_of_the_source_faces(self):
        converter, body, shell, faces = self.convert(boxes_sat(RING))
        groups = converter._edge_contact_groups(faces)
        self.assertEqual([[face.index for face in group] for group in groups],
                         [[face.index for face in faces[n:n + 6]] for n in range(0, 24, 6)])

    def test_a_partner_outside_the_faces_leaves_the_shell_whole(self):
        converter, body, shell, faces = self.convert(boxes_sat(RING[:2]))
        # The faces of the first box alone: two coedges of the shared edge are not among them.
        self.assertIsNone(converter._edge_contact_groups(faces[:6]))

    def test_a_face_alone_at_the_shared_edge_leaves_the_shell_whole(self):
        # One wall joins no group through an edge with two coedges: it is a
        # group of its own with one coedge at the shared edge.
        converter, body, shell, faces = self.convert(boxes_sat(RING[:2], walls=(WALL,)))
        self.assertIsNone(converter._edge_contact_groups(faces))
        # A second wall is another group with one coedge there.
        converter, body, shell, faces = self.convert(boxes_sat(RING[:2], walls=(WALL, OTHER_WALL)))
        self.assertIsNone(converter._edge_contact_groups(faces))

    def test_groups_that_do_not_close_are_given_up_without_a_trace(self):
        converter, body, shell, faces = self.convert(boxes_sat(RING[:2]))
        placement = converter._body_placement(body)
        built = [(face.index, converter._face(face, placement)) for face in faces]
        # The first box closes; the five faces given as a second group do not.
        groups = [tuple(faces[:6]), tuple(faces[6:11]), tuple(faces[11:])]
        self.assertIsNone(converter._split_components(shell, faces, groups, built))
        self.assertEqual(converter._sewn_faces, [])
        self.assertEqual(converter.shell_closure_checks, [])
        self.assertEqual(converter.resewn_shells, [])
        self.assertEqual(converter.split_shells, [])
        # The groups that the shell really has are kept.
        groups = converter._edge_contact_groups(faces)
        self.assertEqual(len(converter._split_components(shell, faces, groups, built)), 2)
        self.assertEqual(len(converter._sewn_faces), 12)

    def test_a_group_that_cannot_be_checked_leaves_the_result_as_it_was(self):
        text = boxes_sat(RING[:2])
        converter, body, shell, faces = self.convert(text)
        checked = converter._closed_components

        def fails_on_a_group(shell, group, result, first_component=0):
            if len(group) < len(faces):
                raise RuntimeError("not a conversion error")
            return checked(shell, group, result, first_component)

        converter._closed_components = fails_on_a_group
        plain, plain_body, _, _ = self.convert(text)
        plain._edge_contact_groups = lambda faces: None
        self.assertEqual(outcome(converter, body), outcome(plain, plain_body))
        self.assertEqual(converter.split_shells, [])
        self.assertEqual(len(converter._sewn_faces), len(plain._sewn_faces))
        self.assertEqual(converter.shell_closure_checks, plain.shell_closure_checks)

    def test_a_group_that_encloses_no_volume_leaves_the_result_as_it_was(self):
        text = boxes_sat(RING[:2], inside_out={1})
        converter, body, shell, faces = self.convert(text)
        self.assertEqual([len(group) for group in converter._edge_contact_groups(faces)], [6, 6])
        plain, plain_body, _, _ = self.convert(text)
        plain._edge_contact_groups = lambda faces: None
        self.assertEqual(outcome(converter, body), outcome(plain, plain_body))
        self.assertEqual(converter.split_shells, [])
        self.assertEqual(len(converter._sewn_faces), len(plain._sewn_faces))
        self.assertEqual(converter.shell_closure_checks, plain.shell_closure_checks)

    def test_partner_rings_that_do_not_close_on_one_edge_leave_the_shell_whole(self):
        def back_into_the_ring(rings, fields):
            # The last coedge of the shared edge names the second instead of the first.
            ring, = (ring for ring in rings if len(ring) > 2)
            return {**fields, ring[-1]: ring[1]}

        converter, body, shell, faces = self.convert(
            boxes_sat(RING[:2], partners=back_into_the_ring))
        self.assertIsNone(converter._edge_contact_groups(faces))

        def across_two_edges(rings, fields):
            # An edge of the first box and an edge of the second, each with two
            # coedges, are linked into one ring of four. Two of its coedges are
            # in each box, as at the edge that the boxes share.
            pairs = [ring for ring in rings if len(ring) == 2]
            (a0, a1), (b0, b1) = pairs[0], pairs[-1]
            return {**fields, a0: b0, b0: a1, a1: b1, b1: a0}

        converter, body, shell, faces = self.convert(
            boxes_sat(RING[:2], partners=across_two_edges))
        self.assertIsNone(converter._edge_contact_groups(faces))

    def test_a_loop_that_cannot_be_walked_leaves_the_shell_whole(self):
        converter, body, shell, faces = self.convert(boxes_sat(RING[:2]))

        def broken(loop):
            raise a.CadQueryConversionError("loop has no coedge")

        converter._coedges = broken
        self.assertIsNone(converter._edge_contact_groups(faces))


if __name__ == "__main__":
    unittest.main()
