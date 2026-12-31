"""Check the emitted bytes from the Kodi passthrough parser."""
import binascii
import os
from pathlib import Path
import subprocess
import tempfile
import unittest


DRIVER = r"""
#include "AEStreamInfo.h"
extern "C"
{
#include <libavutil/cpu.h>
}
#include <algorithm>
#include <cassert>
#include <fstream>
#include <iostream>
#include <iterator>
#include <string>
#include <vector>

int main(int argc, char** argv)
{
  assert(argc == 4);
  const std::string options = argv[1];
  std::ifstream file(argv[2], std::ios::binary);
  std::vector<uint8_t> data{std::istreambuf_iterator<char>(file), {}};
  const auto original = data;
  const size_t chunk = std::stoul(argv[3]);
  assert(chunk > 0);
  const auto enabled = [&](char c) { return options.find(c) != std::string::npos; };
  if (enabled('f'))
    av_force_cpu_flags(0);
  CAEStreamParser parser;
  parser.SetDialnorm(enabled('d'), enabled('p'), enabled('t'), enabled('s'));
  parser.SetAtmosDialnorm(enabled('a'));
  parser.SetCoreOnly(enabled('c'));
  uint8_t* packet = nullptr;
  unsigned int packetSize = 0;
  for (size_t pos = 0; pos < data.size();)
  {
    const size_t consumed = parser.AddData(data.data() + pos, std::min(chunk, data.size() - pos),
                                           &packet, &packetSize);
    if (packetSize)
    {
      if (enabled('v'))
      {
        const auto& report = parser.GetStreamInfo().m_dialnorm;
        using Field = AE::DialnormReport::Field;
        const char* field = report.field == Field::DOLBY ? "dolby" :
                            report.field == Field::DTS_CORE ? "core" :
                            report.field == Field::DTS_HD ? "hd" : "none";
        std::cout << field << ' ' << +report.level << ' ' << +report.second << ' '
                  << report.applied << '\n';
      }
      if (enabled('b'))
      {
        for (unsigned int shift = 0; shift < 32; shift += 8)
          std::cout.put(static_cast<char>(packetSize >> shift));
      }
      if (enabled('i'))
      {
        const auto& stream = parser.GetStreamInfo();
        for (unsigned int value : {stream.m_frameSize, stream.m_sampleRate})
          for (unsigned int shift = 0; shift < 32; shift += 8)
            std::cout.put(static_cast<char>(value >> shift));
      }
      if (!enabled('v'))
        std::cout.write(reinterpret_cast<const char*>(packet), packetSize);
    }
    assert(consumed || packetSize);
    pos += consumed;
    if (packetSize && enabled('l'))
      parser.SetDialnorm(true, false, false, false);
  }
  if (enabled('r'))
  {
    do
    {
      parser.ReadBufferedDolbyFrame(&packet, &packetSize);
      if (packetSize)
        std::cout.write(reinterpret_cast<const char*>(packet), packetSize);
    } while (packetSize);
  }
  delete[] packet;
  assert(data == original);
}
"""


def getbits(data, start, width):
    return (int.from_bytes(data, 'big') >> (len(data) * 8 - start - width)) & ((1 << width) - 1)


def putbits(data, start, width, value):
    for offset in range(width):
        index, bit = divmod(start + offset, 8)
        mask = 1 << (7 - bit)
        data[index] = (data[index] & ~mask) | (mask if value & (1 << (width - offset - 1)) else 0)


def crc16(data, polynomial):
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ (polynomial if crc & 0x8000 else 0)) & 0xffff
    return crc


def seal_eac3(frame):
    frame[-2:] = crc16(frame[2:-2], 0x8005).to_bytes(2, 'big')
    return bytes(frame)


def eac3_header(stream_type=0, joc=False, dual=False):
    frame = bytearray(64)
    frame[:6] = bytes((0x0b, 0x77, stream_type << 6, 31, 0x30 if dual else 0x34, 16 << 3))
    putbits(frame, 45, 5, 27)
    position = 51
    if dual:
        putbits(frame, position, 5, 24)
        position += 6
    if stream_type == 1:
        position += 1  # channel map absent
    position += 2  # mixmdate and infomdate absent
    if joc:
        putbits(frame, position, 23, (1 << 22) | (1 << 16) | (1 << 8) | 16)
    return seal_eac3(frame)


