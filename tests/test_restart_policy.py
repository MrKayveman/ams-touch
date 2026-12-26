"""Exercise real host shell scripts against a fake Docker CLI, in isolation."""
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import tempfile
import unittest


FAKE_DOCKER = r'''#!/usr/bin/env python3
import json, os, pathlib, sys
a = sys.argv[1:]
root = pathlib.Path(os.environ["MOCK_ROOT"])
with (root / "calls").open("a") as f:
    f.write(json.dumps(a) + "\n")
if a[0] == "compose":
    path = pathlib.Path(a[2])
    args = a[3:]
    values = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line.startswith("export "):
            line = line[7:].strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip()
    if args == ["config", "--environment"]:
        if os.getenv("MOCK_BAD_STAGE") and path.name != "env.local":
            sys.exit(1)
        # Real Compose injects a different plugin socket on each invocation.
        values["DOCKER_CLI_PLUGIN_SOCKET"] = f"/tmp/docker-cli-{os.getpid()}.sock"
        if os.getenv("MOCK_CHANGED_STAGE") and path.name != "env.local":
            values["PELORUS_PASSWORD"] = "changed"
        for k, v in sorted(values.items()):
            print(f"{k}={v}")
    elif args == ["ps", "-a", "-q", "ams-touch"]:
        print(os.getenv("MOCK_TARGET", "bbbb"))
    elif args[0] == "up":
        print("compose-policy=" + values.get("AMS_RESTART_POLICY", "unless-stopped"))
    else:
        sys.exit(2)
elif a[0] == "inspect":
    fmt, name = a[4], a[5]
    if name == "bambustudio":
        if os.getenv("MOCK_UP_MISSING"):
            sys.exit(1)
        if "RestartPolicy" in fmt:
            print(os.getenv("MOCK_ENGINE", "no"))
        elif ".Name" in fmt:
            print("/bambustudio")
        else:
            counter = root / "up-inspections"
            n = int(counter.read_text()) if counter.exists() else 0
            counter.write_text(str(n + 1))
            state = os.getenv("MOCK_UP", "running")
            if n and os.getenv("MOCK_TRANSITION"):
                state = os.environ["MOCK_TRANSITION"]
            print(os.getenv("MOCK_UP_ID", "aaaa"), state)
    elif name == "bbbb":
        if os.getenv("MOCK_AMS_MISSING"):
            sys.exit(1)
        print("bbbb", os.getenv("MOCK_AMS", "exited"), os.getenv("MOCK_AMS_POLICY", "no"), os.getenv("MOCK_SERVICE", "ams-touch"))
    else:
        sys.exit(1)
elif a[0] in ("start", "stop"):
    pass
else:
    sys.exit(2)
'''


