"""Offline unit tests. Set P3421W_INPUT for tests with a local Dell download."""

import io
import os
import tempfile
import unittest
import zlib
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from p3421w import firmware as fw
from p3421w import scaler
from p3421w.__main__ import main, save_new


class UnitTests(unittest.TestCase):
    def test_crc_and_sums(self):
        # Independent CRC-32 check vector with init=0, xorout=0 and no reflection.
        self.assertEqual(fw.crc32_msb(b"123456789"), 0x89A1897F)
        self.assertEqual(fw.sum16(bytes([255]) * 258), 254)

    def test_geometry(self):
        for source in ((1920, 1080), (2560, 1440), (1280, 720)):
            self.assertEqual(scaler.fit(source), (440, 0, 2560, 1440))
        self.assertEqual(scaler.fit((1280, 1024)), (820, 0, 1800, 1440))
        self.assertEqual(scaler.fit((1024, 768)), (760, 0, 1920, 1440))
        self.assertEqual(scaler.fit((3440, 1440)), (0, 0, 3440, 1440))
        self.assertEqual(scaler.fit((1862, 1046)), (436, 0, 2560, 1440))

    def test_inflate_rejects_excess_truncation_and_data_after_end(self):
        sample = b"hello" * 50
        stream = zlib.compress(sample)
        self.assertEqual(fw.inflate(stream, len(sample), 15), sample)
        for data, size in [
            (stream, 100),
            (stream, 251),
            (stream[:-1], 250),
            (stream + b"x", 250),
        ]:
            with (
                self.subTest(size=size, length=len(data)),
                self.assertRaises(ValueError),
            ):
                fw.inflate(data, size, 15)

    def test_hash_before_extraction_or_editing(self):
        with (
            patch.object(fw, "inflate") as inflate,
            patch.object(scaler, "edit") as edit,
        ):
            for data in (b"", bytes(fw.PKG_SIZE), bytes(fw.UPG_SIZE)):
                with self.subTest(size=len(data)), self.assertRaises(ValueError):
                    fw.build(data)
            inflate.assert_not_called()
            edit.assert_not_called()

    def test_invalid_cli_input_writes_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            src = Path(folder) / "wrong.UPG"
            src.write_bytes(b"short")
            dest = Path(folder) / "out.UPG"
            for args in (
                ["check", str(src)],
                ["build", str(src), "-o", str(dest)],
                ["verify", str(src)],
            ):
                with self.subTest(command=args[0]), redirect_stderr(io.StringIO()):
                    self.assertEqual(main(args), 1)
            self.assertEqual(list(Path(folder).iterdir()), [src])

    def test_refuse_unverified_output(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "out.UPG"
            with self.assertRaises(ValueError):
                save_new(dest, b"unknown")
            self.assertFalse(dest.exists())

    def test_output_never_overwrites(self):
        sample = b"example for file handling"
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(fw, "PATCHED_SHA256", fw.sha256(sample)),
        ):
            dest = Path(folder) / "out.UPG"
            with self.assertRaises(ValueError):
                save_new(dest.with_suffix(".txt"), sample)
            save_new(dest, sample)
            self.assertEqual(dest.read_bytes(), sample)
            dest.write_bytes(b"keep me")
            with self.assertRaises(FileExistsError):
                save_new(dest, sample)
            self.assertEqual(dest.read_bytes(), b"keep me")

    def test_dangling_symlink(self):
        with tempfile.TemporaryDirectory() as folder:
            dest = Path(folder) / "out.UPG"
            try:
                dest.symlink_to(Path(folder) / "missing")
            except (OSError, NotImplementedError):
                self.skipTest("Symlinks unavailable")
            with self.assertRaises(FileExistsError):
                save_new(dest, b"test")
            self.assertTrue(dest.is_symlink())
            self.assertFalse(dest.exists())

    def test_interrupted_write_or_failed_link_leaves_no_output(self):
        sample = b"example for file handling"
        with (
            tempfile.TemporaryDirectory() as folder,
            patch.object(fw, "PATCHED_SHA256", fw.sha256(sample)),
        ):
            for operation in ("os.link", "os.fsync"):
                with (
                    self.subTest(operation=operation),
                    patch(operation, side_effect=OSError),
                ):
                    with self.assertRaises(OSError):
                        save_new(Path(folder) / "out.UPG", sample)
                    self.assertEqual(list(Path(folder).iterdir()), [])


