from pathlib import Path
from subprocess import CalledProcessError
from unittest import TestCase
from unittest.mock import patch
from scripts.package_windows import sign_release, check_payload


class ReleaseTests(TestCase):
    def test_payload_exclusions(self):
        check_payload(["src/main.py", "assets/ClassSense.ico", "runtime/Lib/abc.py"])
        for path in ["DATA/secret", "src/secret.sqlite-wal", "a/settings.json",
                     "src/../record", "docs/archive/prototype.html", "a/lecture_rosters.json"]:
            with self.subTest(path=path), self.assertRaises(RuntimeError):
                check_payload([path])

    @patch("scripts.package_windows.subprocess.run")
    @patch("scripts.package_windows.shutil.which", return_value="signtool.exe")
    def test_sign_and_verify_or_fail(self, lookup, run):
        args = (Path("staged.exe"), "a"*40, "https://timestamp.invalid")
        for cert, timestamp in [(None, args[2]), (args[1], None)]:
            with self.assertRaises(ValueError):
                sign_release(args[0], cert, timestamp)
        run.assert_not_called()
        sign_release(*args)
        self.assertEqual([call.args[0][1] for call in run.call_args_list], ["sign", "verify"])
        self.assertTrue(all(call.kwargs["check"] for call in run.call_args_list))
        run.side_effect = [None, CalledProcessError(1, "verify")]
        with self.assertRaises(CalledProcessError):
            sign_release(*args)

    def test_missing_icon_does_not_block_startup(self):
        import sys
        from tkinter import TclError
        from unittest.mock import Mock
        with patch.object(sys, "path", [str(Path(__file__).resolve().parents[1]/"src"), *sys.path]):
            from ui import set_windows_icon
        root = Mock()
        root.wm_iconbitmap.side_effect = TclError("missing icon")
        with patch.object(sys, "platform", "win32"):
            set_windows_icon(root)
        root.wm_iconbitmap.assert_called_once()
        root.bind_class.assert_not_called()
