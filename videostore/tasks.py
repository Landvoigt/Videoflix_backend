import json
import logging
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

from .models import Video


logger = logging.getLogger(__name__)

POSTER_SECOND = 10


@dataclass(frozen=True)
class Rendition:
    height: int
    video_kbps: int

    @property
    def name(self) -> str:
        return f"{self.height}p"


RENDITIONS = [
    Rendition(360, 800),
    Rendition(480, 1400),
    Rendition(720, 2800),
    Rendition(1080, 5000),
]


@dataclass(frozen=True)
class SourceInfo:
    width: int
    height: int
    duration: float


def convert_video(video_id):
    """RQ job: create poster + HLS renditions for a video and mark it ready."""
    video = Video.objects.filter(pk=video_id).first()
    if video is None:
        logger.warning("Video %s existiert nicht mehr, Konvertierung übersprungen", video_id)
        return
    Video.objects.filter(pk=video_id).update(status=Video.Status.PROCESSING)

    try:
        source = Path(video.video_file.path)
        info = probe(source)
        renditions = select_renditions(info.height)

        hls_dir = video.hls_dir
        shutil.rmtree(hls_dir, ignore_errors=True)
        hls_dir.mkdir(parents=True)
        for rendition in renditions:
            encode_rendition(source, hls_dir, rendition)
        write_master_playlist(hls_dir, renditions, info)

        poster_name = extract_poster(source, video.video_key, info.duration)
    except Exception:
        logger.exception("Konvertierung von Video %s fehlgeschlagen", video_id)
        Video.objects.filter(pk=video_id).update(status=Video.Status.FAILED)
        raise

    original = video.video_file
    video.video_duration = format_duration(info.duration)
    video.poster.name = poster_name
    video.status = Video.Status.READY
    video.video_file = None
    video.save(update_fields=["video_duration", "poster", "status", "video_file"])
    logger.info("Video %s fertig konvertiert (%s)", video_id, ", ".join(r.name for r in renditions))
    delete_original(original)


def delete_original(original):
    """The original upload is not needed after a successful conversion (HLS is served)."""
    try:
        original.storage.delete(original.name)
    except OSError:
        logger.exception("Original %s konnte nicht gelöscht werden", original.name)


def run(cmd):
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"{cmd[0]} fehlgeschlagen: {result.stderr[-2000:]}")
    return result.stdout


def probe(source: Path) -> SourceInfo:
    output = run([
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height:format=duration",
        "-of", "json", str(source),
    ])
    data = json.loads(output)
    stream = data["streams"][0]
    return SourceInfo(
        width=int(stream["width"]),
        height=int(stream["height"]),
        duration=float(data["format"]["duration"]),
    )


def select_renditions(source_height: int) -> list[Rendition]:
    """Never upscale: only renditions up to the source height (at least the smallest one)."""
    return [r for r in RENDITIONS if r.height <= source_height] or RENDITIONS[:1]


def encode_rendition(source: Path, hls_dir: Path, rendition: Rendition):
    kbps = rendition.video_kbps
    run([
        "ffmpeg", "-y", "-v", "error",
        "-i", str(source),
        "-vf", f"scale=-2:{rendition.height}",
        "-c:v", "libx264", "-preset", "veryfast", "-profile:v", "main",
        "-b:v", f"{kbps}k", "-maxrate", f"{kbps}k", "-bufsize", f"{kbps * 2}k",
        "-g", "48", "-keyint_min", "48", "-sc_threshold", "0",
        "-c:a", "aac", "-ar", "48000", "-b:a", "128k",
        "-hls_time", "4",
        "-hls_playlist_type", "vod",
        "-hls_segment_filename", str(hls_dir / f"{rendition.name}_%03d.ts"),
        str(hls_dir / f"{rendition.name}.m3u8"),
    ])


def write_master_playlist(hls_dir: Path, renditions: list[Rendition], info: SourceInfo):
    lines = ["#EXTM3U", "#EXT-X-VERSION:3", ""]
    for r in renditions:
        width = round(info.width * r.height / info.height / 2) * 2
        bandwidth = (r.video_kbps + 128) * 1000
        lines.append(f"#EXT-X-STREAM-INF:BANDWIDTH={bandwidth},RESOLUTION={width}x{r.height}")
        lines.append(f"{r.name}.m3u8")
    (hls_dir / "master.m3u8").write_text("\n".join(lines) + "\n", encoding="utf-8")


def extract_poster(source: Path, video_key: str, duration: float) -> str:
    """Extract a poster frame and return its storage name (relative to MEDIA_ROOT)."""
    name = f"posters/{video_key}.jpg"
    target = Path(settings.MEDIA_ROOT) / name
    target.parent.mkdir(parents=True, exist_ok=True)
    timestamp = min(POSTER_SECOND, duration / 2)
    run([
        "ffmpeg", "-y", "-v", "error",
        "-ss", f"{timestamp:.3f}", "-i", str(source),
        "-frames:v", "1", "-q:v", "3",
        str(target),
    ])
    return name


def format_duration(seconds: float) -> str:
    hours, remainder = divmod(int(seconds), 3600)
    minutes, secs = divmod(remainder, 60)
    return f"{hours:02}:{minutes:02}:{secs:02}"
