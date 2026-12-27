"""Exercise the candidate boundary, animation export and real loopback import."""

import hashlib
import http.client
import json
import shutil
import threading
import unittest
from pathlib import Path
from xml.etree import ElementTree as ET

import cv2 as cv
import numpy as np
from app import create_server
from candidate import Review, apply, controls
from pipeline import _translation, analyze, packed
from test_bridge import fixture


def proposal():
    scene = fixture()
    evidence = dict(
        source=dict(pts=[11.0, 11.03, 11.08], width=80, height=40),
        reference=0,
        used=3,
        observations=dict(
            l0=dict(
                motion=dict(
                    type="similarity", values=[[1, 0, 0, 0], [1, 0, 3, 1], [0.98, 0.03, 5, 2]]
                )
            ),
            l1=dict(motion=None),
        ),
    )
    return Review({"scene": scene, "evidence": evidence}), controls(scene)


class ReviewTest(unittest.TestCase):
    def test_first_shot_only_and_deterministic_cv(self):
        frames = np.zeros((5, 144, 192, 3), np.uint8)
        frames[:3, 40:100, 60:100] = (210, 70, 50)
        frames[3:] = 238
        meta = dict(pts=[i / 25 for i in range(5)])
        first = analyze(frames, meta, use_model=False)
        self.assertEqual(first, analyze(frames.copy(), meta, use_model=False))
        self.assertEqual(first["evidence"]["used"], 3)
        self.assertIsNone(first["evidence"]["modelSHA"])
        self.assertIsNone(Review(first).preview(controls(first["scene"]))["animation"])
        with self.assertRaises(ValueError):
            analyze(frames, {"pts": [0]}, use_model=False)

    def test_flow_and_abstention(self):
        image = np.random.default_rng(60).integers(0, 255, (140, 160, 3), np.uint8)
        mask = np.zeros((140, 160), np.uint8)
        mask[28:-28, 28:-28] = 255
        frames = [
            cv.warpAffine(image, np.float32([[1, 0, 2 * i], [0, 1, -i]]), (160, 140))
            for i in range(5)
        ]
        measured = _translation(frames, mask)
        np.testing.assert_allclose(measured["values"][-1], [8, -4], atol=0.15)
        self.assertIsNone(_translation([image] * 3, mask))
        self.assertIsNone(_translation(frames, mask * 0))

    def test_edits_never_replace_geometry(self):
        review, changes = proposal()
        scene = review.result["scene"]
        changes[0]["x"] = 7
        candidate = apply(scene, changes[::-1])
        self.assertEqual(candidate["layers"][1]["x"], 7)
        self.assertEqual(scene["layers"][0]["x"], 3.25)
        for bad in [
            [changes[0]] * 2,
            [dict(changes[0], paths=[]), changes[1]],
            [dict(changes[0], colors=["red", "blue"]), changes[1]],
            [dict(changes[0], x=float("inf")), changes[1]],
        ]:
            with self.assertRaises(ValueError):
                review.preview(bad)

    def test_static_and_motion_are_distinct_and_acceptance_is_one_use(self):
        review, changes = proposal()
        still = review.preview(changes)
        moving = review.preview(changes, include_motion=True)
        self.assertIsNone(review.accepted)
        self.assertNotEqual(still["digest"], moving["digest"])
        root = ET.fromstring(moving["animation"])
        transforms = root.findall(".//{*}animateTransform")
        self.assertEqual([t.get("type") for t in transforms], ["translate", "rotate", "scale"])
        self.assertAlmostEqual(float(transforms[0].get("keyTimes").split(";")[1]), 3 / 13)
        with self.assertRaises(ValueError):
            review.accept(still["ticket"])
        accepted = review.accept(moving["ticket"])
        self.assertTrue(json.loads(accepted["evidence"])["useMotion"])
        self.assertEqual(hashlib.sha256(packed(accepted["document"])).hexdigest(), moving["digest"])
        with self.assertRaises(ValueError):
            review.accept(moving["ticket"])

    def test_bad_or_invisible_motion_does_not_fall_back(self):
        review, changes = proposal()
        ticket = review.preview(changes)["ticket"]
        with self.assertRaises(ValueError):
            review.preview(changes, include_motion="yes")
        with self.assertRaises(ValueError):
            review.accept(ticket)
        changes[0]["opacity"] = 0
        changes[1]["visible"] = True
        with self.assertRaises(ValueError):
            review.preview(changes, include_motion=True)
        self.assertIsNone(review.preview(changes)["animation"])


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.http = create_server(0)
        cls.thread = threading.Thread(target=cls.http.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.http.shutdown()
        cls.http.server_close()
        cls.thread.join(5)

    def send(self, route, data, status=200, **headers):
        c = http.client.HTTPConnection("127.0.0.1", self.http.server_port, timeout=30)
        try:
            raw = isinstance(data, bytes)
            h = {
                "X-SVM-Editor-Request": "1",
                "Content-Type": "application/octet-stream" if raw else "application/json",
            }
            c.request("POST", route, data if raw else packed(data), {**h, **headers})
            r = c.getresponse()
            body = r.read()
            self.assertEqual(r.status, status, body[:200])
            return json.loads(body)
        finally:
            c.close()

    def test_reject_untrusted_or_outdated(self):
        self.send("/analyze", b"x", 403, Origin="https://untrusted.invalid")
        self.send("/example", {}, 403, **{"X-SVM-Editor-Request": "0"})
        self.send("/preview", {"key": "expired"}, 400)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_video_import_and_review_via_http(self):
        video = Path(__file__).resolve().parents[2] / "demo" / "001-group-motion" / "demo.mp4"
        job = self.send("/analyze?start=0.1&count=3&model=0", video.read_bytes())
        self.assertEqual(job["evidence"]["used"], 3)
        self.assertEqual(job["evidence"]["engine"], "CV")
        self.assertEqual(
            job["evidence"]["source"]["sha256"], hashlib.sha256(video.read_bytes()).hexdigest()
        )
        data = dict(key=job["key"], edits=controls(job["scene"]))
        self.send("/studio", data, 400)
        preview = self.send("/preview", data)
        ticket = dict(key=job["key"], ticket=preview["ticket"])
        receipt = self.send("/accept", ticket)
        self.assertEqual(
            hashlib.sha256(receipt["document"].encode()).hexdigest(), preview["digest"]
        )
        self.send("/accept", ticket, 400)
