"""Composite the 4K BaiQi dance film and verify the picture and original recording."""

import argparse
from bisect import bisect_right
from dataclasses import asdict
import json
import math
from pathlib import Path
import subprocess
import time

import cv2
import numpy as np

from baiqi_cosmic_graphics import FPS, PLATES, SCENES, SIZE, build_assets
from run_baiqi_dance_video import DEFAULT_YURIE_AUDIO, DEFAULT_YURIE_AUDIO_START, MOTIONS, ROOT, digest, write_atomic


STARTS = [scene.start for scene in SCENES]
DISSOLVE = 80
END_FRAME = 6542
VARIANT = "baiqi_217_nape_blend_ramp"
MODEL_HASHES = {
    "coat_off": "ec3968c534d58b4e123f9851f5b74964eba6d10aa1ef07bc029ef0f6dc64c1aa",
    "coat_on": "806550b950d657fa8dbebdfe1557f880e45dbfa313203012b06c3bfcb0d27162",
}
CROP = (288, 0, 2592, 2160)
COAT_PROJECTION = (3360, 1890)
COAT_CROP = (252, 0, 2268, 1890)
OUTPUT = ROOT / "output/baiqi_dance/gokuraku_jodo"
WORK = ROOT / "artifacts/baiqi_171_turn_contact_review/dance_cosmic_217_4k"
COAT_PLAN = "camera_plan.json"
SHOTS = (
    (0., .63, .574, .835), (17., .68, .564, .865), (43., .78, .535, .898),
    (78., .87, .496, .918), (114., .82, .487, .90), (150., .85, .478, .91),
    (180., .77, .502, .875), (203., .66, .548, .842), (218.1, .52, .585, .799),
)
SHOT_TIMES = [row[0] for row in SHOTS]
RIM_RECEIPT = Path("rim_reframing/foreground_0000_6542.json")
RIM_PLAN = Path("rim_reframing/plan.json")
IDENTITY_FIELDS = ("variant", "fbx_sha256", "vmd_sha256", "form", "hair_albedo_sha256", "samples", "step",
                   "resolution", "crop_xyxy", "camera_plan_sha256")


def read_png(path, mode):
    image = cv2.imdecode(np.fromfile(path, dtype=np.uint8), mode)
    if image is None:
        raise ValueError(f"Unreadable image {path}")
    return image


def overlay(destination, source, opacity=1.):
    if opacity <= 0.:
        return
    alpha = source[:, :, 3].copy()
    colors = cv2.cvtColor(source, cv2.COLOR_BGRA2BGR)
    if opacity >= 1.:
        cv2.copyTo(colors, cv2.compare(alpha, 255, cv2.CMP_EQ), destination)
    active = cv2.findNonZero(cv2.inRange(alpha, 1, 254 if opacity >= 1. else 255))
    if active is None:
        return
    x, y = active.reshape(-1, 2).T
    fraction = np.float32(opacity / 255.) * alpha[y, x, None]
    destination[y, x] = np.rint(colors[y, x] * fraction + destination[y, x] * (1. - fraction)).astype(np.uint8)


def smooth(value):
    value = min(1., max(0., value))
    return value * value * (3. - 2. * value)


