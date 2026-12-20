import json
import logging
import shutil
import subprocess
from dataclasses import dataclass
from datetime import timedelta
from pathlib import Path

from django.conf import settings
from django.utils import timezone

from core.cache import invalidate_catalog_cache
from core.images import THUMBNAIL_MAX_WIDTH

from .models import Video


logger = logging.getLogger(__name__)

THUMBNAIL_SECOND = 10
KEYFRAME_SECONDS = 2
SEGMENT_SECONDS = 4
UPSCALE_TOLERANCE = 1.02


@dataclass(frozen=True)
class Rendition:
    name: str
    box_width: int
    box_height: int
    video_kbps: int


RENDITIONS = [
    Rendition("360p", 640, 360, 800),
    Rendition("480p", 854, 480, 1400),
    Rendition("720p", 1280, 720, 2800),
    Rendition("1080p", 1920, 1080, 5000),
    Rendition("2160p", 3840, 2160, 14000),
]


@dataclass(frozen=True)
class SourceInfo:
    width: int
    height: int
    duration: float
    has_audio: bool

    @property
    def is_portrait(self):
        return self.height > self.width


@dataclass(frozen=True)
class Output:
    rendition: Rendition
    width: int
    height: int


def convert_video(video_id):
    """RQ job: create the HLS renditions (and a thumbnail if none was uploaded) and mark the video ready."""
    video = Video.objects.filter(pk=video_id).first()
    if video is None:
        logger.warning("Video %s no longer exists, skipping conversion", video_id)
        return
    Video.objects.filter(pk=video_id).update(status=Video.Status.PROCESSING)

    try:
        info, outputs = create_renditions(video)
    except Exception:
        logger.exception("Conversion of video %s failed", video_id)
        Video.objects.filter(pk=video_id, source_file=video.source_file.name).update(status=Video.Status.FAILED)
        raise
    mark_ready(video, info, outputs)


def create_renditions(video):
    """Encode into a temporary folder, so a failed conversion leaves nothing behind."""
    source = Path(video.source_file.path)
    info = probe(source)
    outputs = plan_outputs(info)
    if needs_generated_thumbnail(video):
        set_generated_thumbnail(video, extract_thumbnail(source, video.key, info.duration))

    work_dir = video.hls_dir.with_name(f"{video.key}.tmp")
    shutil.rmtree(work_dir, ignore_errors=True)
    try:
        work_dir.mkdir(parents=True)
        encode_hls(source, work_dir, outputs, info)
        publish(work_dir, video.hls_dir)
    except Exception:
        shutil.rmtree(work_dir, ignore_errors=True)
        raise
    return info, outputs


def mark_ready(video, info, outputs):
    """Only if the video did not get a new file in the meantime; the next job takes care of that one."""
    source_name, storage = video.source_file.name, video.source_file.storage
    updated = Video.objects.filter(pk=video.pk, source_file=source_name).update(
        status=Video.Status.READY,
        duration=timedelta(seconds=round(info.duration)),
        max_resolution=outputs[-1].rendition.box_height,
        source_file="",
        updated_at=timezone.now(),
    )
    if not updated:
        logger.info("Video %s got a new file during the conversion; leaving it to the next job", video.pk)
        return
    invalidate_catalog_cache()
    logger.info("Video %s converted (%s)", video.pk, ", ".join(o.rendition.name for o in outputs))
    delete_source(storage, source_name)


def generate_thumbnail(video_id):
    """RQ job: take a frame from the stream when the uploaded thumbnail of a ready video was removed."""
    video = Video.objects.ready().filter(pk=video_id).first()
    if video is None or not needs_generated_thumbnail(video):
        return
    source = Path(video.source_file.path) if video.source_file else video.best_stream_path
    set_generated_thumbnail(video, extract_thumbnail(source, video.key, video.duration.total_seconds()))
    invalidate_catalog_cache()


def needs_generated_thumbnail(video):
    return not video.thumbnail or video.thumbnail_generated


def set_generated_thumbnail(video, name):
    """Only if nobody uploaded a thumbnail in the meantime."""
    updated = Video.objects.filter(pk=video.pk, thumbnail=video.thumbnail.name).update(
        thumbnail=name, thumbnail_generated=True, updated_at=timezone.now()
    )
    if not updated:
        video.thumbnail.storage.delete(name)


def delete_source(storage, name):
    """The upload is not needed after a successful conversion (the HLS renditions are served)."""
    try:
        storage.delete(name)
    except OSError:
        logger.exception("Could not delete source file %s", name)


def run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{cmd[0]} failed: {result.stderr[-2000:]}")
    return result.stdout


def probe(source: Path) -> SourceInfo:
    output = run([
        "ffprobe", "-v", "error",
        "-show_entries", "stream=codec_type,width,height:stream_tags=rotate:stream_side_data=rotation:format=duration",
        "-of", "json", str(source),
    ])
    return parse_probe(json.loads(output))


