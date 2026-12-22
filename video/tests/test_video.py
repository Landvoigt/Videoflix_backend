import re
from datetime import timedelta
from io import BytesIO
from unittest.mock import patch

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import transaction
from PIL import Image

from video import tasks
from series.models import Series
from video.models import Episode, Film, Video
from video.tasks import SourceInfo, build_hls_command, parse_probe, plan_outputs

VIDEOS_URL = "/api/videos/"


def upload(name="movie.mp4"):
    return SimpleUploadedFile(name, b"fake", content_type="video/mp4")


def image(name="cover.jpg", size=(640, 360), image_format="JPEG"):
    buffer = BytesIO()
    Image.new("RGB", size, "teal").save(buffer, format=image_format)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{image_format.lower()}")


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

    def test_longest_title_leaves_room_for_the_thumbnail_path(self, mock_enqueue):
        videos = [make_video(title="x" * 120) for _ in range(2)]
        for video in videos:
            tasks.set_generated_thumbnail(video, f"thumbnails/generated/{video.key}.jpg")
            video.refresh_from_db()
            assert video.thumbnail.name == f"thumbnails/generated/{video.key}.jpg"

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

    def test_only_video_files_can_be_uploaded(self):
        video = Video(title="Not a video", source_file=SimpleUploadedFile("notes.pdf", b"%PDF"))

        with pytest.raises(ValidationError) as error:
            video.full_clean()

        assert "source_file" in error.value.message_dict

    def test_files_stay_when_the_delete_is_rolled_back(self, mock_enqueue, media_root):
        video = make_video()
        video.hls_dir.mkdir(parents=True)
        source_path = media_root / video.source_file.name

        with pytest.raises(RuntimeError), transaction.atomic():
            video.delete()
            raise RuntimeError("something later in the same request failed")

        assert source_path.exists() and video.hls_dir.exists()


@pytest.mark.django_db(transaction=True)
class TestConvertVideo:
    def test_success_marks_ready_and_deletes_source(self, mock_enqueue, media_root):
        video = make_video()
        source_path = media_root / video.source_file.name

        def fake_encode(source, work_dir, outputs, info):
            (work_dir / "master.m3u8").write_text("#EXTM3U")

        with patch.object(tasks, "probe", return_value=SourceInfo(1920, 1080, 75.4, has_audio=True)), \
             patch.object(tasks, "encode_hls", side_effect=fake_encode), \
             patch.object(tasks, "extract_thumbnail", return_value="thumbnails/generated/mein-film.jpg"):
            tasks.convert_video(video.pk)

        video.refresh_from_db()
        assert video.status == Video.Status.READY
        assert video.duration == timedelta(seconds=75)
        assert video.max_resolution == 1080
        assert video.thumbnail.name == "thumbnails/generated/mein-film.jpg"
        assert video.thumbnail_generated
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

    def test_new_upload_during_a_conversion_is_not_lost(self, mock_enqueue, media_root):
        video = make_video()

        def upload_again_while_encoding(source, work_dir, outputs, info):
            (work_dir / "master.m3u8").write_text("#EXTM3U")
            running = Video.objects.get(pk=video.pk)
            running.source_file = upload("better.mp4")
            running.save()

        with patch.object(tasks, "probe", return_value=SourceInfo(1280, 720, 60, has_audio=True)), \
             patch.object(tasks, "encode_hls", side_effect=upload_again_while_encoding), \
             patch.object(tasks, "extract_thumbnail", return_value="thumbnails/generated/mein-film.jpg"):
            tasks.convert_video(video.pk)

        video.refresh_from_db()
        assert video.source_file.name.startswith("uploads/better")
        assert (media_root / video.source_file.name).exists()
        assert video.status == Video.Status.PENDING  # the job for the new file finishes it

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


