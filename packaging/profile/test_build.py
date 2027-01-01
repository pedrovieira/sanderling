"""Run with python3 packaging/profile/test_build.py. The Linux config check uses the pinned nightly."""
import os
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import build
from build import archive_name


GNU = "x86_64-unknown-linux-gnu"
MSVC = "x86_64-pc-windows-msvc"
ARM = "aarch64-unknown-linux-gnu"
SHARED = "often.profdata.xz"
LINUX = "linux.profdata.xz"
WINDOWS = "windows.profdata.xz"


def select(*args, platform="linux", host=GNU, target=None, output=b'{"build":{"jobs":1}}'):
    with patch.object(sys, "platform", platform), patch.dict(os.environ), \
            patch.object(build, "compiler_hosts", return_value=[host] if host else []), \
            patch("subprocess.check_output", return_value=output):
        if target is None:
            os.environ.pop("CARGO_BUILD_TARGET", None)
        else:
            os.environ["CARGO_BUILD_TARGET"] = target
        return archive_name(args)


class ProfileSelection(unittest.TestCase):
    def test_native_linux(self):
        self.assertEqual(select("--profile", "preview"), LINUX)
        self.assertEqual(select("--target", GNU), LINUX)
        self.assertEqual(select("--target=" + GNU, target=ARM), LINUX)
        self.assertEqual(select(output=b'{"build":{"target":["x86_64-unknown-linux-gnu"]}}'), LINUX)

    def test_other_or_ambiguous_linux_target(self):
        self.assertEqual(select(host=ARM), SHARED)
        self.assertEqual(select("--target", GNU, host=ARM), SHARED)
        self.assertEqual(select("--target", ARM, target=GNU), SHARED)
        self.assertEqual(select("--target=x86_64-unknown-linux-musl"), SHARED)
        self.assertEqual(select("--target=" + MSVC), SHARED)
        self.assertEqual(select("--target", GNU, "--target=" + ARM), SHARED)
        self.assertEqual(select(host=None), SHARED)
        for output in (b"", b"{}", b'{"build":null}', b'{"build":{}}', b'{"build":{"target":[]}}'):
            self.assertEqual(select(output=output), SHARED)

    @unittest.skipUnless(sys.platform == "linux", "Linux profile selection")
    def test_cargo_configuration(self):
        # Stay under rust-toolchain.toml and let Cargo discover the parent config itself.
        with TemporaryDirectory(dir=build.top) as folder, patch.dict(os.environ):
            root = Path(folder)
            child = root / "app"
            child.mkdir()
            config = root / ".cargo"
            config.mkdir()
            os.environ["CARGO_HOME"] = str(root / "home")
            os.environ.pop("CARGO_BUILD_TARGET", None)
            with patch.object(build, "top", child), patch.object(build, "compiler_hosts", return_value=[GNU]):
                self.assertEqual(archive_name([]), LINUX)
                (config / "config.toml").write_text('include = ["target.toml"]\n')
                inherited = config / "target.toml"
                inherited.write_text(f'build.target = "{ARM}"\n')
                self.assertEqual(archive_name([]), SHARED)
                self.assertEqual(archive_name(["--target", GNU]), LINUX)
                self.assertEqual(archive_name(["--config", f'build.target="{GNU}"']), LINUX)
                os.environ["CARGO_BUILD_TARGET"] = GNU
                self.assertEqual(archive_name([]), LINUX)
                self.assertEqual(archive_name([f'--config=build.target="{ARM}"']), SHARED)
                os.environ["CARGO_BUILD_TARGET"] = ARM
                self.assertEqual(archive_name([]), SHARED)
                del os.environ["CARGO_BUILD_TARGET"]
                inherited.write_text(f'build.target = ["{GNU}"]\n')
                self.assertEqual(archive_name([]), LINUX)
                inherited.write_text(f'build.target = ["{GNU}", "{ARM}"]\n')
                self.assertEqual(archive_name([]), SHARED)
                inherited.write_text("invalid config\n")
                self.assertEqual(archive_name([]), SHARED)

    def test_other_platforms(self):
        self.assertEqual(select(platform="darwin", host="aarch64-apple-darwin"), SHARED)
        self.assertEqual(select("--target", GNU, platform="darwin"), SHARED)
        self.assertEqual(select(platform="win32", host=MSVC), WINDOWS)
        self.assertEqual(select(platform="win32", target=MSVC), WINDOWS)
        self.assertEqual(select("--target=" + MSVC, platform="win32"), WINDOWS)
        self.assertEqual(select("--target", GNU, platform="win32", host=MSVC), SHARED)
        self.assertEqual(select("--target", MSVC, "--target", ARM, platform="win32"), SHARED)


class CompilerWrapper(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "linux", "Linux executor profile")
    def test_profiles_and_fingerprints(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            wrapper = root / "wrapper"
            subprocess.run(["rustc", "--edition=2024", build.here / "wrapper.rs", "-o", wrapper], check=True)
            probe = root / "probe.py"
            probe.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n")
            common, executor = root / "common", root / "executor"
            common.write_bytes(b"general")
            executor.write_bytes(b"first")
            environment = dict(os.environ, PROFILE_USE=str(common), PROFILE_EXECUTOR_USE=str(executor))
            environment.pop("PROFILE_RECORD", None)

            def invoke(*args):
                return subprocess.check_output([wrapper, sys.executable, probe, *args], env=environment, text=True)

            for name in ("j8framework", "script", "j8executor"):
                flags = json.loads(invoke("--crate-name", name))
                self.assertEqual([f for f in flags if f.startswith("-Cprofile-use=")],
                                 ["-Cprofile-use=" + str(executor if name == "j8executor" else common)])
            initial = invoke("-vV").splitlines()
            executor.write_bytes(b"second")
            changed = invoke("-vV").splitlines()
            self.assertEqual(initial[:-1], changed[:-1])
            self.assertNotEqual(initial[-1], changed[-1])
            common.write_bytes(b"shared update")
            self.assertNotEqual(changed[-2], invoke("-vV").splitlines()[-2])
            del environment["PROFILE_EXECUTOR_USE"]
            self.assertIn("-Cprofile-use=" + str(common), json.loads(invoke("--crate-name", "j8executor")))
            self.assertEqual(len(invoke("-vV").splitlines()), len(initial) - 1)


if __name__ == "__main__":
    unittest.main()