def parse_probe(data: dict) -> SourceInfo:
    streams = data.get("streams", [])
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    if video is None:
        raise RuntimeError("The file has no video stream.")
    width, height = int(video["width"]), int(video["height"])
    if rotation(video) % 180 == 90:
        width, height = height, width
    return SourceInfo(
        width=width,
        height=height,
        duration=float(data.get("format", {}).get("duration") or 0),
        has_audio=any(s.get("codec_type") == "audio" for s in streams),
    )


def rotation(stream: dict) -> int:
    angle = stream.get("tags", {}).get("rotate")
    if angle is None:
        angle = next((d["rotation"] for d in stream.get("side_data_list", []) if "rotation" in d), 0)
    return abs(int(float(angle)))


def even(value: float) -> int:
    return max(2, round(value / 2) * 2)


def fit(info: SourceInfo, rendition: Rendition) -> tuple[float, int, int]:
    """Scale factor and size to fit the source into the rendition box (box turned for portrait videos)."""
    box_w, box_h = rendition.box_width, rendition.box_height
    if info.is_portrait:
        box_w, box_h = box_h, box_w
    factor = min(box_w / info.width, box_h / info.height)
    applied = min(factor, 1.0)
    return factor, even(info.width * applied), even(info.height * applied)


def plan_outputs(info: SourceInfo) -> list[Output]:
    """Every rendition the source is big enough for (never upscale), at least the smallest one."""
    outputs = []
    for rendition in RENDITIONS:
        factor, width, height = fit(info, rendition)
        if factor <= UPSCALE_TOLERANCE:
            outputs.append(Output(rendition, width, height))
    if not outputs:
        _, width, height = fit(info, RENDITIONS[0])
        outputs.append(Output(RENDITIONS[0], width, height))
    return outputs


def build_hls_command(source: Path, work_dir: Path, outputs: list[Output], info: SourceInfo) -> list[str]:
    """One ffmpeg run: the source is decoded once and encoded into all renditions in parallel."""
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(source), "-filter_complex", scale_filter(outputs)]
    for i, output in enumerate(outputs):
        cmd += stream_args(i, output.rendition.video_kbps, info.has_audio)
    cmd += codec_args(info.has_audio)
    cmd += hls_args(work_dir, outputs, info.has_audio)
    return cmd


def scale_filter(outputs: list[Output]) -> str:
    """Split the picture once per rendition and scale each copy."""
    splits = "".join(f"[s{i}]" for i in range(len(outputs)))
    scales = ";".join(f"[s{i}]scale={o.width}:{o.height}[v{i}]" for i, o in enumerate(outputs))
    return f"[0:v]split={len(outputs)}{splits};{scales}"


def stream_args(index: int, kbps: int, has_audio: bool) -> list[str]:
    args = [
        "-map", f"[v{index}]",
        f"-b:v:{index}", f"{kbps}k", f"-maxrate:v:{index}", f"{kbps}k", f"-bufsize:v:{index}", f"{kbps * 2}k",
    ]
    return args + ["-map", "0:a:0"] if has_audio else args


def codec_args(has_audio: bool) -> list[str]:
    video = [
        "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-sc_threshold", "0", "-force_key_frames", f"expr:gte(t,n_forced*{KEYFRAME_SECONDS})",
    ]
    audio = ["-c:a", "aac", "-b:a", "128k", "-ac", "2", "-ar", "48000"]
    return video + audio if has_audio else video


def hls_args(work_dir: Path, outputs: list[Output], has_audio: bool) -> list[str]:
    stream_map = " ".join(
        f"v:{i},a:{i},name:{o.rendition.name}" if has_audio else f"v:{i},name:{o.rendition.name}"
        for i, o in enumerate(outputs)
    )
    return [
        "-f", "hls",
        "-hls_time", str(SEGMENT_SECONDS),
        "-hls_playlist_type", "vod",
        "-hls_flags", "independent_segments",
        "-hls_segment_filename", str(work_dir / "%v_%03d.ts"),
        "-master_pl_name", "master.m3u8",
        "-var_stream_map", stream_map,
        str(work_dir / "%v.m3u8"),
    ]


def encode_hls(source: Path, work_dir: Path, outputs: list[Output], info: SourceInfo):
    run(build_hls_command(source, work_dir, outputs, info))


def publish(work_dir: Path, hls_dir: Path):
    """Swap the finished renditions in at the end, so a re-conversion never breaks the running stream."""
    shutil.rmtree(hls_dir, ignore_errors=True)
    work_dir.rename(hls_dir)


def extract_thumbnail(source: Path, key: str, duration: float) -> str:
    """Extract a frame and return its storage name (relative to MEDIA_ROOT)."""
    name = f"thumbnails/generated/{key}.jpg"
    target = Path(settings.MEDIA_ROOT) / name
    target.parent.mkdir(parents=True, exist_ok=True)
    timestamp = min(THUMBNAIL_SECOND, duration / 2)
    run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{timestamp:.3f}", "-i", str(source),
        "-frames:v", "1",
        "-vf", f"scale='min({THUMBNAIL_MAX_WIDTH},iw)':-2",
        "-q:v", "3",
        str(target),
    ])
    return name