def probe_data(width=1920, height=1080, rotation_tag=None, side_data_rotation=None, duration="60.0"):
    stream = {"codec_type": "video", "width": width, "height": height}
    if rotation_tag is not None:
        stream["tags"] = {"rotate": rotation_tag}
    if side_data_rotation is not None:
        stream["side_data_list"] = [{"side_data_type": "Display Matrix", "rotation": side_data_rotation}]
    return {"streams": [stream, {"codec_type": "audio"}], "format": {"duration": duration} if duration else {}}


class TestProbe:
    def test_plain_landscape_video(self):
        assert parse_probe(probe_data()) == SourceInfo(1920, 1080, 60.0, has_audio=True)

    @pytest.mark.parametrize("data", [probe_data(rotation_tag="90"), probe_data(side_data_rotation=-90)])
    def test_phone_video_rotated_by_90_degrees_is_portrait(self, data):
        info = parse_probe(data)

        assert (info.width, info.height) == (1080, 1920)
        assert info.is_portrait

    def test_upside_down_video_keeps_its_size(self):
        assert parse_probe(probe_data(side_data_rotation=180)).width == 1920

    def test_missing_duration_does_not_crash(self):
        assert parse_probe(probe_data(duration=None)).duration == 0

    def test_file_without_video_is_rejected(self):
        with pytest.raises(RuntimeError):
            parse_probe({"streams": [{"codec_type": "audio"}], "format": {}})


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


def convert(video):
    """Runs the conversion with ffmpeg mocked; returns the extract_thumbnail mock."""

    def fake_encode(source, work_dir, outputs, info):
        (work_dir / "master.m3u8").write_text("#EXTM3U")

    with patch.object(tasks, "probe", return_value=SourceInfo(1280, 720, 60, has_audio=True)), \
         patch.object(tasks, "encode_hls", side_effect=fake_encode), \
         patch.object(tasks, "extract_thumbnail", return_value=f"thumbnails/generated/{video.key}.jpg") as extract:
        tasks.convert_video(video.pk)
    video.refresh_from_db()
    return extract


@pytest.mark.django_db(transaction=True)
class TestThumbnails:
    def test_uploaded_thumbnail_is_kept_by_conversion(self, mock_enqueue):
        video = make_video(thumbnail=image())

        extract = convert(video)

        extract.assert_not_called()
        assert video.thumbnail.name.startswith("thumbnails/videos/cover")
        assert not video.thumbnail_generated

    def test_generated_thumbnail_is_renewed_when_the_video_is_replaced(self, mock_enqueue):
        video = make_video()
        convert(video)

        video.source_file = upload("better.mp4")
        video.save()

        assert convert(video).called
        assert video.thumbnail_generated

    def test_uploading_a_thumbnail_deletes_the_generated_one(self, mock_enqueue, media_root):
        video = make_video()
        convert(video)
        generated = media_root / video.thumbnail.name
        generated.parent.mkdir(parents=True, exist_ok=True)
        generated.write_bytes(b"frame")

        video.thumbnail = image()
        video.save()

        assert not generated.exists()
        assert not video.thumbnail_generated

    def test_removing_the_thumbnail_takes_a_frame_from_the_stream(self, mock_enqueue):
        video = make_ready_video(
            thumbnail=image(), max_resolution=720, duration=timedelta(minutes=5)
        )

        with patch.object(tasks, "extract_thumbnail", return_value="thumbnails/generated/ready.jpg") as extract:
            video.thumbnail = None
            video.save()

        extract.assert_called_once_with(video.hls_dir / "720p.m3u8", "ready", 300.0)
        video.refresh_from_db()
        assert video.thumbnail.name == "thumbnails/generated/ready.jpg"
        assert video.thumbnail_generated

    def test_new_thumbnail_with_the_same_file_name_gets_a_new_url(self, mock_enqueue):
        video = make_ready_video(max_resolution=720, duration=timedelta(minutes=5))
        tasks.set_generated_thumbnail(video, "thumbnails/generated/ready.jpg")
        Video.objects.filter(pk=video.pk).update(updated_at=video.updated_at - timedelta(minutes=1))  # made earlier
        video.refresh_from_db()
        first_url = video.thumbnail_url

        tasks.set_generated_thumbnail(video, "thumbnails/generated/ready.jpg")
        video.refresh_from_db()

        assert video.thumbnail_url.split("?")[0] == first_url.split("?")[0]
        assert video.thumbnail_url != first_url

    @pytest.mark.parametrize("thumbnail", [
        SimpleUploadedFile("x.pdf", b"%PDF"),
        SimpleUploadedFile("renamed.jpg", b"MZ not really an image"),
        image("cover.tiff", image_format="TIFF"),
    ])
    def test_only_real_web_images_are_accepted(self, thumbnail):
        video = Video(title="Bad", source_file=upload(), thumbnail=thumbnail)

        with pytest.raises(ValidationError) as error:
            video.full_clean()

        assert "thumbnail" in error.value.message_dict

    def test_large_upload_is_shrunk_to_1280_wide(self, mock_enqueue, media_root):
        video = make_video(thumbnail=image("huge.png", size=(4000, 3000), image_format="PNG"))

        with Image.open(media_root / video.thumbnail.name) as stored:
            assert (stored.size, stored.format) == ((1280, 960), "PNG")

    def test_small_upload_is_stored_unchanged(self, mock_enqueue, media_root):
        original = image(size=(800, 450))
        video = make_video(thumbnail=original)

        assert (media_root / video.thumbnail.name).read_bytes() == original.file.getvalue()


