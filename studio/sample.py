"""Generate a small calibration movie locally. Three palettes and two noise bursts."""
from fractions import Fraction
import sys

import av
import numpy as np

RATE = 24000
FPS = 20
DURATION = 12


def landscape():
    x = np.arange(768)
    y = np.arange(432)[:, None]
    layers = np.zeros((432, 768), dtype=np.uint8)
    rng = np.random.default_rng(15)
    for i, height in enumerate([135, 172, 216, 256], 1):
        ridge = height + 45*np.sin(x/103 + i*2) + 26*np.cos(x/56 + i)
        for n in (35, 80, 260, 768):
            ridge += np.interp(x, np.linspace(0, 767, n), rng.normal(0, 175/n**0.8, n))
        layers[y > ridge] = i
    palettes = [
        ["b3edff", "afe0ef", "85cbdd", "60aeb8", "277c8f", "ffefbf"],
        ["ff955e", "d4725b", "99516a", "52345e", "221945", "ffecab"],
        ["283566", "222950", "1f2048", "17173a", "101128", "fff1d8"],
    ]
    colors = np.array([[list(bytes.fromhex(c)) for c in palette] for palette in palettes])
    sky = (1 - y[:, :, None] / 300)
    backdrops = colors[:, layers].astype(np.uint8)
    for backdrop in backdrops:
        backdrop[layers == 0] = (backdrop - sky * [35, 44, 15])[layers == 0]
    water = y[300:]
    for i in range(FPS * DURATION):
        t = i / FPS
        scene = int(t // 4)
        pixels = backdrops[scene].copy()
        sun = (x - 505 - t*6)**2 + (y - 90 - 3*t)**2 < 48**2
        pixels[sun & (layers == 0)] = colors[scene][5]
        ripple = (4*np.sin(water*1.2 + x/49 + t*3) + 2*np.cos(water*5 + x/21 + t)).astype(int)
        pixels[300:] = pixels[(590 - water + ripple), x] * 0.65 + [5, 14, 29]
        yield av.VideoFrame.from_ndarray(pixels, format="rgb24")


def create(path, sound=True):
    with av.open(str(path), "w") as out:
        video = out.add_stream("libx264", rate=FPS)
        video.cctx.width, video.cctx.height = 768, 432
        video.cctx.pix_fmt = "yuv420p"
        video.cctx.options = {"preset": "veryfast", "crf": "20"}
        if sound:
            audio = out.add_stream("aac", rate=RATE)
            audio.cctx.layout = "mono"
            noise = np.random.default_rng(21)
        for i, frame in enumerate(landscape()):
            frame.pts = i
            for packet in video.encode(frame):
                out.mux(packet)
            if sound:
                # The first burst coincides with a cut. The second arrives 1 s later.
                amplitude = 0.15 if i // 5 in (16, 36) else 0
                signal = noise.normal(0, amplitude, (1, RATE // FPS)).astype("float32")
                chunk = av.AudioFrame.from_ndarray(signal, format="fltp", layout="mono")
                chunk.sample_rate = RATE
                chunk.time_base = Fraction(1, RATE)
                chunk.pts = i * RATE // FPS
                for packet in audio.encode(chunk):
                    out.mux(packet)
        for stream in ([video, audio] if sound else [video]):
            for packet in stream.encode():
                out.mux(packet)


if __name__ == "__main__":
    create(sys.argv[1])
