"""Small synthetic-video regression for held-frame extraction and encoding."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
import run_comfy_fmv_depth_batch as pipeline
from theora_depth import inspect, repair_timeline


class MovieExtractionTests(unittest.TestCase):
    def test_sparse_timestamps_keep_holds_and_depth_repair_preserves_pixels(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory); movie=root/'color.bytes'; frames=root/'frames'
            subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','testsrc2=size=64x48:rate=15:duration=1',
                            '-vf',"select='not(between(n,3,6))'",'-fps_mode','vfr','-c:v','libtheora','-q:v','10','-f','ogg',str(movie)],check=True)
            spec=pipeline.ffprobe_movie(movie)
            self.assertEqual(spec['expectedFrames'],15)
            count=pipeline.extract_color_frames(movie,frames,15,False,0,spec['fps'])
            self.assertEqual(count,15)
            hashes=[hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(frames.glob('*.png'))]
            packet_data=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0','-show_entries','packet=pts','-of','json',str(movie)]))
            timestamps=[packet['pts'] for packet in packet_data['packets']]
            for start,end in zip(timestamps,timestamps[1:]+[15]):
                self.assertEqual(len(set(hashes[start:end])),1)
            sparse=root/'sparse';sparse.mkdir()
            subprocess.run(['ffmpeg','-v','error','-i',str(movie),'-vsync','0',str(sparse/'frame_%06d.png')],check=True)
            depth=root/'depth.bytes';pipeline.encode_depth_video(sparse,depth,spec['fps'],False)
            repaired=root/'repaired.bytes';result=repair_timeline(depth,movie,repaired)
            self.assertEqual(result['frames'],15);self.assertEqual(result['insertedHolds'],15-len(timestamps))
            self.assertEqual(len(inspect(repaired)[1]),15)
            self.assertEqual(pipeline.ffprobe_movie(repaired)['expectedFrames'],15)

    def test_existing_invalid_stream_is_not_silently_reused(self):
        with tempfile.TemporaryDirectory() as directory:
            bad=Path(directory)/'bad.bytes';bad.write_bytes(b'not a movie')
            with self.assertRaises(subprocess.CalledProcessError):
                pipeline.encode_depth_video(Path(directory),bad,'15/1',False)


if __name__=='__main__':unittest.main()
