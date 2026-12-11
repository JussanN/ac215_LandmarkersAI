"""Exercise the real launcher with local substitutes for Docker and the Cloud SDK."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
LAUNCHER = ROOT / "scripts" / "m4-compose.sh"


@unittest.skipUnless(os.name == "posix" and shutil.which("bash"), "requires a POSIX Bash test host")
class ComposeLauncherTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.bin = self.work / "bin"
        self.bin.mkdir()
        self.env = {"PATH": f"{self.bin}:{os.defpath}", "HOME": str(self.work)}

        # Record each Docker argument separately so paths with spaces stay testable.
        self.stub(
            "docker",
            'printf "%s\\n" "$@" > "$HOME/docker.args"\nprintf "%s" "${LANDMARKERS_ADC_FILE:-}" > "$HOME/mount"',
        )
        self.stub("gcloud", 'echo "Unexpected cloud lookup" >&2; exit 95')
        self.stub("python3", 'printf "%s\\n" "$@" > "$HOME/python.args"')

    def stub(self, name, body):
        command = self.bin / name
        command.write_text("#!/bin/sh\nset -eu\n" + body + "\n", encoding="utf-8")
        command.chmod(0o755)

    def launch(self, *args, **extra):
        return subprocess.run(
            ["bash", str(LAUNCHER), *args],
            cwd=self.work,
            env={**self.env, **extra},
            text=True,
            capture_output=True,
            timeout=10,
        )

    def docker_args(self):
        return (self.work / "docker.args").read_text().splitlines()

    def test_lifecycle_commands_work_without_cloud_sdk_or_adc(self):
        # The Windows fallback would call gcloud if a lifecycle command entered startup.
        self.stub("uname", "echo MINGW64_NT")
        for command, expected in {
            "status": ["ps", "-a"],
            "logs": ["logs", "--follow"],
            "down": ["down"],
            "config": ["config", "--services"],
        }.items():
            with self.subTest(command=command):
                response = self.launch(command)
                self.assertEqual(response.returncode, 0, response.stderr)
                self.assertEqual(
                    self.docker_args(),
                    [
                        "compose",
                        "-p",
                        "landmarkers-ms4",
                        "-f",
                        str(ROOT / "docker-compose.yml"),
                        *expected,
                    ],
                )
                self.assertFalse((self.work / "python.args").exists())

    def test_missing_adc_prevents_startup_before_build_or_refresh(self):
        response = self.launch("up", LANDMARKERS_ADC_FILE="missing.json")
        self.assertNotEqual(response.returncode, 0)
        self.assertIn("ADC file", response.stderr)
        self.assertFalse((self.work / "docker.args").exists())
        self.assertFalse((self.work / "python.args").exists())

    def test_relative_adc_override_reaches_compose_during_detached_startup(self):
        fixture = self.work / "example adc.json"
        fixture.write_text("{}", encoding="utf-8")
        response = self.launch("up", "-d", LANDMARKERS_ADC_FILE=fixture.name, M4_ADC_FILE="unused")
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual((self.work / "mount").read_text(), str(fixture.resolve()))
        self.assertEqual(self.docker_args()[-3:], ["up", "--build", "--wait"])
        self.assertEqual(
            (self.work / "python.args").read_text().splitlines(), ["scripts/ms4-desk/classifier_schema.py", "--refresh"]
        )

    def test_git_bash_startup_normalizes_cloud_sdk_directory(self):
        self.stub("uname", "echo MINGW64_NT")
        self.stub("gcloud", 'printf "C:/Example User/gcloud\\r\\n"')
        self.stub(
            "cygpath",
            '[ "$1" = "-au" ]\n'
            '[ "$2" = "C:/Example User/gcloud/application_default_credentials.json" ]\n'
            'echo "$HOME/application_default_credentials.json"',
        )
        fixture = self.work / "application_default_credentials.json"
        fixture.write_text("{}", encoding="utf-8")
        response = self.launch("up")
        self.assertEqual(response.returncode, 0, response.stderr)
        self.assertEqual((self.work / "mount").read_text(), str(fixture))
        self.assertEqual(self.docker_args()[-2:], ["up", "--build"])
