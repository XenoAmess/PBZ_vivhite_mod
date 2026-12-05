"""Render a saved dance motion on BaiQi and encode an MP4 with optional audio."""

import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
from zipfile import ZipFile


ROOT = Path(__file__).resolve().parents[1]
RESOURCES = ROOT / 'resources/third_party/gokuraku_jodo'
DEFAULT_MODEL = ROOT / 'output/live2d_delta/baiqi_121_coat_layers/BaiQi_CC0_coat_off.blend'
DEFAULT_YURIE_AUDIO = RESOURCES / 'yurie-bv1us41137fd.m4a'
DEFAULT_YURIE_AUDIO_START = 2.90
DEFAULT_YURIE_AUDIO_CREDIT = 'Audio: GARNiDELiA, user-selected BV1us41137Fd'
BLENDER_SCRIPT = ROOT / 'scripts/render_baiqi_vmd.py'
SOURCE_FPS = 30
MOTIONS = {
    'onzo': {
        'archive': 'onzo-gokuraku-jodo.zip',
        'archive_sha256': 'fb676a35b6a7ccc0f71c1a0329b185b8f41d0c54fbc0b9d1246332870751cd74',
        'member': '極楽浄土.vmd',
        'credits': 'おんぞ (motion); のあん (dance reference); GARNiDELiA (song)',
        'url': 'https://bowlroll.net/file/343534',
        'unit': .08,
        'arm_rest_angle': 32.,
        'foot_width': .018,
    },
    'yurie': {
        'archive': 'yurie-gokuraku-jodo.zip',
        'archive_sha256': '2a66d4728392dc17f4c4e2662b9ddf980322d7a3b1a8746d757b7d9bbd99ce86',
        'member': '極楽上半身2ボーンが長い用.vmd',
        'credits': 'yurie (motion); みうめ (choreography); GARNiDELiA (song)',
        'url': 'https://www.nicovideo.jp/watch/sm29180863',
        'unit': .08,
        'arm_rest_angle': 32.,
        'foot_width': .018,
    },
}


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def write_atomic(path, content):
    temporary = path.with_suffix(f'.{os.getpid()}.partial{path.suffix}')
    temporary.write_bytes(content)
    os.replace(temporary, path)


def resolve_executable(name, explicit, fallback=None):
    if explicit:
        found = shutil.which(explicit)
    else:
        found = shutil.which(name)
        if not found and fallback and fallback.is_file():
            found = str(fallback)
    if not found:
        raise ValueError(f'{name} executable is unavailable. Set --{name} to its path.')
    return found


def member_name(item):
    name = item.filename
    if not item.flag_bits & 0x800:
        name = name.encode('cp437').decode('cp932')
    return name.replace('\\', '/').rsplit('/', 1)[-1]


def load_motion(motion, archive_directory):
    path = archive_directory / motion['archive']
    if digest(path) != motion['archive_sha256']:
        raise ValueError(f'Source ZIP hash mismatch for {path}')
    with ZipFile(path) as archive:
        matches = [item for item in archive.infolist() if member_name(item) == motion['member']]
        if len(matches) != 1 or matches[0].file_size > 32_000_000:
            raise ValueError(f'Expected one bounded {motion["member"]} in {path}')
        content = archive.read(matches[0])
    if not content.startswith(b'Vocaloid Motion Data 0002') or len(content) < 54:
        raise ValueError(f'Invalid VMD in {path}')
    count, = struct.unpack_from('<I', content, 50)
    if not count or len(content) < 54 + count * 111:
        raise ValueError(f'Missing or truncated body motion in {path}')
    last = max(struct.unpack_from('<I', content, 54 + index * 111 + 15)[0] for index in range(count))
    return content, last


def run(arguments, log=None):
    if log is None:
        subprocess.run(arguments, check=True)
        return
    with log.open('w', encoding='utf-8') as stream:
        result = subprocess.run(arguments, stdout=stream, stderr=subprocess.STDOUT, check=False)
    if result.returncode:
        tail = '\n'.join(log.read_text(encoding='utf-8', errors='replace').splitlines()[-18:])
        raise ValueError(f'Blender exited with status {result.returncode}. See {log}\n{tail}')


