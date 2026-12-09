import re
from datetime import date, timedelta
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile

from video import tasks
from video.models import Video, validate_not_in_future
from video.tasks import SourceInfo, build_hls_command, plan_outputs

VIDEOS_URL = "/api/videos/"


def upload(name="movie.mp4"):
    return SimpleUploadedFile(name, b"fake", content_type="video/mp4")


def make_video(title="Mein Film", **kwargs):
    kwargs.setdefault("source_file", upload())
    return Video.objects.create(title=title, **kwargs)


def make_ready_video(title="Ready", **kwargs):
    return Video.objects.create(title=title, status=Video.Status.READY, **kwargs)


@pytest.fixture
def mock_enqueue():
    with patch("video.signals.enqueue_conversion") as mock:
        yield mock


@pytest.mark.django_db(transaction=True)
class TestVideoModel:
    def test_key_is_unique_slug_of_title(self, mock_enqueue):
        assert make_video().key == "mein-film"
        assert make_video().key == "mein-film-2"

    def test_new_upload_is_converted_once(self, mock_enqueue):
        video = make_video()
        video.title = "Changed"
        video.save()

        mock_enqueue.assert_called_once_with(video.pk)

    def test_replacing_the_file_converts_again_and_deletes_old_file(self, mock_enqueue, media_root):
        video = make_video()
        old_path = media_root / video.source_file.name
        Video.objects.filter(pk=video.pk).update(status=Video.Status.READY)
        video.refresh_from_db()

        video.source_file = upload("better.mp4")
        video.save()

        assert mock_enqueue.call_count == 2
        assert video.status == Video.Status.PENDING
        assert not old_path.exists()

    def test_delete_removes_media_files(self, mock_enqueue, media_root):
        video = make_video()
        video.hls_dir.mkdir(parents=True)
        (video.hls_dir / "master.m3u8").write_text("#EXTM3U")
        source_path = media_root / video.source_file.name

        video.delete()

        assert not source_path.exists()
        assert not video.hls_dir.exists()

    def test_release_year_must_not_be_in_future(self):
        validate_not_in_future(date.today().year)
        with pytest.raises(ValidationError):
            validate_not_in_future(date.today().year + 1)


@pytest.mark.django_db(transaction=True)
class TestConvertVideo:
    def test_success_marks_ready_and_deletes_source(self, mock_enqueue, media_root):
        video = make_video()
        source_path = media_root / video.source_file.name

        def fake_encode(source, work_dir, outputs, info):
            (work_dir / "master.m3u8").write_text("#EXTM3U")

        with patch.object(tasks, "probe", return_value=SourceInfo(1920, 1080, 75.4, has_audio=True)), \
             patch.object(tasks, "encode_hls", side_effect=fake_encode), \
             patch.object(tasks, "extract_poster", return_value="posters/mein-film.jpg"):
            tasks.convert_video(video.pk)

        video.refresh_from_db()
        assert video.status == Video.Status.READY
        assert video.duration == timedelta(seconds=75)
        assert video.max_resolution == 1080
        assert video.poster.name == "posters/mein-film.jpg"
        assert not video.source_file
        assert not source_path.exists()
        assert (video.hls_dir / "master.m3u8").exists()
        assert not video.hls_dir.with_name("mein-film.tmp").exists()

    def test_failure_marks_failed_and_keeps_source(self, mock_enqueue, media_root):
        video = make_video()
        source_path = media_root / video.source_file.name

        with patch.object(tasks, "probe", side_effect=RuntimeError("ffprobe failed")):
            with pytest.raises(RuntimeError):
                tasks.convert_video(video.pk)

        video.refresh_from_db()
        assert video.status == Video.Status.FAILED
        assert source_path.exists()

    def test_reconversion_keeps_old_stream_when_it_fails(self, mock_enqueue):
        video = make_video()
        video.hls_dir.mkdir(parents=True)
        (video.hls_dir / "master.m3u8").write_text("old stream")

        with patch.object(tasks, "probe", return_value=SourceInfo(1920, 1080, 60, has_audio=True)), \
             patch.object(tasks, "encode_hls", side_effect=RuntimeError("ffmpeg failed")):
            with pytest.raises(RuntimeError):
                tasks.convert_video(video.pk)

        assert (video.hls_dir / "master.m3u8").read_text() == "old stream"