@unittest.skipUnless(
    os.getenv("P3421W_INPUT"), "set P3421W_INPUT to Dell's .pkg or .UPG"
)
class FirmwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.path = Path(os.environ["P3421W_INPUT"])
        cls.source = fw.read_file(cls.path)
        cls.stock = fw.stock_image(cls.source)
        cls.result, cls.counts = fw.build(cls.source)

    def test_exact_result(self):
        self.assertEqual(fw.sha256(self.stock), fw.STOCK_SHA256)
        self.assertEqual(fw.sha256(self.result), fw.PATCHED_SHA256)
        self.assertEqual(len(self.result), len(self.stock))
        self.assertEqual(self.counts, (378, 14, 9))
        self.assertEqual(fw.sum16(self.stock), 0x5793)
        self.assertEqual(fw.sum16(self.result), 0xE236)
        self.assertEqual(fw.read_file(self.path), self.source)
        if os.getenv("P3421W_REFERENCE"):
            self.assertEqual(
                self.result, fw.read_file(Path(os.environ["P3421W_REFERENCE"]))
            )

    def test_only_intended_edits(self):
        stock, out = self.stock, self.result
        self.assertEqual(stock[fw.TRAILER : fw.CRC], out[fw.TRAILER : fw.CRC])
        self.assertEqual(stock[272 : fw.COMPONENT], out[272 : fw.COMPONENT])
        self.assertEqual(fw.crc32_msb(out[fw.COMPONENT : fw.CRC + 4]), 0)
        old = zlib.decompress(stock[fw.STREAM : fw.TRAILER], -15)
        new = fw.verify(out)
        edits = {i for i, (a, b) in enumerate(zip(old, new)) if a != b}
        self.assertEqual(len(edits), 19)
        self.assertLessEqual(
            edits, set(range(0x5B1D0, 0x5B1DE)) | set(range(0x5B1E5, 0x5B1EB))
        )

    def test_corruption_rejected(self):
        for pos in (
            0,
            8,
            fw.RECORD + 62,
            fw.HEADER + 20,
            fw.STREAM,
            fw.TRAILER,
            fw.END - 1,
            fw.CRC,
            -1,
        ):
            with self.subTest(offset=pos):
                for image, operation in (
                    (self.stock, fw.build),
                    (self.result, fw.verify),
                ):
                    damaged = bytearray(image)
                    damaged[pos] ^= 1
                    with self.assertRaises(ValueError):
                        operation(bytes(damaged))
        with self.assertRaisesRegex(ValueError, "Already patched"):
            fw.build(self.result)
        with self.assertRaises(ValueError):
            fw.verify(self.stock)

    def test_wrong_compressor_output_rejected(self):
        # Even a correctly sized result cannot pass without the full-file hash.
        with (
            patch.object(fw, "_pack", return_value=self.stock[fw.STREAM : fw.TRAILER]),
            self.assertRaises(ValueError),
        ):
            fw.build(self.stock)

    def test_cli(self):
        with tempfile.TemporaryDirectory() as folder, redirect_stdout(io.StringIO()):
            out = Path(folder) / "local.UPG"
            self.assertEqual(main(["check", str(self.path)]), 0)
            self.assertEqual(list(Path(folder).iterdir()), [])
            self.assertEqual(main(["build", str(self.path), "-o", str(out)]), 0)
            self.assertEqual(out.read_bytes(), self.result)
            self.assertEqual(main(["verify", str(out)]), 0)
            self.assertEqual(fw.read_file(self.path), self.source)


if __name__ == "__main__":
    unittest.main()