def encode(args, ffmpeg, name, motion, frames, destination):
    fps = str(Fraction(SOURCE_FPS, args.step))
    cmd = [ffmpeg, '-hide_banner', '-loglevel', 'error', '-nostdin', '-y',
           '-framerate', fps, '-i', str(frames / 'frame_%06d.png')]
    audio = None if args.silent else (args.yurie_audio if name == 'yurie' else args.onzo_audio) or args.audio
    offset = None
    credits = f'{motion["credits"]} | {motion["url"]}'
    audio_credit = args.audio_credit
    if audio:
        use_selected_recording = audio.resolve() == DEFAULT_YURIE_AUDIO
        start = args.yurie_audio_start if name == 'yurie' else args.onzo_audio_start
        if start is None:
            start = DEFAULT_YURIE_AUDIO_START if use_selected_recording else 0.
        offset = start + args.start / SOURCE_FPS
        if use_selected_recording and audio_credit is None:
            audio_credit = DEFAULT_YURIE_AUDIO_CREDIT
        cmd += ['-ss', str(offset), '-i', str(audio), '-map', '0:v:0', '-map', '1:a:0',
                '-af', 'apad', '-shortest', '-c:a', 'aac', '-b:a', '192k']
        if audio_credit:
            credits += f' | {audio_credit}'
    else:
        cmd += ['-an']
    temp = destination.with_suffix(f'.{os.getpid()}.partial.mp4')
    cmd += ['-vf', 'scale=out_color_matrix=bt709:out_range=tv',
            '-c:v', 'libx264', '-preset', 'fast', '-crf', str(args.crf), '-pix_fmt', 'yuv420p',
            '-colorspace', 'bt709', '-color_range', 'tv', '-color_primaries', 'bt709', '-color_trc', 'iec61966-2-1',
            '-metadata', f'title=BaiQi | Gokuraku Jodo | {name}',
            '-metadata', f'comment={credits}',
            '-movflags', '+faststart', str(temp)]
    run(cmd)
    os.replace(temp, destination)
    return {'filename': audio.name, 'sha256': digest(audio), 'start_seconds': offset,
            'credit': audio_credit} if audio else None