def sizes(width, height):
    info = SourceInfo(width, height, 60, has_audio=True)
    return [(o.rendition.name, o.width, o.height) for o in plan_outputs(info)]


class TestRenditionPlan:
    def test_4k_source_gets_all_renditions(self):
        assert [name for name, _, _ in sizes(3840, 2160)] == ["360p", "480p", "720p", "1080p", "2160p"]

    def test_never_upscales(self):
        assert [name for name, _, _ in sizes(1280, 720)] == ["360p", "480p", "720p"]

    def test_tiny_source_keeps_its_size(self):
        assert sizes(320, 240) == [("360p", 320, 240)]

    def test_widescreen_movie_keeps_1080p_and_aspect_ratio(self):
        assert sizes(1920, 800)[-1] == ("1080p", 1920, 800)

    def test_portrait_video_is_not_squeezed(self):
        assert sizes(1080, 1920)[-1] == ("1080p", 1080, 1920)
        assert sizes(1080, 1920)[0] == ("360p", 360, 640)


class TestHlsCommand:
    def test_single_run_with_all_renditions(self, tmp_path):
        info = SourceInfo(3840, 2160, 60, has_audio=True)
        cmd = build_hls_command(tmp_path / "in.mp4", tmp_path, plan_outputs(info), info)

        assert cmd.count("ffmpeg") == 1
        assert "[0:v]split=5" in cmd[cmd.index("-filter_complex") + 1]
        assert cmd[cmd.index("-var_stream_map") + 1].endswith("v:4,a:4,name:2160p")
        assert cmd.count("0:a:0") == 5

    def test_video_without_audio(self, tmp_path):
        info = SourceInfo(1280, 720, 60, has_audio=False)
        cmd = build_hls_command(tmp_path / "in.mp4", tmp_path, plan_outputs(info), info)

        assert "0:a:0" not in cmd
        assert "-c:a" not in cmd
        assert cmd[cmd.index("-var_stream_map") + 1] == "v:0,name:360p v:1,name:480p v:2,name:720p"


@pytest.mark.django_db
class TestVideoApi:
    def test_requires_login(self, api_client):
        assert api_client.get(VIDEOS_URL).status_code == 401

    def test_lists_only_ready_videos_with_absolute_urls(self, auth_client):
        make_video(title="Pending")
        make_ready_video(duration=timedelta(minutes=6, seconds=4))

        response = auth_client.get(VIDEOS_URL)

        assert response.status_code == 200
        videos = response.json()
        assert [v["title"] for v in videos] == ["Ready"]
        assert videos[0]["key"] == "ready"
        assert videos[0]["duration"] == "00:06:04"
        assert re.fullmatch(r"http://testserver/media/secure/[\w-]{22}/\d+/hls/ready/master\.m3u8", videos[0]["hls_url"])

    def test_list_cache_is_invalidated_on_change(self, auth_client):
        video = make_ready_video()
        assert auth_client.get(VIDEOS_URL).json()[0]["title"] == "Ready"

        video.title = "Renamed"
        video.save()

        assert auth_client.get(VIDEOS_URL).json()[0]["title"] == "Renamed"

    def test_retrieve_by_key(self, auth_client):
        make_ready_video()

        assert auth_client.get(f"{VIDEOS_URL}ready/").json()["title"] == "Ready"
        assert auth_client.get(f"{VIDEOS_URL}missing/").status_code == 404


@pytest.mark.django_db
def test_only_video_files_can_be_uploaded():
    video = Video(title="Not a video", source_file=SimpleUploadedFile("notes.pdf", b"%PDF"))

    with pytest.raises(ValidationError) as error:
        video.full_clean()

    assert "source_file" in error.value.message_dict