def seal_truehd(frame):
    end = 34 + 2 * (frame[30] >> 4) if frame[29] & 1 else 32
    crc = crc16(frame[4:end - 4], 0x2d) ^ int.from_bytes(frame[end - 4:end - 2], 'big')
    frame[end - 2:end] = crc.to_bytes(2, 'big')
    return bytes(frame)


def truehd_major(atmos):
    frame = bytearray(64)
    frame[1] = len(frame) // 2
    frame[4:8] = bytes.fromhex('f8726fba')
    frame[11] = 0x1b
    frame[20] = 0x30
    if atmos:
        frame[21] = 0x80
        frame[29] = 1
        putbits(frame, 240, 4, 2)
        putbits(frame, 244, 5, 27)
        putbits(frame, 255, 5, 15)
    return seal_truehd(frame)


def dts_extension(mixing=False, corrupt=False):
    frame = bytearray(32)
    header_size = 22
    frame[:4] = bytes.fromhex('64582025')
    position = 40
    for width, value in (
        (2, 0), (1, 0), (8, header_size - 1), (16, len(frame) - 1),
        (1, 1), (5, 0), (1, 0), (3, 0), (3, 0), (1, 0), (1, int(mixing)),
        (16, len(frame) - header_size - 1), (9, 5), (3, 0),
        (3, 0), (5, 23), (4, 12), (8, 1), (1, 0), (3, 0), (1, 0), (1, 1),
    ):
        putbits(frame, position, width, value)
        position += width
    putbits(frame, position, 5, 15)
    frame[header_size - 2:header_size] = binascii.crc_hqx(
        frame[5:header_size - 2], 0xffff).to_bytes(2, 'big')
    if corrupt:
        frame[header_size - 1] ^= 1
    frame[header_size:header_size + 4] = bytes.fromhex('41a29547')
    return bytes(frame), position


@unittest.skipUnless(os.environ.get('KODI_NATIVE_SOURCE_TREE') and os.environ.get('FFMPEG_TEST_PREFIX'),
                     'Requires patched Kodi and matched FFmpeg')
