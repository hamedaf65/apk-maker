import os
import tempfile
import unittest
from unittest.mock import patch

from facebook_media import download_public_candidates


class FakeResponse:
    def __init__(self, url, content_type="image/jpeg", chunks=(b"media-bytes",), status=200):
        self.url = url
        self.headers = {"Content-Type": content_type, "Content-Length": str(sum(map(len, chunks)))}
        self._chunks = chunks
        self.status = status
        self.status_code = status
        self.closed = False

    def raise_for_status(self):
        if self.status >= 400:
            raise RuntimeError("HTTP " + str(self.status))

    def iter_content(self, chunk_size):
        yield from self._chunks

    def close(self):
        self.closed = True


class FacebookMediaTests(unittest.TestCase):
    @patch("requests.get")
    def test_downloads_only_allowed_public_image_candidate(self, get):
        url = "https://scontent.xx.fbcdn.net/photo.jpg?token=secret"
        get.return_value = FakeResponse(url)
        with tempfile.TemporaryDirectory() as folder:
            logs = []
            paths = download_public_candidates(
                [{"url": url, "kind": "image"}], folder, "image", logs.append
            )
            self.assertEqual(len(paths), 1)
            self.assertTrue(os.path.isfile(paths[0]))
            with open(paths[0], "rb") as handle:
                self.assertEqual(handle.read(), b"media-bytes")
            self.assertNotIn("secret", " ".join(logs))

    @patch("requests.get")
    def test_video_uses_progressive_candidate_and_prefers_hd(self, get):
        hd = "https://video.xx.fbcdn.net/hd.mp4?token=private"
        sd = "https://video.xx.fbcdn.net/sd.mp4"
        get.return_value = FakeResponse(hd, "video/mp4")
        with tempfile.TemporaryDirectory() as folder:
            paths = download_public_candidates([
                {"url": sd, "kind": "progressive", "quality": "SD"},
                {"url": hd, "kind": "progressive", "quality": "HD"},
                {"url": "https://video.xx.fbcdn.net/manifest.mpd", "kind": "dash"},
            ], folder, "video", lambda _message: None)
            self.assertEqual(len(paths), 1)
            self.assertTrue(paths[0].endswith(".mp4"))
            self.assertEqual(get.call_args.args[0], hd)

    def test_rejects_non_facebook_hosts(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(RuntimeError):
                download_public_candidates(
                    [{"url": "https://attacker.example/file.jpg", "kind": "image"}],
                    folder, "image", lambda _message: None
                )


if __name__ == "__main__":
    unittest.main()
