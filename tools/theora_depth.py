"""Native Theora inspection and lossless depth-timeline repair (Linux build tool).

Uses system libtheoradec/libogg; never decodes or redistributes game color pixels.
The original movie's duplicate-packet schedule is reused for generated depth.
"""
import ctypes as C
import ctypes.util
from pathlib import Path
import struct
import json
import subprocess


class Packet(C.Structure):
    _fields_ = [('packet', C.POINTER(C.c_ubyte)), ('bytes', C.c_long),
                ('b_o_s', C.c_long), ('e_o_s', C.c_long),
                ('granulepos', C.c_longlong), ('packetno', C.c_longlong)]


class Info(C.Structure):
    _fields_ = [(n, C.c_ubyte) for n in ('version_major', 'version_minor', 'version_subminor')]
    _fields_ += [(n, C.c_uint32) for n in ('frame_width', 'frame_height', 'pic_width', 'pic_height',
                  'pic_x', 'pic_y', 'fps_numerator', 'fps_denominator', 'aspect_numerator', 'aspect_denominator')]
    _fields_ += [(n, C.c_int) for n in ('colorspace', 'pixel_fmt', 'target_bitrate', 'quality', 'keyframe_granule_shift')]


class Plane(C.Structure):
    _fields_ = [('width', C.c_int), ('height', C.c_int), ('stride', C.c_int), ('data', C.POINTER(C.c_ubyte))]


class Page(C.Structure):
    _fields_ = [('header', C.c_void_p), ('header_len', C.c_long), ('body', C.c_void_p), ('body_len', C.c_long)]


def library(name):
    path = C.util.find_library(name)
    if not path:
        raise RuntimeError(f'Missing system library {name}')
    return C.CDLL(path)


def packets(path):
    """Read a single logical Ogg stream, retaining empty duplicate-frame packets."""
    data = Path(path).read_bytes()
    position = 0
    pending = bytearray()
    serial = None
    sequence = 0
    while position < len(data):
        if data[position:position + 4] != b'OggS' or len(data) - position < 27:
            raise ValueError(f'Invalid Ogg page in {path} at {position}')
        page_serial, page_sequence = struct.unpack_from('<II', data, position + 14)
        if serial is None:
            serial = page_serial
        if serial != page_serial or page_sequence != sequence:
            raise ValueError('Expected one contiguous Ogg logical stream')
        sequence += 1
        flags = data[position + 5]
        granule = struct.unpack_from('<q', data, position + 6)[0]
        count = data[position + 26]
        segments = data[position + 27:position + 27 + count]
        position += 27 + count
        for i, length in enumerate(segments):
            if position + length > len(data):
                raise ValueError('Truncated Ogg packet')
            pending.extend(data[position:position + length])
            position += length
            if length < 255:
                yield bytes(pending), bool(flags & 2), bool(flags & 4), granule if i == len(segments) - 1 else -1
                pending.clear()
    if pending:
        raise ValueError('Unterminated Ogg packet')


def packet_struct(raw, number, bos=False, eos=False, granule=-1):
    buffer = (C.c_ubyte * len(raw)).from_buffer_copy(raw)
    return buffer, Packet(buffer, len(raw), bos, eos, granule, number)


class Decoder:
    def __init__(self, headers):
        self.lib = library('theoradec')
        signatures = {
            'th_info_init': ([C.c_void_p], None), 'th_comment_init': ([C.c_void_p], None),
            'th_decode_headerin': ([C.c_void_p, C.c_void_p, C.POINTER(C.c_void_p), C.POINTER(Packet)], C.c_int),
            'th_decode_alloc': ([C.c_void_p, C.c_void_p], C.c_void_p),
            'th_decode_packetin': ([C.c_void_p, C.POINTER(Packet), C.c_void_p], C.c_int),
            'th_decode_ycbcr_out': ([C.c_void_p, C.c_void_p], C.c_int),
            'th_decode_free': ([C.c_void_p], None), 'th_setup_free': ([C.c_void_p], None),
            'th_info_clear': ([C.c_void_p], None), 'th_comment_clear': ([C.c_void_p], None),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.lib, name); function.argtypes = args; function.restype = result
        self.info = Info(); self.comment = C.create_string_buffer(1024); self.setup = C.c_void_p(); self.context = None
        self.lib.th_info_init(C.byref(self.info)); self.lib.th_comment_init(self.comment)
        try:
            for n, raw in enumerate(headers):
                buffer, packet = packet_struct(raw, n, bos=n == 0)
                if self.lib.th_decode_headerin(C.byref(self.info), self.comment, C.byref(self.setup), C.byref(packet)) <= 0:
                    raise ValueError('Invalid Theora headers')
            self.context = self.lib.th_decode_alloc(C.byref(self.info), self.setup)
            if not self.context:
                raise ValueError('Could not allocate Theora decoder')
        except Exception:
            self.close()
            raise

    def decode(self, raw, number):
        buffer, packet = packet_struct(raw, number + 3)
        result = self.lib.th_decode_packetin(self.context, C.byref(packet), None)
        if result < 0:
            raise ValueError(f'Native Theora decode error {result} at frame {number}')
        return result  # 0 = new frame, 1 = held/duplicate frame

    def luma(self):
        planes = (Plane * 3)()
        if self.lib.th_decode_ycbcr_out(self.context, planes):
            raise ValueError('Could not read decoded planes')
        plane = planes[0]; info = self.info
        base = C.cast(plane.data, C.c_void_p).value
        return b''.join(C.string_at(base + (y + info.pic_y) * plane.stride + info.pic_x, info.pic_width)
                        for y in range(info.pic_height))

    def close(self):
        if self.context:
            self.lib.th_decode_free(self.context); self.context = None
        self.lib.th_setup_free(self.setup); self.setup = C.c_void_p()
        self.lib.th_info_clear(C.byref(self.info)); self.lib.th_comment_clear(self.comment)

    def __enter__(self): return self
    def __exit__(self, *args): self.close()


