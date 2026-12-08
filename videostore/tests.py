from unittest.mock import patch

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from videostore.models import Video
from videostore.tasks import RENDITIONS, format_duration, select_renditions


@pytest.fixture(autouse=True)
def media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    return tmp_path


def make_video(title="Test Video", filename="Mein Film.mp4", **kwargs):
    upload = SimpleUploadedFile(filename, b"fake", content_type="video/mp4")
    return Video.objects.create(title=title, description="desc", video_file=upload, **kwargs)


@pytest.mark.django_db(transaction=True)
class TestVideoModel:
    @patch("videostore.signals.enqueue_video_conversion")
    def test_video_key_is_slug_of_filename_and_unique(self, mock_enqueue):
        first = make_video()
        second = make_video()
        assert first.video_key == "mein-film"
        assert second.video_key == "mein-film-2"

    @patch("videostore.signals.enqueue_video_conversion")
    def test_new_video_is_enqueued_once(self, mock_enqueue):
        video = make_video()
        video.title = "Changed"
        video.save()
        mock_enqueue.assert_called_once_with(video.pk)

    @patch("videostore.signals.enqueue_video_conversion")
    def test_delete_removes_media_files(self, mock_enqueue, media_root):
        video = make_video()
        video.hls_dir.mkdir(parents=True)
        (video.hls_dir / "master.m3u8").write_text("#EXTM3U")
        video_path = media_root / video.video_file.name

        video.delete()

        assert not video_path.exists()
        assert not video.hls_dir.exists()


@pytest.mark.django_db(transaction=True)
class TestVideoInfoView:
    @patch("videostore.signals.enqueue_video_conversion")
    def test_lists_only_ready_videos_with_absolute_urls(self, mock_enqueue, client):
        make_video(title="Pending")
        ready = make_video(title="Ready", filename="ready.mp4")
        Video.objects.filter(pk=ready.pk).update(status=Video.Status.READY)

        response = client.get("/api/video/info/")

        assert response.status_code == 200
        data = response.json()
        assert [v["title"] for v in data] == ["Ready"]
        assert data[0]["subfolder"] == "ready"
        assert data[0]["hlsPlaylistUrl"] == "http://testserver/media/hls/ready/master.m3u8"


class TestPreviewView:
    def test_returns_hls_url(self, client):
        response = client.get("/api/video/preview/", {"video_key": "ready", "resolution": "720p"})
        assert response.json() == {"video_url": "http://testserver/media/hls/ready/720p.m3u8"}

    def test_rejects_path_traversal(self, client):
        response = client.get("/api/video/preview/", {"video_key": "../secret", "resolution": "720p"})
        assert response.status_code == 400


class TestTaskHelpers:
    def test_select_renditions_never_upscales(self):
        assert [r.height for r in select_renditions(720)] == [360, 480, 720]
        assert [r.height for r in select_renditions(2160)] == [r.height for r in RENDITIONS]
        assert [r.height for r in select_renditions(240)] == [360]

    def test_format_duration(self):
        assert format_duration(3725.9) == "01:02:05"


@pytest.mark.django_db(transaction=True)
class TestConvertVideo:
    @patch("videostore.signals.enqueue_video_conversion")
    def test_success_marks_ready_and_deletes_original(self, mock_enqueue, media_root):
        from videostore import tasks

        video = make_video()
        original_path = media_root / video.video_file.name
        assert original_path.exists()

        with patch.object(tasks, "probe", return_value=tasks.SourceInfo(1920, 1080, 75.0)), \
             patch.object(tasks, "encode_rendition"), \
             patch.object(tasks, "extract_poster", return_value="posters/mein-film.jpg"):
            tasks.convert_video(video.pk)

        video.refresh_from_db()
        assert video.status == Video.Status.READY
        assert video.video_duration == "00:01:15"
        assert not video.video_file
        assert not original_path.exists()
        assert (video.hls_dir / "master.m3u8").exists()

    @patch("videostore.signals.enqueue_video_conversion")
    def test_failure_marks_failed_and_keeps_original(self, mock_enqueue, media_root):
        from videostore import tasks

        video = make_video()
        original_path = media_root / video.video_file.name

        with patch.object(tasks, "probe", side_effect=RuntimeError("ffprobe kaputt")):
            with pytest.raises(RuntimeError):
                tasks.convert_video(video.pk)

        video.refresh_from_db()
        assert video.status == Video.Status.FAILED
        assert original_path.exists()


def test_release_year_choices_reach_current_year():
    from datetime import date

    from videostore.models import release_year_choices

    years = [value for value, _ in release_year_choices()]
    assert years[0] == "2019"
    assert years[-1] == str(date.today().year)