class Canvas:
    def __init__(self, work, use_platform_plan=False, form="coat_off", streaming=False):
        self.work = work
        assets = work / "graphics"
        self.skies = {key: read_png(assets / f"solitary_{key}.png", cv2.IMREAD_COLOR) for key in PLATES}
        legacy_fix = form == "coat_off" and (use_platform_plan or (work / RIM_RECEIPT).is_file())
        self.check_frame_bounds = legacy_fix or form == "coat_on"
        self.corrected = set(map(int, json.loads((work / RIM_PLAN).read_bytes()))) if legacy_fix else set()
        self.crop = COAT_CROP if form == "coat_on" else CROP
        self.streaming = streaming

    def atmosphere(self, canvas, time, dx, dy):
        for index, (x, y) in enumerate(((710, 582), (2818, 671), (3160, 1235), (1340, 405), (480, 1420))):
            shimmer = .5 + .5 * math.sin(time * (.14 + .06 * index) + index * 1.4)
            self.flare(canvas, x - dx, y - dy, shimmer ** 3)

    @staticmethod
    def flare(canvas, x, y, pulse):
        r = 7
        gy, gx = np.ogrid[-r:r + 1, -r:r + 1]
        light = np.exp(-(gx * gx + gy * gy) / 4.9) * (.10 + .26 * pulse)
        patch = canvas[y - r:y + r + 1, x - r:x + r + 1]
        color = np.array((218., 202., 179.))
        patch[:] = np.rint(patch * (1. - light[..., None]) + color * light[..., None]).astype(np.uint8)

    @staticmethod
    def shot(time):
        index = min(len(SHOTS) - 2, bisect_right(SHOT_TIMES, time) - 1)
        first, after = SHOTS[index], SHOTS[index + 1]
        fraction = smooth((time - first[0]) / (after[0] - first[0]))
        return tuple(a + fraction * (b - a) for a, b in zip(first[1:], after[1:], strict=True))

    def render(self, index, source_frame=None):
        seconds = index / FPS
        dx = round(96. + 68. * math.sin(.036 * seconds - .5))
        dy = round(50. + 39. * math.sin(.023 * seconds + .15))
        scene_index = bisect_right(STARTS, index) - 1
        scene = SCENES[scene_index]
        incoming = smooth((index - scene.start) / DISSOLVE) if scene_index else 1.
        new_sky = scene.key
        previous_sky = SCENES[max(0, scene_index - 1)].key
        region = np.s_[dy:dy + SIZE[1], dx:dx + SIZE[0]]
        picture = self.skies[new_sky][region].copy()
        if new_sky != previous_sky and incoming < 1.:
            cv2.addWeighted(self.skies[previous_sky][region], 1. - incoming, picture, incoming, 0., dst=picture)
        self.atmosphere(picture, seconds, dx, dy)
        frame = index if source_frame is None else source_frame
        source = self.work / "rim_reframing" if frame in self.corrected else self.work
        path = source / "foreground" / f"frame_{frame:06d}.png"
        if frame in self.corrected or self.streaming:
            until = time.monotonic() + 180.
            while not path.is_file():
                if time.monotonic() > until:
                    raise TimeoutError(f"Foreground frame did not arrive at {path}")
                time.sleep(.3)
        foreground = read_png(path, cv2.IMREAD_UNCHANGED)
        sx0, sy0, sx1, sy1 = self.crop
        assert foreground.shape == (sy1 - sy0, sx1 - sx0, 4)
        x0, y0, x1, y1 = CROP
        if np.any(foreground[:, (0, -1), 3]) or self.check_frame_bounds and np.any(foreground[(0, -1), :, 3]):
            raise ValueError(f"Render {frame} reached the foreground crop")
        scale, center_x, floor_y = self.shot(seconds)
        width, height = round(scale * (x1 - x0)), round(scale * (y1 - y0))
        assert width <= foreground.shape[1] and height <= foreground.shape[0]
        actor = cv2.resize(foreground, (width, height), interpolation=cv2.INTER_AREA)
        left = round(center_x * SIZE[0] - scale * (SIZE[0] * .389 - x0))
        top = round(floor_y * SIZE[1] - 2070. * scale)
        assert 0 <= left <= SIZE[0] - width and 0 <= top <= SIZE[1] - height
        overlay(picture[top:top + height, left:left + width], actor)
        if index < 30 or index > END_FRAME - 60:
            cv2.convertScaleAbs(picture, dst=picture, alpha=smooth(min(index / 30., (END_FRAME - index) / 60.)))
        return picture