class PassthroughDialnorm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        cls.prefix = Path(os.environ['FFMPEG_TEST_PREFIX'])
        audio = Path(os.environ['KODI_NATIVE_SOURCE_TREE']) / 'xbmc/cores/AudioEngine/Utils'
        # Keep logging out of the link while compiling the real Kodi parser.
        (cls.root / 'utils').mkdir()
        (cls.root / 'utils/log.h').write_text(
            '#include <string>\nenum { LOGINFO, LOGERROR };\n'
            'struct CLog { template<class... Args> static void Log(Args&&...) {} };\n')
        (cls.root / 'driver.cpp').write_text(DRIVER)
        cls.binary = cls.root / 'check'
        result = subprocess.run(
            ['c++', '-std=c++20', '-O1', '-g', '-fsanitize=address,undefined',
             '-fno-sanitize-recover=all', '-no-pie', '-I' + str(cls.root), '-I' + str(audio),
             '-I' + str(cls.prefix / 'include'), audio / 'AEStreamInfo.cpp',
             cls.root / 'driver.cpp', '-L' + str(cls.prefix / 'lib'), '-lavutil', '-o', cls.binary],
            capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stderr)

    def parse(self, data, options='', chunk=67):
        source = self.root / 'source.bin'
        source.write_bytes(data)
        result = subprocess.run([self.binary, options, source, str(chunk)], capture_output=True,
                                env=dict(os.environ, LD_LIBRARY_PATH=str(self.prefix / 'lib')),
                                timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors='replace'))
        return result.stdout

    def encode(self, codec, rate, layout, dialnorm=None, bitrate='384k'):
        command = ['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                   f'anullsrc=r={rate}:cl={layout}', '-t', '0.15', '-strict', '-2',
                   '-c:a', codec, '-b:a', bitrate]
        if dialnorm is not None:
            command += ['-dialnorm', str(dialnorm)]
        return subprocess.check_output(command + ['-f', 'dts' if codec == 'dca' else codec, '-'])

    def test_dolby_generated_samples_decode_with_strict_crc(self):
        for codec, rate in [('ac3', 32000), ('ac3', 44100), ('ac3', 48000), ('eac3', 48000)]:
            for layout, field in [('mono', 52), ('stereo', 54), ('5.1', 56)]:
                with self.subTest(codec=codec, rate=rate, layout=layout):
                    original = self.encode(codec, rate, layout, -27)
                    disabled = self.parse(original)
                    actual = self.parse(original, 'd')
                    if codec == 'eac3':
                        self.assertEqual(self.parse(original, 'df'), actual)
                    position = field if codec == 'ac3' else 45
                    self.assertTrue(disabled and len(disabled) == len(actual))
                    self.assertEqual(disabled, original[:len(disabled)])
                    self.assertEqual(self.parse(original, 'a'), disabled)
                    self.assertEqual(self.parse(original, 'da'), actual)
                    self.assertEqual(getbits(disabled, position, 5), 27)
                    self.assertEqual(getbits(actual, position, 5), 31)
                    self.assertEqual(self.parse(actual * 2, 'd')[:len(actual)], actual)
                    changed = self.root / 'changed.bin'
                    changed.write_bytes(actual)
                    result = subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-xerror', '-err_detect',
                                             'crccheck+explode', '-f', codec, '-i', changed,
                                             '-f', 'null', '-'], capture_output=True)
                    self.assertEqual(result.returncode, 0, result.stderr.decode())

    def test_preserve_joc_passthrough_and_keep_dual_mono_and_dependent_substreams(self):
        plain = eac3_header(dual=True)
        joc = eac3_header(joc=True)
        dependent = eac3_header(stream_type=1)
        expected = bytearray(plain)
        putbits(expected, 45, 5, 31)
        putbits(expected, 51, 5, 31)
        expected = seal_eac3(expected)
        self.assertTrue(self.parse(plain * 3, 'd').startswith(expected))
        self.assertTrue(self.parse(plain * 3, 'l').startswith(plain + expected))
        for chunk_size in (19, 67, 256):
            with self.subTest(chunk_size=chunk_size):
                for data, option in ((joc * 3, 'd'), (plain * 3, 'dp'),
                                     ((plain + dependent) * 3, 'd'),
                                     ((joc + dependent) * 3, 'd')):
                    passthrough = self.parse(data, chunk=chunk_size)
                    self.assertTrue(passthrough)
                    self.assertEqual(self.parse(data, option, chunk=chunk_size), passthrough)
        corrupt = bytearray(plain)
        corrupt[-1] ^= 1
        self.assertTrue(self.parse(bytes(corrupt) * 3, 'd').startswith(corrupt))

    def test_atmos_opt_in_neutralizes_only_the_independent_substream(self):
        primary = eac3_header(joc=True)
        dependent = bytearray(eac3_header(stream_type=1))
        putbits(dependent, 50, 1, 1)  # Final dependent substream.
        dependent = seal_eac3(dependent)
        neutral = bytearray(primary)
        putbits(neutral, 45, 5, 31)
        neutral = seal_eac3(neutral)
        group = primary + dependent
        expected = neutral + dependent
        for chunk in (19, 67, 512):
            with self.subTest(chunk=chunk):
                self.assertEqual(self.parse(group * 3, 'r', chunk), group * 3)
                self.assertEqual(self.parse(group * 3, 'dr', chunk), group * 3)
                self.assertEqual(self.parse(group * 3, 'ar', chunk), expected * 3)
                self.assertEqual(self.parse(group * 3, 'apr', chunk), expected * 3)
                self.assertEqual(self.parse(expected * 3, 'ar', chunk), expected * 3)
                damaged = group[:-1] + bytes([group[-1] ^ 1])
                self.assertEqual(self.parse(damaged * 3, 'apr', chunk), damaged * 3)

        plain = eac3_header()
        self.assertEqual(self.parse(plain * 3, 'ar'), self.parse(plain * 3, 'r'))
        neutral_plain = bytearray(plain)
        putbits(neutral_plain, 45, 5, 31)
        stream = primary + plain * 3
        original = self.parse(stream, 'r')
        self.assertEqual(self.parse(stream, 'ar'),
                         (neutral + seal_eac3(neutral_plain) * 3)[:len(original)])

    def test_joc_detection_survives_setting_refreshes(self):
        plain = eac3_header()
        joc = eac3_header(joc=True)
        for chunk in (19, 67, 512):
            with self.subTest(chunk=chunk):
                disabled = self.parse(plain + joc + plain * 3, chunk=chunk)
                self.assertEqual(self.parse(plain + joc + plain * 3, 'l', chunk), disabled)

    def test_collect_all_eac3_dependents_before_passthrough(self):
        frames = [eac3_header()]
        for identifier in range(8):
            dependent = bytearray(eac3_header(stream_type=1))
            dependent[2] |= identifier << 3
            if identifier == 7:
                putbits(dependent, 50, 1, 1)  # Final dependent sets compre.
                putbits(dependent, 62, 23, (1 << 22) | (1 << 16) | (1 << 8) | 16)
            frames.append(seal_eac3(dependent))
        group = b''.join(frames)
        signal = group + eac3_header() * 3
        for chunk in (19, 67, 512):
            with self.subTest(chunk=chunk):
                raw = self.parse(signal, 'b', chunk)
                self.assertEqual(int.from_bytes(raw[:4], 'little'), len(group))
                self.assertEqual(raw[4:4 + len(group)], group)
                self.assertEqual(self.parse(signal, 'bd', chunk), raw)

    def test_eac3_channel_extensions_are_rewritten_as_one_programme(self):
        def frame(dependent=False, level=27, extra=None):
            data = bytearray(eac3_header(stream_type=int(dependent)))
            putbits(data, 45, 5, level)
            if dependent:
                putbits(data, 50, 1, 1)  # Final dependent, compr follows.
                putbits(data, 59, 17, 0x10200)  # Custom channel map, rear pair.
            else:
                data[4] = 0x3f  # 48 kHz, six blocks, 5.1.
            if extra is not None:
                putbits(data, 78 if dependent else 53, 23, (1 << 22) | (1 << 16) | extra)
            return seal_eac3(data)

        group = frame() + frame(True)
        neutral = frame(level=31) + frame(True, 31)
        for chunk in (7, 64, 128, 512):
            with self.subTest(chunk=chunk):
                self.assertEqual(self.parse(group * 3, 'r', chunk), group * 3)
                self.assertEqual(self.parse(group * 3, 'dr', chunk), neutral * 3)
                self.assertEqual(self.parse(group * 3, 'drf', chunk), neutral * 3)
                self.assertEqual(self.parse(neutral, 'd', chunk), neutral)
                self.assertEqual(self.parse(group, 'dp', chunk), group)
                self.assertEqual(self.parse(frame(level=31) + frame(True), 'd', chunk), neutral)

        # A protected rear pair must keep the original primary too, even
        # when its dialnorm is already neutral. JOC persists across packets.
        protected = frame() + frame(True, 31, extra=0x025a)
        joc = frame() + frame(True, extra=0x0110)
        damaged = group[:-1] + bytes([group[-1] ^ 1])
        for packet in (protected, damaged):
            self.assertEqual(self.parse(packet + group, 'd'), packet + neutral)
        self.assertEqual(self.parse(joc + group, 'd'), joc + group)
        self.assertEqual(self.parse(joc + group, 'l'), joc + group)

    def test_bluray_ddplus_ac3_core_and_surround_extension(self):
        def core(level):
            return self.encode('ac3', 48000, '5.1', -level, '640k')[:2560]

        def surround(level, extra=None):
            frame = bytearray(1024)
            frame[:6] = bytes.fromhex('0b7741ff3c80')  # 256 kb/s, 48 kHz, six blocks.
            putbits(frame, 45, 5, level)
            putbits(frame, 50, 1, 1)  # Final dependent, compr follows.
            putbits(frame, 59, 17, 0x11a00)  # Ls, Rs, Lb, Rb.
            if extra is not None:
                putbits(frame, 78, 23, (1 << 22) | (1 << 16) | extra)
            return seal_eac3(frame)

        primary = core(27)
        neutral = core(31) + surround(31)
        group = primary + surround(27)
        for chunk in (7, 2560, 3584, 8192):
            with self.subTest(chunk=chunk):
                self.assertEqual(self.parse(group * 3, 'r', chunk), group * 3)
                self.assertEqual(self.parse(group * 3, 'dr', chunk), neutral * 3)
                self.assertEqual(self.parse(group, 'dar', chunk), neutral)
                self.assertEqual(self.parse(group, 'ar', chunk), group)
                self.assertEqual(self.parse(neutral, 'dr', chunk), neutral)

        self.assertEqual(self.parse(group, 'dv'), b'dolby 27 0 1\n')
        mixed = neutral[:2560] + surround(27)
        self.assertEqual(self.parse(mixed, 'd'), neutral)
        self.assertEqual(self.parse(mixed, 'dv'), b'dolby 31 0 0\n')
        damaged = group[:-1] + bytes([group[-1] ^ 1])
        protected = primary + surround(31, extra=0x025a)
        for packet in (damaged, protected):
            self.assertEqual(self.parse(packet + group, 'd'), packet + neutral)
            self.assertEqual(self.parse(packet, 'dv'), b'dolby 27 0 0\n')
        joc = primary + surround(27, extra=0x0110)
        self.assertEqual(self.parse(joc + group, 'da'), joc + group)
        self.assertEqual(self.parse(group, 'dpa'), group)

    def test_bluray_ddplus_surround_with_skip_fields(self):
        def core(level):
            return self.encode('ac3', 48000, '5.1', -level, '448k')[:1792]

        def surround(level, channel_map=0x1a00, aux=False):
            frame = bytearray(1280)
            frame[:6] = bytes.fromhex('0b77427f3a80')  # 320 kb/s, 48 kHz, six blocks.
            putbits(frame, 45, 5, level)
            putbits(frame, 50, 9, 0x107)  # Final dependent and nonzero compr.
            putbits(frame, 59, 17, 0x10000 | channel_map)
            putbits(frame, 76, 15, 0x5248)  # mixmdate and mix levels.
            putbits(frame, 103, 1, 1)  # skipflde
            frame[200:204] = bytes.fromhex('55aa33cc')
            if aux:
                frame[-3] |= 2
            return seal_eac3(frame)

        primary = core(27)
        group = primary + surround(27)
        neutral = core(31) + surround(31)
        for chunk in (7, 1792, 3072, 8192):
            with self.subTest(chunk=chunk):
                self.assertEqual(self.parse(group * 3, 'dr', chunk), neutral * 3)
                self.assertEqual(self.parse(group, 'dar', chunk), neutral)
                self.assertEqual(self.parse(group, 'r', chunk), group)
                self.assertEqual(self.parse(group, 'ar', chunk), group)
                self.assertEqual(self.parse(neutral, 'dr', chunk), neutral)
        self.assertEqual(self.parse(group, 'dv'), b'dolby 27 0 1\n')

        for packet in (primary + surround(27, channel_map=0x1803),
                       primary + surround(27, aux=True),
                       eac3_header() + surround(27),
                       group[:-1] + bytes([group[-1] ^ 1])):
            self.assertEqual(self.parse(packet + group, 'dr'), packet + neutral)
            self.assertEqual(self.parse(packet, 'dv'), b'dolby 27 0 0\n')

    def test_eac3_group_reports_actual_size_and_drains_final_dependent(self):
        independent = eac3_header()
        dependent = bytearray(eac3_header(stream_type=1))
        putbits(dependent, 50, 1, 1)
        group = independent + seal_eac3(dependent)
        for chunk in (19, 67, 512):
            with self.subTest(chunk=chunk):
                output = self.parse(group, 'i', chunk)
                self.assertEqual(int.from_bytes(output[:4], 'little'), len(group))
                self.assertEqual(int.from_bytes(output[4:8], 'little'), 48000)
                self.assertEqual(output[8:], group)

    def test_half_rate_ac3_core_with_matching_eac3_dependent(self):
        core = bytearray(128)
        core[:7] = bytes((0x0b, 0x77, 0, 0, 0, 9 << 3, 0x40))
        dependent = bytearray(eac3_header(stream_type=1))
        putbits(dependent, 32, 4, 12)  # fscod=3 and fscod2=0: 24 kHz, six blocks.
        putbits(dependent, 50, 1, 1)
        group = bytes(core) + seal_eac3(dependent)
        output = self.parse(group, 'i')
        self.assertEqual(int.from_bytes(output[:4], 'little'), len(group))
        self.assertEqual(int.from_bytes(output[4:8], 'little'), 24000)
        self.assertEqual(output[8:], group)

    def test_eac3_rewrite_preserves_possible_protected_metadata(self):
        for block_code in range(4):
            plain = bytearray(eac3_header())
            putbits(plain, 34, 2, block_code)
            # The short-frame BSI has one extra convsync bit before addbsie.
            skip_bit = 64 if block_code == 3 else 63
            for field in ('plain', 'skip', 'aux'):
                with self.subTest(block_code=block_code, field=field):
                    frame = bytearray(plain)
                    if field == 'skip':
                        putbits(frame, skip_bit, 1, 1)
                    elif field == 'aux':
                        tail = len(frame) * 8 - 32
                        putbits(frame, tail - 24, 24, 0x583800)
                        putbits(frame, tail, 14, 24)
                        putbits(frame, tail + 14, 1, 1)
                    sealed = seal_eac3(frame)
                    original = self.parse(sealed * 8)
                    self.assertTrue(original)
                    actual = self.parse(sealed * 8, 'd')
                    self.assertEqual(len(actual), len(original))
                    if field == 'plain':
                        self.assertEqual(getbits(actual, 45, 5), 31)
                    else:
                        self.assertEqual(actual, original)

    def test_eac3_unknown_additional_bsi_is_not_rewritten(self):
        # A non-JOC extension may still carry metadata owned by the encoder.
        # It is not safe to treat the absence of the JOC bit as proof of absence
        # of protected/additional metadata.
        for block_code in range(4):
            for extra in (b"\x00", b"\x02\x5a", b"\x80\x12\x34"):
                with self.subTest(block_code=block_code, extra=extra):
                    frame = bytearray(eac3_header())
                    putbits(frame, 34, 2, block_code)
                    addbsi = 53 if block_code == 3 else 54
                    putbits(frame, addbsi, 1, 1)
                    putbits(frame, addbsi + 1, 6, len(extra) - 1)
                    putbits(frame, addbsi + 7, len(extra) * 8, int.from_bytes(extra, 'big'))
                    original = self.parse(seal_eac3(frame) * 8)
                    self.assertTrue(original)
                    self.assertEqual(self.parse(seal_eac3(frame) * 8, 'd'), original)
                    self.assertEqual(self.parse(seal_eac3(frame) * 8, 'da'), original)

    def test_truehd_atmos_only_with_repaired_major_crc(self):
        standard = truehd_major(False)
        atmos = truehd_major(True)
        expected = bytearray(atmos)
        putbits(expected, 244, 5, 31)
        self.assertEqual(self.parse(standard * 2, 't'), standard * 2)
        self.assertEqual(self.parse(atmos * 2), atmos * 2)
        self.assertEqual(self.parse(atmos * 2, 't'), seal_truehd(expected) * 2)
        self.assertEqual(self.parse(atmos * 2, 'a'), atmos * 2)
        self.assertEqual(self.parse(atmos * 2, 'ta'), seal_truehd(expected) * 2)
        self.assertEqual(self.parse(seal_truehd(expected) * 2, 't'), seal_truehd(expected) * 2)

    def test_truehd_preserves_evolution_and_retains_fragmented_sync(self):
        legacy = truehd_major(True)
        evolution = bytearray(legacy)
        evolution[14] |= 0x10  # Evolution data declaration
        protected = seal_truehd(evolution)
        neutral = bytearray(legacy)
        putbits(neutral, 244, 5, 31)

        minor = bytearray(32)
        minor[1] = len(minor) // 2
        minor[2] = 6  # header parity, including the optional substream word
        minor[4] = 0x80
        for chunk in (7, 9, 17, 33, 64):
            with self.subTest(chunk=chunk):
                # Supply the next fragment so any complete buffered packet is returned.
                stream = (protected + minor) * 3
                self.assertEqual(self.parse(stream + bytes(chunk), 't', chunk), stream)
                stream = (legacy + minor) * 3
                expected = (seal_truehd(neutral) + minor) * 3
                self.assertEqual(self.parse(stream + bytes(chunk), 't', chunk), expected)

    def test_stream_detection_skips_invalid_truehd_header_without_losing_ac3(self):
        bad_sync = bytearray(truehd_major(False))
        bad_sync[12] ^= 1  # Invalidate the major sync CRC.
        ac3 = self.encode('ac3', 48000, 'stereo', -27) * 3
        for chunk in (512, 1024, 1536, 2048, 8192):
            with self.subTest(chunk=chunk):
                output = self.parse(bytes(bad_sync) + ac3 + bytes(chunk * 32), chunk=chunk)
                self.assertEqual(len(output), len(ac3))
                self.assertEqual(output, ac3)

    def test_reports_follow_rewrites_not_settings(self):
        def reports(packet, options):
            return set(self.parse(packet * 4, options + 'v').splitlines())

        joc = eac3_header(joc=True)
        self.assertEqual(reports(joc, 'dp'), {b'none 0 0 0'})
        self.assertEqual(reports(joc, 'ap'), {b'dolby 27 0 1'})
        self.assertEqual(reports(eac3_header(dual=True), 'd'), {b'dolby 27 24 1'})
        neutral = bytearray(eac3_header())
        putbits(neutral, 45, 5, 31)
        self.assertEqual(reports(seal_eac3(neutral), 'd'), {b'dolby 31 0 0'})

        major = bytearray(truehd_major(True))
        minor = bytearray(32)
        minor[1], minor[2], minor[4] = 16, 6, 0x80
        self.assertEqual(reports(major + minor, 't'), {b'dolby 27 0 1'})
        major[14] |= 0x10
        self.assertEqual(reports(seal_truehd(major) + minor, 't'), {b'dolby 27 0 0'})

        data = self.encode('dca', 48000, 'stereo')
        core = bytearray(data[:getbits(data, 46, 14) + 1])
        putbits(core, 89, 4, 6)
        putbits(core, 100, 4, 5)
        self.assertEqual(reports(core, 's'), {b'core 21 0 1'})
        self.assertEqual(reports(core + dts_extension()[0], 's'), {b'hd 15 0 1'})

    def test_dts_core_uses_version_aware_dialnorm(self):
        data = self.encode('dca', 48000, 'stereo')
        size = getbits(data, 46, 14) + 1
        for version, dialnorm in ((6, 0), (6, 5), (7, 0), (7, 5), (5, 5)):
            with self.subTest(version=version, dialnorm=dialnorm):
                core = bytearray(data[:size])
                putbits(core, 89, 4, version)
                putbits(core, 100, 4, dialnorm)
                expected = bytearray(core)
                if version in (6, 7):
                    putbits(expected, 89, 4, 7)
                    putbits(expected, 100, 4, 0)
                original = self.parse(core * 4)
                self.assertTrue(original)
                self.assertEqual(self.parse(core * 4, 's'), expected * (len(original) // size))
                self.assertEqual(self.parse(core * 4, 'a'), original)
                self.assertEqual(self.parse(core * 4, 'sa'), self.parse(core * 4, 's'))

    def test_dts_core_and_exss_with_crc(self):
        data = self.encode('dca', 48000, 'stereo')
        size = getbits(data, 46, 14) + 1
        core = bytearray(data[:size])
        putbits(core, 100, 4, 5)
        expected = bytearray(core)
        putbits(expected, 100, 4, 0)
        self.assertTrue(self.parse(core * 3, 's').startswith(expected))
        for mixing, corrupt in [(False, False), (True, False), (False, True)]:
            extension, field = dts_extension(mixing, corrupt)
            original = (core + extension) * 3
            chunk = len(core + extension) * 2
            changed = self.parse(original, 's', chunk=chunk)
            self.assertTrue(changed.startswith(expected))
            rewritten = changed[size:size + len(extension)]
            if mixing or corrupt:
                self.assertEqual(rewritten, extension)
            else:
                self.assertEqual(getbits(rewritten, field, 5), 0)
                self.assertEqual(binascii.crc_hqx(rewritten[5:22], 0xffff), 0)
                self.assertEqual(rewritten[22:], extension[22:])
            self.assertTrue(self.parse(original, 'sc', chunk=chunk).startswith(expected * 2))
