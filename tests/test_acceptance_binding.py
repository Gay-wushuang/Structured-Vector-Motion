from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from tools.acceptance import cli, fixtures, stages
from tools.acceptance.util import (
    REPO_ROOT,
    AcceptanceError,
    CandidateBinding,
)

GIT = shutil.which("git")


def _git(root: Path, *arguments: str) -> str:
    completed = subprocess.run(
        ["git", *arguments],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode != 0:
        raise AssertionError(f"git {' '.join(arguments)} failed: {completed.stderr.strip()}")
    return completed.stdout.strip()


def _init_repository(root: Path) -> str:
    root.mkdir(parents=True)
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "acceptance@example.invalid")
    _git(root, "config", "user.name", "Acceptance")
    (root / "tracked.txt").write_text("one\n", encoding="utf-8")
    _git(root, "add", "tracked.txt")
    _git(root, "commit", "-q", "-m", "base")
    return _git(root, "rev-parse", "HEAD")


def _different_sha(head: str) -> str:
    return ("0" if head[0] != "0" else "1") + head[1:]


@unittest.skipUnless(GIT, "git is required for candidate binding tests")
class CandidateBindingSecurityTest(unittest.TestCase):
    def setUp(self) -> None:
        self._temporary = tempfile.TemporaryDirectory()
        self.repository = Path(self._temporary.name) / "repository"
        self.head = _init_repository(self.repository)

    def tearDown(self) -> None:
        self._temporary.cleanup()

    def test_clean_worktree_resolves_the_real_head(self) -> None:
        binding = CandidateBinding.resolve(root=self.repository, require_clean=True)
        self.assertEqual(binding.candidate_sha, self.head)
        self.assertEqual(binding.head_sha, self.head)
        self.assertFalse(binding.worktree_dirty)
        self.assertEqual(binding.source, "git")
        self.assertTrue(binding.to_json()["head_sha"] == self.head)

    def test_explicit_sha_must_equal_head(self) -> None:
        binding = CandidateBinding.resolve(
            explicit=self.head, root=self.repository, require_clean=True
        )
        self.assertEqual(binding.candidate_sha, self.head)
        self.assertEqual(binding.source, "explicit")
        self.assertFalse(binding.worktree_dirty)
        with self.assertRaises(AcceptanceError):
            CandidateBinding.resolve(explicit=_different_sha(self.head), root=self.repository)

    def test_illegal_sha_is_rejected(self) -> None:
        for value in (
            "",
            "abc",
            "HEAD",
            "A" * 40,
            "g" * 40,
            self.head[:12],
            f" {self.head}x ",
        ):
            with self.subTest(value=value), self.assertRaises(AcceptanceError):
                CandidateBinding.resolve(explicit=value, root=self.repository)

    def test_dirty_tracked_worktree_blocks_require_clean(self) -> None:
        (self.repository / "tracked.txt").write_text("two\n", encoding="utf-8")
        binding = CandidateBinding.resolve(root=self.repository)
        self.assertTrue(binding.worktree_dirty)
        with self.assertRaises(AcceptanceError):
            CandidateBinding.resolve(root=self.repository, require_clean=True)

    def test_untracked_file_blocks_require_clean(self) -> None:
        (self.repository / "untracked.txt").write_text("new\n", encoding="utf-8")
        binding = CandidateBinding.resolve(root=self.repository)
        self.assertTrue(binding.worktree_dirty)
        with self.assertRaises(AcceptanceError):
            CandidateBinding.resolve(root=self.repository, require_clean=True)

    def test_explicit_sha_cannot_bypass_a_dirty_worktree(self) -> None:
        (self.repository / "tracked.txt").write_text("dirty\n", encoding="utf-8")
        with self.assertRaises(AcceptanceError):
            CandidateBinding.resolve(explicit=self.head, root=self.repository, require_clean=True)
        binding = CandidateBinding.resolve(explicit=self.head, root=self.repository)
        self.assertTrue(binding.worktree_dirty)

    def test_unverifiable_repository_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with self.assertRaises(AcceptanceError):
                CandidateBinding.resolve(root=root)
            with self.assertRaises(AcceptanceError):
                CandidateBinding.resolve(explicit=self.head, root=root)

    def test_stale_binding_is_rejected(self) -> None:
        binding = CandidateBinding.resolve(root=self.repository)
        (self.repository / "tracked.txt").write_text("changed\n", encoding="utf-8")
        with self.assertRaises(AcceptanceError):
            binding.verify(root=self.repository)

    def test_hand_built_binding_is_reverified_against_head(self) -> None:
        binding = CandidateBinding(self.head, None, "explicit")
        verified = binding.verify(root=self.repository, require_clean=True)
        self.assertEqual(verified.head_sha, self.head)
        self.assertFalse(verified.worktree_dirty)
        wrong = CandidateBinding(_different_sha(self.head), False, "explicit")
        with self.assertRaises(AcceptanceError):
            wrong.verify(root=self.repository)

    def test_produce_rejects_dirty_explicit_binding(self) -> None:
        (self.repository / "tracked.txt").write_text("dirty\n", encoding="utf-8")
        binding = CandidateBinding(self.head, None, "explicit")
        with tempfile.TemporaryDirectory() as temporary:
            manifest = fixtures.build_dataset("A", "dev", Path(temporary) / "fixtures")
            with self.assertRaises(AcceptanceError):
                stages.produce(
                    manifest,
                    Path(temporary) / "run",
                    candidate=binding,
                    repo_root=self.repository,
                    require_clean=True,
                )

    def test_produce_and_score_must_share_the_candidate(self) -> None:
        (self.repository / "tracked.txt").write_text("two\n", encoding="utf-8")
        _git(self.repository, "commit", "-qam", "second")
        second = _git(self.repository, "rev-parse", "HEAD")
        self.assertNotEqual(second, self.head)
        _git(self.repository, "checkout", "-q", self.head)
        first_binding = CandidateBinding.resolve(root=self.repository)
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            manifest = fixtures.build_dataset("A", "dev", root / "fixtures")
            stages.produce(
                manifest,
                root / "run",
                candidate=first_binding,
                repo_root=self.repository,
            )
            _git(self.repository, "checkout", "-q", second)
            second_binding = CandidateBinding.resolve(root=self.repository)
            report = stages.score(
                manifest,
                root / "run",
                root / "report.json",
                candidate=second_binding,
                repo_root=self.repository,
            )
        self.assertEqual(report["aggregate"]["status"], "BLOCKED")
        self.assertTrue(
            any("candidate_sha mismatch" in issue for issue in report["binding_issues"])
        )
        self.assertEqual(report["candidate_sha"], second_binding.candidate_sha)
        self.assertEqual(report["producer_candidate_sha"], first_binding.candidate_sha)

    def test_cli_illegal_sha_returns_blocked(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = io.StringIO()
            with redirect_stdout(output):
                code = cli.domain_main(
                    "A",
                    [
                        "--manifest",
                        str(Path(temporary) / "missing.json"),
                        "--produce-only",
                        "--output",
                        str(Path(temporary) / "run"),
                        "--candidate-sha",
                        "not-a-commit",
                    ],
                )
            self.assertEqual(code, 2)
            self.assertIn("BLOCKED", output.getvalue())

    def test_cli_explicit_sha_that_differs_from_head_returns_blocked(self) -> None:
        head = _git(REPO_ROOT, "rev-parse", "HEAD")
        with tempfile.TemporaryDirectory() as temporary:
            output = io.StringIO()
            with redirect_stdout(output):
                code = cli.domain_main(
                    "A",
                    [
                        "--manifest",
                        str(Path(temporary) / "missing.json"),
                        "--produce-only",
                        "--output",
                        str(Path(temporary) / "run"),
                        "--candidate-sha",
                        _different_sha(head),
                    ],
                )
            self.assertEqual(code, 2)
            self.assertIn("BLOCKED", output.getvalue())


if __name__ == "__main__":
    unittest.main()