def verify_foreground(work, start, end, form="coat_off", prefix_only=False, selection=None):
    if form == "coat_on":
        spans = ((0, 599),) if prefix_only or end < END_FRAME else ((0, 599), (600, 3271), (3272, END_FRAME))
    elif (start, end) == (0, END_FRAME):
        spans = ((0, 3271), (3272, END_FRAME))
    else:
        spans = ((0, 23),)
    parts = []
    for a, b in spans:
        path = work / f"foreground_{a:04d}_{b:04d}.json"
        limit = time.monotonic() + 45.
        while form == "coat_on" and not path.exists() and time.monotonic() < limit:
            time.sleep(.5)
        part = json.loads(path.read_bytes())
        assert [item["source"] for item in part["frames"]] == list(range(a, b + 1))
        parts.append(part)
    first = parts[0]
    assert all(all(part[field] == first[field] for field in IDENTITY_FIELDS) for part in parts)
    variant = selection["appearance"] if selection else VARIANT
    model_hashes = selection["model_sha256"] if selection else MODEL_HASHES
    assert first["variant"] == variant and first["form"] == form and first["fbx_sha256"] == model_hashes[form]
    assert first["step"] == 1
    projection, crop = (COAT_PROJECTION, COAT_CROP) if form == "coat_on" else (SIZE, CROP)
    assert tuple(first["resolution"]) == projection and tuple(first["crop_xyxy"]) == crop
    if form == "coat_on":
        assert first["camera_plan_sha256"] == digest(work / COAT_PLAN)
    if len(parts) > 1:
        assert [item["source"] for part in parts for item in part["frames"]] == list(range(END_FRAME + 1))
    return {field: first[field] for field in IDENTITY_FIELDS}


def verify_platform(work, original):
    path = work / RIM_RECEIPT
    deadline = time.monotonic() + 90.
    while not path.is_file():
        if time.monotonic() > deadline:
            raise TimeoutError(f"The platform framing receipt was not completed at {path}")
        time.sleep(.5)
    rim = json.loads(path.read_bytes())
    assert all(rim[field] == original[field] for field in IDENTITY_FIELDS if field != "camera_plan_sha256")
    plan = work / RIM_PLAN
    frames = [item["source"] for item in rim["frames"]]
    assert frames == sorted(map(int, json.loads(plan.read_bytes()))) and digest(plan) == rim["camera_plan_sha256"]
    return {"platform_reframed_frames": len(frames), "platform_camera_plan_sha256": rim["camera_plan_sha256"]}


def plan_platform(work):
    source = work.parent / "dance_video_212_720p/framing_plan.json"
    original = json.loads(source.read_bytes())
    shifts, heights = np.array([original.get(str(frame), (0., 1.98)) for frame in range(END_FRAME + 1)]).T
    up = math.hypot(.25, 3.6) / math.sqrt(.25**2 + 3.6**2 + .31**2)
    # The circular platform extends below the feet in this slightly elevated view.
    deck_low = (.83 + .008 + .036) * up + .86 * math.sqrt(1. - up**2)
    minimum_height = (deck_low + shifts) * SIZE[1] / (SIZE[1] / 2. - 16.)
    required = np.maximum(0., minimum_height - heights)
    smooth_height = required.copy()
    for distance in range(1, 14):
        factor = .5 + .5 * math.cos(math.pi * distance / 14.)
        smooth_height[:-distance] = np.maximum(smooth_height[:-distance], factor * required[distance:])
        smooth_height[distance:] = np.maximum(smooth_height[distance:], factor * required[:-distance])
    changes = {str(i): [shifts[i], heights[i] + smooth_height[i]] for i in np.flatnonzero(smooth_height > 1.e-5)}
    output = work / RIM_PLAN
    output.parent.mkdir(exist_ok=True)
    write_atomic(output, (json.dumps(changes, separators=(",", ":")) + "\n").encode("utf-8"))
    print(f"Platform framing adjusts {len(changes)} frames", flush=True)