@pytest.mark.django_db(transaction=True)
def test_upload_through_film_proxy_is_converted(mock_enqueue):
    film = Film.objects.create(title="Proxy Upload", source_file=upload())

    mock_enqueue.assert_called_once_with(film.pk)


@pytest.mark.django_db
class TestAdmin:
    def test_films_and_episodes_are_listed_separately(self, admin_client):
        series = Series.objects.create(title="Show")
        make_ready_video(title="A Film")
        make_ready_video(title="Pilot", series=series, season_number=1, episode_number=1)

        films = admin_client.get("/admin/video/film/").content.decode()
        episodes = admin_client.get("/admin/video/episode/").content.decode()

        assert "A Film" in films and "Pilot" not in films
        assert "Pilot" in episodes and "A Film" not in episodes

    def test_episode_form_requires_series_and_numbers(self, admin_client):
        response = admin_client.post("/admin/video/episode/add/", {"title": "Lonely"})

        errors = response.context["adminform"].form.errors
        assert {"series", "season_number", "episode_number"} <= set(errors)
        assert not Episode.objects.exists()

    def test_menu_shows_films_and_episodes_but_not_raw_videos(self, admin_client):
        page = admin_client.get("/admin/").content.decode()

        assert "/admin/video/film/" in page and "/admin/video/episode/" in page
        assert "/admin/video/video/" not in page

    def test_series_page_lists_its_episodes(self, admin_client):
        series = Series.objects.create(title="Show")
        make_ready_video(title="Pilot", series=series, season_number=1, episode_number=1)

        assert "Pilot" in admin_client.get(f"/admin/series/series/{series.pk}/change/").content.decode()

    def test_add_episode_link_preselects_the_series(self, admin_client):
        series = Series.objects.create(title="Show")
        page = admin_client.get(f"/admin/series/series/{series.pk}/change/").content.decode()
        assert f"/admin/video/episode/add/?series={series.pk}" in page

        form = admin_client.get(f"/admin/video/episode/add/?series={series.pk}").context["adminform"].form
        assert str(form.initial["series"]) == str(series.pk)

    def test_lists_show_readable_status_and_duration(self, admin_client):
        make_ready_video(title="A Film", duration=timedelta(seconds=90))

        page = admin_client.get("/admin/video/film/").content.decode()

        assert ">Ready</span>" in page
        assert "1:30" in page