def inspect(path, samples=None):
    stream = iter(packets(path)); headers = [next(stream)[0] for _ in range(3)]
    duplicate = []; images = {}
    with Decoder(headers) as decoder:
        for index, (raw, *_rest) in enumerate(stream):
            duplicate.append(decoder.decode(raw, index) == 1)
            if samples and index in samples:
                images[index] = decoder.luma()
        info = {name: getattr(decoder.info, name) for name, _type in Info._fields_}
    return info, duplicate, images


def repair_timeline(depth, source, output):
    """Insert native duplicate packets; preserve every generated depth packet.

    Raises rather than guessing if counts/rates cannot establish the mapping.
    A wider granule shift accommodates added holds between existing keyframes.
    """
    color_info, native_holds, _ = inspect(source)
    depth_info, depth_holds, _ = inspect(depth)
    rate = lambda i: (i['fps_numerator'], i['fps_denominator'])
    if rate(color_info) != rate(depth_info):
        raise ValueError('Source/depth FPS mismatch')
    # Theora represents holds both as empty packets and as gaps in page granule
    # timestamps. ffprobe's demuxer omits empty packets but retains their PTS gaps.
    # Generation used ffmpeg -vsync 0, so each demuxed packet has one depth frame.
    probe = json.loads(subprocess.check_output([
        'ffprobe', '-v', 'error', '-select_streams', 'v:0', '-show_packets',
        '-show_entries', 'packet=pts,duration:stream=duration,time_base', '-of', 'json', str(source)]))
    timestamps = [int(packet['pts']) for packet in probe['packets']]
    if not timestamps or timestamps[0] != 0 or any(b <= a for a, b in zip(timestamps, timestamps[1:])):
        raise ValueError('Unexpected source movie timestamps')
    if len(timestamps) != len(native_holds) - sum(native_holds):
        raise ValueError('Demuxed timestamps do not match decoded source frames')
    from fractions import Fraction
    stream_info = probe['streams'][0]
    if Fraction(stream_info['time_base']) != Fraction(color_info['fps_denominator'], color_info['fps_numerator']):
        raise ValueError('Source timestamps do not use frame units')
    total_frames = round(float(stream_info['duration']) * color_info['fps_numerator'] / color_info['fps_denominator'])
    if total_frames < timestamps[-1] + 1:
        raise ValueError('Source duration truncates its final packet')
    holds = [True] * total_frames
    for timestamp in timestamps:
        holds[timestamp] = False
    if len(holds) == len(depth_holds):
        return {'frames': len(holds), 'insertedHolds': 0, 'repaired': False}
    if len(holds) - sum(holds) != len(depth_holds) or holds[0]:
        raise ValueError('Depth frames do not match the source non-duplicate timeline')
    original = [p[0] for p in packets(depth)]
    headers = original[:3]
    # The identification header stores keyframe_granule_shift across bytes 40/41.
    shift = 16
    identification = bytearray(headers[0])
    identification[40] = (identification[40] & 0xfc) | (shift >> 3)
    identification[41] = (identification[41] & 0x1f) | ((shift & 7) << 5)
    headers[0] = bytes(identification)
    with Decoder(headers) as check:
        if check.info.keyframe_granule_shift != shift:
            raise ValueError('Could not set granule shift')
    ogg = library('ogg')
    for name, args in [('ogg_stream_init', [C.c_void_p, C.c_int]),
                       ('ogg_stream_packetin', [C.c_void_p, C.POINTER(Packet)]),
                       ('ogg_stream_flush', [C.c_void_p, C.POINTER(Page)]),
                       ('ogg_stream_clear', [C.c_void_p])]:
        getattr(ogg, name).argtypes = args
    state = C.create_string_buffer(4096)
    if ogg.ogg_stream_init(state, 0x46463944): raise ValueError('Could not create Ogg stream')
    output = Path(output); output.parent.mkdir(parents=True, exist_ok=True)
    try:
        with output.open('xb') as file:
            def emit(raw, number, granule, last=False):
                buffer, packet = packet_struct(raw, number, number == 0, last, granule)
                if ogg.ogg_stream_packetin(state, C.byref(packet)): raise ValueError('Ogg packet failure')
                page = Page()
                while ogg.ogg_stream_flush(state, C.byref(page)):
                    file.write(C.string_at(page.header, page.header_len))
                    file.write(C.string_at(page.body, page.body_len))
            for n, raw in enumerate(headers): emit(raw, n, 0)
            cursor = 3; keyframe = 0; expected_holds = []
            for index, held in enumerate(holds):
                expected_holds.append(held or depth_holds[cursor - 3])
                raw = b'' if held else original[cursor]
                if not held: cursor += 1
                if raw and not raw[0] & 0x40: keyframe = index + 1
                distance = index + 1 - keyframe
                if distance >= 1 << shift: raise ValueError('Keyframe distance exceeds granule capacity')
                emit(raw, index + 3, (keyframe << shift) + distance, index == len(holds) - 1)
            if cursor != len(original): raise ValueError('Unconsumed generated frames')
    finally:
        ogg.ogg_stream_clear(state)
    _, repaired_holds, _ = inspect(output)
    if repaired_holds != expected_holds:
        raise ValueError('Repaired native timeline does not match original')
    return {'frames': len(holds), 'insertedHolds': sum(holds), 'repaired': True}