def plan_coat_on(work):
    original = json.loads((WORK.parent / "dance_video_212_720p/framing_plan.json").read_bytes())
    rim = json.loads((WORK / RIM_PLAN).read_bytes())
    scan = json.loads((work / "framing_scan.json").read_bytes())
    assert set(scan) == {str(frame) for frame in range(END_FRAME + 1)}
    original.update(rim)
    shifts, heights = np.array([original.get(str(frame), (0., 1.98)) for frame in range(END_FRAME + 1)]).T
    low, high = np.array([scan[str(frame)] for frame in range(END_FRAME + 1)]).T
    assert np.isfinite(low).all() and np.isfinite(high).all() and (low < high).all()
    need = np.maximum(high - shifts, shifts - low) + .055
    extra = np.maximum(0., 2. * need - heights)
    eased = extra.copy()
    for distance in range(1, 15):
        weight = .5 + .5 * math.cos(math.pi * distance / 15.)
        eased[:-distance] = np.maximum(eased[:-distance], weight * extra[distance:])
        eased[distance:] = np.maximum(eased[distance:], weight * extra[:-distance])
    heights += eased
    assert np.all(high - shifts + .055 <= heights / 2. + 1.e-8)
    assert np.all(shifts - low + .055 <= heights / 2. + 1.e-8)
    plan = {str(i): [shifts[i], heights[i]] for i in range(END_FRAME + 1)}
    write_atomic(work / COAT_PLAN, (json.dumps(plan, separators=(",", ":")) + "\n").encode("utf-8"))
    print(f"Coat-on framing checked in {len(plan)} poses; extra fitting in {np.count_nonzero(eased)} frames", flush=True)


