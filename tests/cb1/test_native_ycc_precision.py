"""Verify the coefficients as stored in each hardware register format."""
from pathlib import Path
import math
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]


def additions(folder):
    patch, = (ROOT / folder).glob('*-native-ycbcr-precision.patch')
    return '\n'.join(line[1:] for line in patch.read_text().splitlines()
                     if line.startswith('+') and not line.startswith('+++'))


def numbers(code, symbol):
    body = code.split(symbol, 1)[1].split(';', 1)[0]
    return [int(value, 16) for value in re.findall(r'0x[0-9a-f]+', body)]


def signed(word, width):
    sign = 1 << (width - 1)
    return (word ^ sign) - sign


def ilk(word):
    exponent = (word >> 12) & 7
    if exponent > 3 or word & 7:
        raise ValueError(f'Unsupported CSC encoding {word:#06x}')
    return (-1 if word & 0x8000 else 1) * (word & 4095) / (4096 << exponent)


class NativeYccPrecision(unittest.TestCase):
    def verify_matrix(self, matrix, standard, scale, tolerance):
        # Rows are Cr, Y, Cb. Full RGB black and white must keep one chroma code.
        kr, kb = (0.2126, 0.0722) if standard == 709 else (0.2627, 0.0593)
        kg = 1 - kr - kb
        expected = (
            (112, -112*kg/(1-kr), -112*kb/(1-kr), 128),
            (219*kr, 219*kg, 219*kb, 16),
            (-112*kr/(1-kb), -112*kg/(1-kb), 112, 128),
        )
        self.assertEqual(len(matrix), 12)
        for i, row in enumerate(expected):
            actual = matrix[i*4:i*4+4]
            for value, target in zip(actual, row):
                self.assertAlmostEqual(value, target/scale, delta=tolerance)
            if i != 1:
                self.assertEqual(sum(actual[:3]), 0)
            for gray in (0, 1):
                code = (actual[3] + gray * sum(actual[:3])) * scale
                self.assertEqual(math.floor(code * 16 + 0.5),
                                 (row[3] + gray * (219 if i == 1 else 0)) * 16)

    def test_ilk_native_output(self):
        src = additions('projects/Generic/patches/linux')
        for standard in (709, 2020):
            words = numbers(src, f'hdmi_ycc{standard} =')
            self.assertEqual(len(words), 12)
            matrix = []
            for i in range(3):
                matrix.extend(ilk(x) for x in words[3*i:3*i+3])
                matrix.append(words[9+i]/4096)
            self.verify_matrix(matrix, standard, 256, 2.1/4096)
            self.assertEqual(sum(matrix[4:7]), 219/256)

    def test_amd_stream_depth(self):
        src = additions('projects/Generic/patches/linux')
        for standard in (709, 2020):
            data = numbers(src, f'bt{standard}[][12]')
            self.assertEqual(len(data), 36)
            for i, bits in enumerate((8, 10, 12)):
                matrix = [signed(x, 16)/8192 for x in data[12*i:12*i+12]]
                self.verify_matrix(matrix, standard, ((1 << bits)-1)/(1 << (bits-8)), 1/8192)
        self.assertIn('cur_stream->native_hdmi_ycc != new_stream->native_hdmi_ycc', src)

    def test_nvidia_programmable_output(self):
        for package in ('nvidia-open-kernel-modules', 'nvidia-pascal-modeset'):
            src = additions(f'packages/graphics/{package}/patches')
            for standard in (709, 2020):
                data = numbers(src, f'nativeYcc{standard} =')
                self.assertTrue(all(x % 4 == 0 for x in data))
                matrix = [signed(x, 21)/65536 for x in data]
                self.verify_matrix(matrix, standard, 256, 4/65536)
                self.assertEqual(sum(matrix[4:7]), 219/256)
