"""Run with python3 packaging/profile/test_build.py. No compiler or Cargo needed."""
import os
import sys
import unittest
from unittest.mock import patch

from build import archive_name


GNU = "x86_64-unknown-linux-gnu"
MSVC = "x86_64-pc-windows-msvc"
ARM = "aarch64-unknown-linux-gnu"
SHARED = "often.profdata.xz"
LINUX = "linux.profdata.xz"
WINDOWS = "windows.profdata.xz"


def select(*args, platform="linux", host=GNU, target=""):
    version = f"rustc test\nhost: {host}\n" if host else "rustc test\n"
    with patch.object(sys, "platform", platform), patch.dict(os.environ, CARGO_BUILD_TARGET=target), \
            patch("subprocess.check_output", return_value=version):
        return archive_name(args)


class ProfileSelection(unittest.TestCase):
    def test_native_linux(self):
        self.assertEqual(select("--profile", "preview"), LINUX)
        self.assertEqual(select("--target", GNU), LINUX)
        self.assertEqual(select("--target=" + GNU, target=ARM), LINUX)
        self.assertEqual(select(target=GNU), LINUX)

    def test_other_or_ambiguous_linux_target(self):
        self.assertEqual(select(host=ARM), SHARED)
        self.assertEqual(select("--target", GNU, host=ARM), SHARED)
        self.assertEqual(select("--target", ARM, target=GNU), SHARED)
        self.assertEqual(select(target="x86_64-unknown-linux-musl"), SHARED)
        self.assertEqual(select("--target=" + MSVC), SHARED)
        self.assertEqual(select("--target", GNU, "--target=" + ARM), SHARED)
        self.assertEqual(select("--config", "cross.toml"), SHARED)
        self.assertEqual(select("--config=build.target='aarch64-unknown-linux-gnu'"), SHARED)
        self.assertEqual(select(host=None), SHARED)

    def test_other_platforms(self):
        self.assertEqual(select(platform="darwin", host="aarch64-apple-darwin"), SHARED)
        self.assertEqual(select("--target", GNU, platform="darwin"), SHARED)
        self.assertEqual(select(platform="win32", host=MSVC), WINDOWS)
        self.assertEqual(select("--target=" + MSVC, platform="win32"), WINDOWS)
        self.assertEqual(select("--target", GNU, platform="win32", host=MSVC), SHARED)
        self.assertEqual(select("--target", MSVC, "--target", ARM, platform="win32"), SHARED)


if __name__ == "__main__":
    unittest.main()
