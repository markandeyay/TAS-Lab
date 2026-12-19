import contextlib
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from taslab.cli import main
from taslab.evidence import BEST, RESULT
from taslab.games import GAMES
from taslab.search import ALGORITHMS

ROOT = Path(__file__).resolve().parent.parent


def cli(*argv):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(list(argv))
    return code, out.getvalue(), err.getvalue()


class CliTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.out = str(Path(self.dir.name) / "run")

    def test_demo_runs_searches_verifies_and_reports_ground_truth(self):
        code, out, _ = cli("demo", "--game", "causeway/gates", "--algorithm", "hill_climb",
                           "--budget", "200000", "--out", self.out)
        self.assertEqual(code, 0)
        self.assertIn("The reference movie reaches the goal in 48 frames.", out)
        self.assertIn("Verdict: verified, 19 frames faster than the reference.", out)
        self.assertNotIn("not checked", out)
        self.assertIn("The search found an optimal movie.", out)
        self.assertLess(out.index("2. Search"), out.index("3. Independent verification"))
        self.assertLess(out.index("3. Independent verification"), out.index("pass  claim is readable"))

    def test_demo_reports_the_gap_when_the_optimum_is_not_found(self):
        code, out, _ = cli("demo", "--game", "causeway/tour", "--algorithm", "scan",
                           "--budget", "200000", "--out", self.out)
        self.assertEqual(code, 0)
        self.assertIn("The best movie found is 26 frames from optimal.", out)

    def test_run_then_verify_then_replay(self):
        self.assertEqual(cli("run", "--game", "causeway/sprint", "--algorithm", "hill_climb",
                             "--budget", "50000", "--out", self.out)[0], 0)
        self.assertEqual(cli("verify", self.out)[0], 0)
        code, out, _ = cli("replay", str(Path(self.out) / BEST), "--game", "causeway/sprint")
        self.assertEqual(code, 0)
        self.assertIn("goal reached after 15 frames", out)

    def test_verify_exits_nonzero_on_a_refuted_claim(self):
        cli("run", "--game", "causeway/sprint", "--algorithm", "scan", "--budget", "50000", "--out", self.out)
        result = Path(self.out) / RESULT
        claim = json.loads(result.read_bytes())
        claim["improvement"] += 1
        result.write_text(json.dumps(claim), encoding="utf-8")
        code, out, _ = cli("verify", self.out)
        self.assertEqual(code, 1)
        self.assertIn("FAIL  improvement equals the difference of the replayed times", out)
        self.assertIn("Verdict: refuted.", out)

    def test_replay_of_a_movie_that_does_not_finish_exits_nonzero(self):
        movie = Path(self.dir.name) / "idle.movie"
        movie.write_bytes(b"taslab-movie 1\n0\n0\n")
        code, out, _ = cli("replay", str(movie), "--game", "causeway/sprint")
        self.assertEqual(code, 1)
        self.assertIn("goal not reached", out)
        movie.write_bytes(b"not a movie\n")
        self.assertEqual(cli("replay", str(movie))[0], 2)

    def test_errors_are_reported_without_a_traceback(self):
        blocker = Path(self.dir.name) / "a-file"
        blocker.write_text("x")
        for argv in (["run", "--game", "nope", "--out", self.out],
                     ["run", "--algorithm", "nope", "--out", self.out],
                     ["run", "--budget", "3", "--out", self.out],
                     ["run", "--workers", "0", "--out", self.out],
                     ["run", "--out", str(blocker)],
                     ["bench", "--seeds", "0"],
                     ["bench", "--algorithm", "nope"],
                     ["--plugin", "no_such_module_anywhere", "games"],
                     ["optimum", "--game", "nope"]):
            code, _, err = cli(*argv)
            self.assertEqual(code, 2, argv)
            self.assertTrue(err.startswith("error: "), err)
            self.assertNotIn("Traceback", err)
        self.assertFalse(Path(self.out).exists())

    def test_a_corrupt_journal_is_an_error_not_a_traceback(self):
        cli("run", "--game", "causeway/sprint", "--algorithm", "scan", "--budget", "50000", "--out", self.out)
        with (Path(self.out) / "journal.jsonl").open("ab") as journal:
            journal.write(b"garbage\n")
        code, _, err = cli("run", "--game", "causeway/sprint", "--algorithm", "scan", "--budget", "50000",
                           "--out", self.out)
        self.assertEqual(code, 2)
        self.assertIn("malformed", err)
        self.assertEqual(cli("verify", self.out)[0], 1)

    def test_tracebacks_are_available_on_request(self):
        import os
        from unittest import mock
        with mock.patch.dict(os.environ, {"TASLAB_TRACEBACK": "1"}):
            with self.assertRaises(KeyError):
                cli("optimum", "--game", "nope")

    def test_verify_movies_only_says_what_it_did_not_check(self):
        cli("run", "--game", "causeway/sprint", "--algorithm", "hill_climb", "--budget", "50000", "--out", self.out)
        (Path(self.out) / "journal.jsonl").unlink()
        self.assertEqual(cli("verify", self.out)[0], 1)
        code, out, _ = cli("verify", "--movies-only", self.out)
        self.assertEqual(code, 0)
        self.assertIn("The journal was not checked.", out)

    def test_the_installed_command_finds_plugins_in_the_working_directory(self):
        import os
        code = ("import sys; sys.path[:] = [p for p in sys.path if p not in ('', '.', %r)]; "
                "from taslab.cli import main; sys.exit(main(['--plugin', 'examples.custom_game', 'games']))" % str(ROOT))
        env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
        done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, env=env)
        self.assertEqual(done.returncode, 0, done.stderr)
        self.assertIn("counter/45", done.stdout)

    def test_resuming_with_another_spec_is_an_error(self):
        cli("run", "--game", "causeway/sprint", "--algorithm", "scan", "--budget", "50000", "--out", self.out)
        code, _, err = cli("run", "--game", "causeway/sprint", "--algorithm", "scan", "--budget", "50001",
                           "--out", self.out)
        self.assertEqual(code, 2)
        self.assertIn("different experiment", err)

    def test_listing_commands(self):
        code, out, _ = cli("games")
        self.assertEqual(code, 0)
        self.assertEqual(len(out.splitlines()), len(GAMES))
        code, out, _ = cli("optimum", "--game", "causeway/tour")
        self.assertEqual(code, 0)
        self.assertIn("fewer than 75 frames", out)
        code, out, _ = cli("bench", "--game", "causeway/sprint", "--budget", "20000", "--seeds", "2",
                           "--json", str(Path(self.dir.name) / "rows.json"))
        self.assertEqual(code, 0)
        rows = json.loads((Path(self.dir.name) / "rows.json").read_text())
        self.assertEqual(len(rows), 2 * len(ALGORITHMS))

    def test_module_entry_point(self):
        done = subprocess.run([sys.executable, "-m", "taslab", "--version"], capture_output=True, text=True,
                              cwd=ROOT, env=_env())
        self.assertEqual(done.returncode, 0)
        self.assertTrue(done.stdout.startswith("taslab "))