def render_motion(args, name, model_hash, executable):
    blender, ffmpeg = executable
    motion = MOTIONS[name]
    vmd, last = load_motion(motion, args.archive_directory)
    end = min(last, args.end) if args.end is not None else last
    if args.start > end:
        raise ValueError(f'The {name} motion ends at VMD frame {last}, before requested start {args.start}')
    config = {
        'model_sha256': model_hash,
        'vmd_sha256': hashlib.sha256(vmd).hexdigest(),
        'render_code_sha256': {script.name: digest(script) for script in (
            BLENDER_SCRIPT, ROOT / 'scripts/render_baiqi_cc0_fitting.py',
            ROOT / 'scripts/run_baiqi_cc0_motion_review.py')},
        'start': args.start,
        'end': end,
        'step': args.step,
        'resolution': [args.width, args.height],
        'samples': args.samples,
        'color_profile': args.color_profile,
        'retarget': {name: motion[name] for name in ('unit', 'arm_rest_angle', 'foot_width')},
    }
    source_env = json.dumps(config, sort_keys=True).encode()
    run_dir = args.output / '_work' / name / hashlib.sha256(source_env).hexdigest()[:20]
    frames = run_dir / 'frames'
    frames.mkdir(parents=True, exist_ok=True)
    source = run_dir / 'motion.vmd'
    write_atomic(source, vmd)
    stem = f'BaiQi_Gokuraku_Jodo_{name}'
    if args.start or end != last or args.step != 1:
        stem += f'_f{args.start}-{end}_step{args.step}'
    if args.output_tag:
        stem += f'_{args.output_tag}'
    destination = args.output / (stem + '.mp4')
    expected = (end - args.start) // args.step + 1
    if not args.encode_only:
        print(f'{name}: rendering {expected} video frames, VMD {args.start}-{end}, log {run_dir / "blender.log"}', flush=True)
        cmd = [blender, '--disable-autoexec', '-b', str(args.model), '-t', str(args.threads),
               '--python-exit-code', '1', '--python', str(BLENDER_SCRIPT), '--',
               '--vmd', str(source), '--out', str(frames), '--start', str(args.start),
               '--end', str(end), '--step', str(args.step), '--width', str(args.width),
               '--height', str(args.height), '--samples', str(args.samples),
               '--color-profile', args.color_profile,
               '--unit', str(motion['unit']), '--arm-rest-angle', str(motion['arm_rest_angle']),
               '--foot-width', str(motion['foot_width']), '--resume']
        run(cmd, run_dir / 'blender.log')
    if any(not (frames / f'frame_{i:06d}.png').is_file() for i in range(expected)):
        raise ValueError(f'Expected {expected} continuous PNG frames in {frames}')
    diagnostics = json.loads((frames / 'diagnostics.json').read_text(encoding='utf-8'))
    audio = encode(args, ffmpeg, name, motion, frames, destination)
    report = {**config, 'motion': motion, 'rendered_frames': expected, 'source_fps': SOURCE_FPS,
              'video_fps': str(Fraction(SOURCE_FPS, args.step)), 'audio': audio,
              'diagnostics': diagnostics, 'video_sha256': digest(destination)}
    write_atomic(destination.with_suffix('.json'), (json.dumps(report, indent=2, ensure_ascii=False) + '\n').encode())
    print(f'{name}: {destination}', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--motion', choices=MOTIONS, action='append', help='Repeat to select multiple motions. Default: yurie.')
    parser.add_argument('--model', type=Path, default=DEFAULT_MODEL)
    parser.add_argument('--archive-directory', type=Path, default=RESOURCES)
    parser.add_argument('--output', type=Path, default=ROOT / 'output/baiqi_dance/gokuraku_jodo')
    parser.add_argument('--blender')
    parser.add_argument('--ffmpeg')
    parser.add_argument('--threads', type=int, default=6)
    parser.add_argument('--start', type=int, default=0, help='First VMD frame at 30 Hz.')
    parser.add_argument('--end', type=int, help='Last VMD frame inclusive. Default: last key.')
    parser.add_argument('--step', type=int, default=1, help='Render every Nth VMD frame at 30/N fps.')
    parser.add_argument('--width', type=int, default=1280)
    parser.add_argument('--height', type=int, default=720)
    parser.add_argument('--samples', type=int, default=8)
    parser.add_argument('--color-profile', choices=('reference104', 'original'), default='reference104')
    parser.add_argument('--crf', type=int, default=18)
    parser.add_argument('--encode-only', action='store_true', help='Use the completed frame cache for these settings.')
    parser.add_argument('--output-tag', help='Append a label to the MP4 and report names.')
    parser.add_argument('--audio', type=Path, help='Use the same recording for both motions.')
    parser.add_argument('--silent', action='store_true', help='Encode without an audio track.')
    parser.add_argument('--audio-credit')
    parser.add_argument('--yurie-audio', type=Path)
    parser.add_argument('--onzo-audio', type=Path)
    parser.add_argument('--yurie-audio-start', type=float)
    parser.add_argument('--onzo-audio-start', type=float, default=56.8)
    args = parser.parse_args()
    if not (min(args.threads, args.step, args.width, args.height, args.samples) > 0 and
            args.width % 2 == args.height % 2 == 0 and 0 <= args.crf <= 51):
        parser.error('Use positive render settings, even width and height, and CRF 0–51.')
    if args.start < 0 or (args.end is not None and args.end < args.start):
        parser.error('Use a valid inclusive range of nonnegative VMD frames.')
    if min(args.yurie_audio_start or 0., args.onzo_audio_start) < 0:
        parser.error('Audio start times must be nonnegative.')
    if args.output_tag and (not args.output_tag.isascii() or
                            not args.output_tag.replace('-', '').replace('_', '').isalnum()):
        parser.error('Use ASCII letters, numerals, hyphens, or underscores in the output tag.')
    try:
        motions = list(dict.fromkeys(args.motion or ['yurie']))
        if 'yurie' in motions and not args.silent and args.audio is None and args.yurie_audio is None:
            args.yurie_audio = DEFAULT_YURIE_AUDIO
        for file in (args.model, args.audio, args.yurie_audio, args.onzo_audio):
            if file and not file.is_file():
                raise ValueError(f'Missing input file {file}')
        tools = (None if args.encode_only else resolve_executable(
                    'blender', args.blender, Path('C:/Program Files/Blender Foundation/Blender 5.3/blender.exe')),
                 resolve_executable('ffmpeg', args.ffmpeg))
        model_hash = digest(args.model)
        for name in motions:
            render_motion(args, name, model_hash, tools)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'{error}\n')


if __name__ == '__main__':
    main()