class RestartPolicy(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        shutil.copytree(Path(__file__).resolve().parents[1] / "scripts", self.root / "scripts")
        docker = self.root / "docker"
        docker.write_text(FAKE_DOCKER)
        docker.chmod(0o700)
        self.list = self.root / "autostart"
        self.envfile = self.root / "env.local"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("MOCK_", "AMS_RESTART_", "AMS_UNRAID_"))}
        self.env.update(PATH=str(self.root) + ":" + os.environ["PATH"],
                        MOCK_ROOT=str(self.root), AMS_UNRAID_AUTOSTART_FILE=str(self.list))
        self.write_config("follow", "no")

    def write_config(self, mode, policy):
        contents = "# preserve comment\nPELORUS_PASSWORD='not-a-real-password'\n"
        if mode is not None:
            contents += f"AMS_RESTART_MODE={mode}\n"
        if policy is not None:
            contents += f"AMS_RESTART_POLICY={policy}\n"
        self.envfile.write_text(contents)
        self.envfile.chmod(0o600)

    def run_script(self, script="compose-up.sh", **extra):
        (self.root / "calls").unlink(missing_ok=True)
        (self.root / "up-inspections").unlink(missing_ok=True)
        result = subprocess.run(["sh", str(self.root / "scripts" / script), "bambustudio"],
                                cwd=self.root, env={**self.env, **extra},
                                capture_output=True, text=True, timeout=10)
        calls = [json.loads(l) for l in (self.root / "calls").read_text().splitlines()] if (self.root / "calls").exists() else []
        self.assertNotIn("not-a-real-password", result.stdout + result.stderr)
        return result, calls

    def assert_policy(self, policy):
        contents = self.envfile.read_text()
        self.assertEqual(contents.count("AMS_RESTART_POLICY="), 1)
        self.assertIn(f"AMS_RESTART_POLICY={policy}\n", contents)
        self.assertIn("PELORUS_PASSWORD='not-a-real-password'\n", contents)
        self.assertIn("# preserve comment\n", contents)
        self.assertEqual(stat.S_IMODE(self.envfile.stat().st_mode), 0o600)
        self.assertFalse(list(self.root.glob(".env.local.restart.*")))

    def test_unraid_enabled_always_persisted_and_repeated(self):
        self.list.write_text("other 5\nbambustudio 10\n")
        for _ in range(2):
            result, calls = self.run_script()
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assert_policy("always")
            self.assertIn("compose-policy=always", result.stdout)
            self.assertIn(["compose", "--env-file", "env.local", "up", "-d", "--build", "ams-touch"], calls)
        # A plain Compose invocation also resolves to the persisted policy.
        normal = subprocess.run(["docker", "compose", "--env-file", "env.local", "up", "-d"],
                                cwd=self.root, env=self.env, capture_output=True, text=True, check=True)
        self.assertIn("compose-policy=always", normal.stdout)

    def test_unraid_disabled_is_authoritative_even_if_engine_always(self):
        self.write_config("follow", "always")
        self.list.write_text("bambustudio-other 10\n")
        result, _ = self.run_script(MOCK_ENGINE="always")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_policy("no")

    def test_non_unraid_follows_engine(self):
        for engine, desired in [("always", "always"), ("unless-stopped", "unless-stopped"),
                                ("no", "no"), ("on-failure", "no")]:
            with self.subTest(engine=engine):
                result, _ = self.run_script(MOCK_ENGINE=engine)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assert_policy(desired)

    def test_explicit_and_legacy_policy_not_overwritten(self):
        self.list.write_text("bambustudio\n")
        for mode in ("explicit", None):
            for policy in ("no", "always", "unless-stopped", "on-failure:5"):
                with self.subTest(mode=mode, policy=policy):
                    self.write_config(mode, policy)
                    old = self.envfile.read_bytes()
                    result, calls = self.run_script(MOCK_ENGINE="always")
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(self.envfile.read_bytes(), old)
                    self.assertFalse(any(a[0] == "inspect" for a in calls))

    def test_unset_policy_is_created_in_follow_mode(self):
        self.write_config("follow", None)
        result, _ = self.run_script(MOCK_ENGINE="always")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_policy("always")

    def test_invalid_input_configuration_or_staged_validation_no_deploy(self):
        for extra in ({"MOCK_ENGINE": "unknown"}, {"MOCK_UP_MISSING": "1"},
                      {"MOCK_ENGINE": "always", "MOCK_BAD_STAGE": "1"},
                      {"MOCK_ENGINE": "always", "MOCK_CHANGED_STAGE": "1"},
                      {"AMS_RESTART_POLICY": "always"}):
            old = self.envfile.read_bytes()
            result, calls = self.run_script(**extra)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual(self.envfile.read_bytes(), old)
            self.assertFalse(any("up" in a for a in calls))
            self.assertFalse(list(self.root.glob(".env.local.restart.*")))

    def test_live_install_has_no_independent_restart_and_reconciles(self):
        self.write_config("live", "always")
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_policy("no")
        self.assertIn(["compose", "--env-file", "env.local", "up", "--no-start", "--build", "ams-touch"], calls)
        self.assertIn(["start", "bbbb"], calls)

    def test_live_state_matrix(self):
        self.write_config("live", "no")
        for up, ams, expected in [
            ("running", "exited", [["start", "bbbb"]]),
            ("running", "created", [["start", "bbbb"]]),
            ("exited", "running", [["stop", "--time", "10", "bbbb"]]),
            ("created", "running", [["stop", "--time", "10", "bbbb"]]),
            ("running", "running", []), ("exited", "exited", []),
            ("restarting", "running", []), ("paused", "running", []),
            ("running", "restarting", []), ("running", "paused", []),
        ]:
            with self.subTest(up=up, ams=ams):
                result, calls = self.run_script("follow-bambu.sh", MOCK_UP=up, MOCK_AMS=ams)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual([a for a in calls if a[0] in ("start", "stop")], expected)

    def test_live_no_action_when_status_or_target_uncertain(self):
        self.write_config("live", "no")
        for extra in ({"MOCK_UP_MISSING": "1"}, {"MOCK_AMS_MISSING": "1"},
                      {"MOCK_TARGET": ""}, {"MOCK_TARGET": "bbbb\ncccc"},
                      {"MOCK_UP_ID": "bbbb"}, {"MOCK_SERVICE": "other"},
                      {"MOCK_AMS_POLICY": "always"}, {"MOCK_TRANSITION": "exited"}):
            with self.subTest(extra=extra):
                _, calls = self.run_script("follow-bambu.sh", **extra)
                self.assertFalse(any(a[0] in ("start", "stop") for a in calls))

    def test_live_follower_maintenance_marker(self):
        self.write_config("live", "no")
        marker = self.root / ".ams-follow.disabled"
        marker.write_text("disabled\n")
        result, calls = self.run_script("follow-bambu.sh", MOCK_UP="running", MOCK_AMS="exited")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(any(a[0] in ("start", "stop") for a in calls))
        marker.unlink()
        result, calls = self.run_script("follow-bambu.sh", MOCK_UP="running", MOCK_AMS="exited")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(["start", "bbbb"], calls)

    def test_live_follower_disabled_by_mode_or_policy(self):
        for mode, policy in [("explicit", "no"), ("follow", "no"), ("live", "always")]:
            self.write_config(mode, policy)
            _, calls = self.run_script("follow-bambu.sh")
            self.assertFalse(any(a[0] in ("start", "stop") for a in calls))


if __name__ == "__main__":
    unittest.main()