def encode(work, filename, start, end, form="coat_off", selection=None):
    width, height = SIZE
    count = end - start + 1
    duration = count / FPS
    source_audio_start = DEFAULT_YURIE_AUDIO_START + start / FPS
    full = (start, end) == (0, END_FRAME)
    streaming = full and form == "coat_on"
    configuration = verify_foreground(work, start, end, form, prefix_only=streaming, selection=selection)
    if filename.exists():
        raise FileExistsError(filename)
    temporary = filename.with_name(f"{filename.stem}.partial.mp4")
    command = ["ffmpeg", "-hide_banner", "-v", "error", "-nostdin", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24",
               "-s", f"{width}x{height}", "-r", str(FPS), "-i", "pipe:0", "-ss", f"{source_audio_start:.9f}",
               "-i", str(DEFAULT_YURIE_AUDIO), "-map", "0:v:0", "-map", "1:a:0", "-t", f"{duration:.9f}",
               "-vf", "scale=in_range=full:out_range=tv:out_color_matrix=bt709,format=yuv420p", "-c:v", "h264_nvenc",
               "-preset", "p5", "-tune", "hq", "-rc", "vbr", "-cq", "17", "-b:v", "0", "-maxrate", "56M", "-bufsize", "112M",
               "-profile:v", "high", "-g", "60", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
               "-color_range", "tv", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-movflags", "+faststart",
               "-metadata", "title=BaiQi · Gokuraku Jodo · Deep Space",
               "-metadata", f"comment={MOTIONS['yurie']['credits']}", str(temporary)]
    canvas = Canvas(work, use_platform_plan=full, form=form, streaming=streaming)
    process = subprocess.Popen(command, stdin=subprocess.PIPE)
    try:
        for frame in range(start, end + 1):
            image = canvas.render(frame)
            process.stdin.write(memoryview(image).cast("B"))
            if frame % 180 == 0 or frame == end:
                print(f"COSMIC_FILM_FRAME {frame}/{end}", flush=True)
        process.stdin.close()
        if process.wait():
            raise RuntimeError("The video encoder did not finish successfully")
    finally:
        if process.poll() is None:
            process.terminate()
            process.wait()

    if streaming:
        assert verify_foreground(work, start, end, form, selection=selection) == configuration
    elif full:
        configuration.update(verify_platform(work, configuration))
    info = verify_movie(temporary, count, source_audio_start)
    subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-nostdin", "-i", str(temporary),
                    "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"], check=True)
    report = {**configuration, **info, "frame_range": [start, end],
              "foreground_projection": configuration["resolution"], "resolution": SIZE,
              "stage": {"plate_sha256": {key: digest(work / f"{key}_ground_plate.png") for key in PLATES},
                        "scenes": [asdict(item) for item in SCENES], "shot_positions": SHOTS,
                        "in_frame_typography": False},
              "audio_source": str(DEFAULT_YURIE_AUDIO.relative_to(ROOT)), "audio_source_sha256": digest(DEFAULT_YURIE_AUDIO),
              "audio_source_start_seconds": source_audio_start, "motion_credit": MOTIONS["yurie"]["credits"],
              "sha256": digest(temporary)}
    if selection:
        report["offline_model_version"] = selection["selected_offline_version"]
    temporary.replace(filename)
    write_atomic(filename.with_suffix(".json"), (json.dumps(report, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    print(filename, flush=True)


def mono(path, at, length):
    args = ["ffmpeg", "-v", "error", "-ss", f"{at:.6f}", "-i", str(path), "-t", str(length), "-vn",
            "-ac", "1", "-ar", "4000", "-f", "f32le", "-"]
    return np.frombuffer(subprocess.check_output(args), dtype="<f4").astype(np.float64)


def verify_movie(path, count, offset):
    probe = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)]))
    video, = (stream for stream in probe["streams"] if stream["codec_type"] == "video")
    audio, = (stream for stream in probe["streams"] if stream["codec_type"] == "audio")
    assert (video["width"], video["height"]) == SIZE and video["avg_frame_rate"] == "30/1" and int(video["nb_frames"]) == count
    assert video["codec_name"] == "h264" and video["color_space"] == "bt709" and video["color_range"] == "tv"
    assert audio["codec_name"] == "aac" and audio["channels"] == 2
    length = float(probe["format"]["duration"])
    assert abs(length - count / FPS) < .05
    alignment = []
    for at in ((0., 76., 164.) if count == END_FRAME + 1 else (0.,)):
        span = min(6., length - at)
        original = mono(DEFAULT_YURIE_AUDIO, offset + at, span)
        actual = mono(path, at, span)
        size = min(len(original), len(actual)) - 220
        reference = original[220:size]
        lag_range = range(-180, 181)
        values = [float(np.dot(reference, actual[220 + lag:size + lag]) /
                        (np.linalg.norm(reference) * np.linalg.norm(actual[220 + lag:size + lag]))) for lag in lag_range]
        lag = lag_range[int(np.argmax(values))]
        assert max(values) >= .96 and abs(lag) <= 16, (at, lag, max(values))
        alignment.append({"playback_seconds": at, "correlation": max(values), "timing_difference_seconds": lag / 4000.})
    return {"video_codec": video["codec_name"], "color_space": video["color_space"], "duration_seconds": length,
            "frames": count, "fps": FPS, "audio_codec": audio["codec_name"], "audio_channels": audio["channels"],
            "audio_alignment": alignment}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("assets", "stills", "preview", "platform-plan", "finish"))
    parser.add_argument("--form", choices=MODEL_HASHES, default="coat_off")
    parser.add_argument("--work", type=Path)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--model-selection", type=Path)
    args = parser.parse_args()
    selection = json.loads(args.model_selection.read_bytes()) if args.model_selection else None
    model_version = int(selection["selected_offline_version"]) if selection else 217
    work = WORK.with_name(f"dance_cosmic_{model_version}_4k")
    args.work = args.work or (work.with_name(f"{work.name}_coat_on") if args.form == "coat_on" else work)
    cv2.setNumThreads(4)
    if args.mode == "assets":
        print(build_assets(args.work), flush=True)
        return
    if args.mode == "platform-plan":
        (plan_coat_on if args.form == "coat_on" else plan_platform)(args.work)
        return
    if args.mode == "stills":
        canvas = Canvas(args.work, form=args.form)
        for key, timeline, pose in (("opening", 90, 14), ("nebula", 1270, 165), ("orbit", 2650, 4320), ("light", 5030, 6140)):
            still = canvas.render(timeline, source_frame=pose)
            path = args.work / f"solitary_{key}.jpg"
            assert cv2.imwrite(str(path), still, (cv2.IMWRITE_JPEG_QUALITY, 94))
        return
    args.output.mkdir(parents=True, exist_ok=True)
    preview = args.mode == "preview"
    version = "_CoatOn" if args.form == "coat_on" else ""
    filename = args.output / f"BaiQi_{model_version}_Gokuraku_Jodo_DeepSpace_4K{version}{'_preview' if preview else ''}.mp4"
    encode(args.work, filename, 0, 599 if preview else END_FRAME, args.form, selection=selection)


if __name__ == "__main__":
    main()
