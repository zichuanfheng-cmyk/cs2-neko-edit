"""Build two original shots and use NEKO's real cut-list renderer. No downloads."""
import argparse
import json
import subprocess
import sys
import wave
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np

HERE = Path(__file__).resolve().parent
SCRIPTS = HERE.parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from render_montage import find_ffmpeg

W, H, FPS = 960, 540, 30
R = 21
STOP = np.array([411., 321.])
LEFT, RIGHT = np.array([52., 52.]), np.array([908., 52.])
WHITE, YELLOW, RED = (251, 242, 210), (255, 173, 9), (244, 40, 40)


def blend(dst, rgb, opacity):
    a = np.clip(opacity, 0., 1.)[..., None]
    dst += (np.asarray(rgb, dtype='f') - dst) * a


def table(x, y):
    wood = np.minimum(np.minimum(x, W-x), np.minimum(y, H-y))
    light = np.exp(-((x-416)**2/255000 + (y-168)**2/160000))
    felt = np.array([13, 121, 101], dtype='f') * (.38 + .71*light)[..., None]
    felt += np.random.default_rng(7).normal(0, 1.7, x.shape)[..., None]
    felt *= (1 - .40*np.exp(-np.maximum(0, wood-56)/10))[..., None]
    grain = np.sin(.9*wood + np.sin(x/56 + y/37))
    blend(felt, (49, 29, 24), 37-wood)
    blend(felt, (136, 77, 39), (wood<35)*(.35+.08*grain))
    for start, end, color in [(0, 6, (19, 14, 16)), (7, 9, (179, 114, 58)),
                              (30, 32, (207, 148, 77)), (33, 38, (9, 29, 27)),
                              (38, 53, (10, 87, 79)), (53, 55, (27, 158, 128)),
                              (55, 58, (6, 66, 57))]:
        blend(felt, color, (wood>=start) & (wood<end))
    for xx in [52, 480, 908]:
        for yy in [52, 488]:
            d = np.hypot(x-xx, y-yy)
            for radius, color in [(39, (196, 127, 59)), (36, (67, 41, 26)),
                                  (33, (14, 25, 26)), (29, (2, 8, 10))]:
                blend(felt, color, radius-d)
    for xx in [159, 266, 373, 587, 694, 801]:
        for yy in [20, H-20]:
            blend(felt, (249, 216, 146), 5-abs(x-xx)-abs(y-yy))
    return felt


def ball(im, x, y, p, color, radius):
    # Only evaluate the ball and its shadow where they can reach the felt.
    xx, yy = x[0], y[:, 0]
    cols = slice(*np.searchsorted(xx, [p[0]-4*radius, p[0]+4*radius]))
    rows = slice(*np.searchsorted(yy, [p[1]-4*radius, p[1]+4*radius]))
    im, x, y = im[rows, cols], x[rows, cols], y[rows, cols]
    dx, dy = (x-p[0])/radius, (y-p[1])/radius
    shade = np.exp(-((dx-.22)**2 + (dy-.41)**2)*1.2)
    blend(im, (3, 11, 16), .86*shade)
    d = dx*dx + dy*dy
    z = np.sqrt(np.maximum(0., 1.-d))
    surface = np.clip(.31 + .79*z - .23*dx - .35*dy, .25, 1.13)
    rgb = surface[..., None] * np.asarray(color, dtype='f')
    rgb += 43*np.exp(-((z-.27)**2)*34)[..., None]
    rgb += (188*np.exp(-((dx+.32)**2*23 + (dy+.46)**2*88)))[..., None]
    blend(im, rgb, .5+(1-d)*radius*.55)


def cue(im, x, y, tip, direction):
    end = tip - direction*850
    x1, y1 = np.maximum(0, np.minimum(tip, end).astype(int)-32)
    x2, y2 = np.maximum(0, np.maximum(tip, end).astype(int)+32)
    im, x, y = im[y1:y2,x1:x2], x[y1:y2,x1:x2], y[y1:y2,x1:x2]
    dx, dy = tip[0]-x, tip[1]-y
    along = direction[0]*dx + direction[1]*dy
    across = direction[0]*dy - direction[1]*dx
    w = 4 + .019*along
    blend(im, (4, 21, 16), .58*np.clip(along-4, 0, 1)*np.clip(w+4-abs(across+8), 0, 1))
    shaft = (1 - .28*((across+1)/np.maximum(3., w))**2)
    wood = shaft[..., None] * np.array((252, 202, 132), dtype='f')
    wood[along<17] = (232, 231, 206)
    wood[along<5] = (53, 120, 159)
    wood[along>218] *= .28
    wood[(along>223)&(along<227)] = (231, 159, 63)
    blend(im, wood, np.minimum(along, w+.5-abs(across)))