class ExampleTests(unittest.TestCase):
    """The examples in examples/ are documentation; they must keep working."""

    def run_cli(self, *argv):
        return subprocess.run([sys.executable, "-m", "taslab", *argv], capture_output=True, text=True,
                              cwd=ROOT, env=_env())

    def test_custom_game_is_searchable_and_verifiable(self):
        with tempfile.TemporaryDirectory() as directory:
            done = self.run_cli("--plugin", "examples.custom_game", "demo", "--game", "counter/45",
                                "--budget", "20000", "--out", directory)
            self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
            self.assertIn("The reference movie reaches the goal in 45 frames.", done.stdout)
            self.assertIn("Verdict: verified", done.stdout)
            self.assertIn("cannot be reached in fewer than 9 frames", done.stdout)
            self.assertIn("The search found an optimal movie.", done.stdout)
            # Without the plugin the verifier does not know the game, and says so.
            self.assertEqual(self.run_cli("verify", directory).returncode, 1)

    def test_custom_game_honors_the_environment_contract(self):
        sys.path.insert(0, str(ROOT))
        try:
            from examples import custom_game
        finally:
            sys.path.remove(str(ROOT))
        from taslab.environment import Environment
        from taslab.replay import check_determinism, check_snapshots
        game = GAMES["counter/45"]
        try:
            self.assertIsInstance(game.make(), Environment)
            check_determinism(game.make, game.reference())
            check_snapshots(game.make, game.reference(), every=3)
            self.assertEqual(custom_game.optimum(45), 9)
        finally:
            del GAMES["counter/45"]

    def test_custom_algorithm_runs_and_is_reproducible(self):
        heads = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as directory:
                done = self.run_cli("--plugin", "examples.custom_algorithm", "run", "--game", "causeway/gates",
                                    "--algorithm", "restart_descent", "--budget", "150000", "--out", directory)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)
                heads.append(json.loads((Path(directory) / RESULT).read_bytes())["journal_head"])
                self.assertEqual(self.run_cli("verify", directory).returncode, 0)
        self.assertEqual(heads[0], heads[1])


def _env():
    import os
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "src"), str(ROOT)] + ([env["PYTHONPATH"]] if env.get("PYTHONPATH") else []))
    return env


if __name__ == "__main__":
    unittest.main()