def frames(detail):
    # Two straight center hits. The cue ball stops at each collision.
    y, x = np.indices((H, W), dtype='f')
    if detail:
        x, y = x/2.9+18, y/2.9+18
    cloth = table(x, y)
    for f in range(1 if detail else 120):
        im = cloth.copy()
        if detail:
            ball(im, x, y, STOP+.62*(LEFT-STOP), RED, R)
        else:
            first = f < 42
            center, dest = (STOP-(RIGHT-STOP)/3, RIGHT) if first else (STOP, LEFT)
            unit = (dest-center)/np.linalg.norm(dest-center)
            contact = STOP if first else STOP+.62*(LEFT-STOP)-unit*2*R
            target = contact+unit*2*R
            hit, collision, drop = (12, 18, 38) if first else (84, 92, 103)
            t = np.clip((f-hit)/(collision-hit), 0, 1)
            white = center+(contact-center)*t
            if first:
                ball(im, x, y, STOP+.62*(LEFT-STOP), RED, R)
            if f <= drop:
                s = np.clip((f-collision)/(drop-collision), 0, 1)
                p = target + (dest-target)*(1.14*s-.14*s*s)
                ball(im, x, y, p, YELLOW if first else RED, R*min(1., (drop-f+1)/2))
            ball(im, x, y, white, WHITE, R)
            if f < hit+9:
                draw = min(1., max(0., (hit-f)/6)) * max(0., 1.-(hit-f)/25)
                pull = 14*min(1, max(0, (hit-f)/5)) + 86*draw + max(0, f-hit-3)*22
                cue(im, x, y, center-unit*(R+pull), unit)
        yield np.clip(im, 0, 255).astype('uint8').tobytes()


def encode(folder, detail, ffmpeg):
    # Dry contact noises only. No soundtrack or third-party audio.
    rate = 48000
    pcm = np.zeros((42 if detail else 120)*rate//FPS)
    if not detail:
        rng = np.random.default_rng(22311)
        for f, length, peak in [(12,.013,.65), (18,.022,.52), (38,.041,.25),
                                (84,.013,.65), (92,.022,.52), (103,.041,.25)]:
            start = f*rate//FPS
            noise = rng.uniform(-1, 1, 6000)
            if length > .03:
                noise = np.convolve(noise, np.ones(18)/5, mode='same')
            pcm[start:start+len(noise)] = peak*noise*np.exp(-np.arange(len(noise))/(length*rate))
    with TemporaryDirectory() as temp:
        audio = Path(temp)/'contacts.wav'
        with wave.open(str(audio), 'wb') as out:
            out.setparams((1, 2, rate, 0, 'NONE', 'not compressed'))
            out.writeframes((pcm.clip(-1, 1)*32767).astype('<i2').tobytes())
        target = folder/('detail.mp4' if detail else 'table.mp4')
        cmd = [ffmpeg, '-v', 'error', '-n', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
               '-s', f'{W}x{H}', '-r', str(FPS), '-i', '-', '-i', str(audio),
               '-c:v', 'libx264', '-preset', 'fast', '-crf', '15', '-pix_fmt', 'yuv420p',
               '-c:a', 'aac', '-b:a', '160k', str(target)]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for data in frames(detail):
                for _ in range(42 if detail else 1):
                    proc.stdin.write(data)
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError(f'Could not encode {target}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('output', type=Path, help='New folder for the sources, plans and results')
    args = parser.parse_args()
    folder = args.output.resolve()
    ffmpeg = find_ffmpeg()
    folder.mkdir(parents=True, exist_ok=False)
    for detail in (False, True):
        encode(folder, detail, ffmpeg)
    for name in ('late', 'early'):
        plan = folder/f'{name}.json'
        angles = json.loads((HERE/f'{name}.json').read_text(encoding='utf-8'))
        plan.write_text(json.dumps(angles, indent=2), encoding='utf-8')
        subprocess.run([sys.executable, str(SCRIPTS/'montage.py'), '--cuts', str(plan),
                        '--fps', str(FPS), '--size', '720p', '-o', str(folder/f'{name}.mp4')], check=True)
        # An audio edit at contact can change the attack, even when timing matches.
        # Both picture edits share the same continuous, original table audio.
        clip = folder/f'{name}.mp4'
        locked = folder/f'{name}.locked.mp4'
        subprocess.run([ffmpeg, '-v', 'error', '-n', '-i', str(clip),
                        '-i', str(folder/'table.mp4'), '-map', '0:v:0', '-map', '1:a:0',
                        '-c', 'copy', '-movflags', '+faststart', str(locked)], check=True)
        locked.replace(clip)
    pair = [str(folder/'late.mp4'), str(folder/'early.mp4')]
    subprocess.run([sys.executable, str(SCRIPTS/'check_variants.py'), '--same-audio', *pair],
                   check=True)
    subprocess.run([sys.executable, str(SCRIPTS/'make_compare.py'), *pair,
                    '-o', str(folder/'review.html'), '--labels', 'A', 'B',
                    '--at', '0', '--at', '42f', '--at', '60f', '--at', '84f', '--at', '103f'],
                   check=True)
    print('Open review.html to compare both cuts in', folder)


if __name__ == '__main__':
    main()
