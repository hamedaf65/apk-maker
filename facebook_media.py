"""Download media URLs explicitly exposed by a publicly rendered Facebook page.

Only Facebook CDN URLs already discovered by the page parser are accepted.
No authentication, private API calls, or access-control bypass is performed.
"""
import os
import re
from urllib.parse import urlparse


_ALLOWED_SUFFIXES = ("fbcdn.net", "fbsbx.com", "facebook.com")
_EXTENSIONS = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/gif": ".gif",
    "image/avif": ".avif",
    "video/mp4": ".mp4",
    "video/webm": ".webm",
    "video/quicktime": ".mov",
}


def _allowed_host(url):
    try:
        host = (urlparse(url).hostname or "").lower()
    except Exception:
        return False
    return any(host == suffix or host.endswith("." + suffix)
               for suffix in _ALLOWED_SUFFIXES)


def _filename(kind, content_type, url, index):
    mime = (content_type or "").split(";", 1)[0].strip().lower()
    extension = _EXTENSIONS.get(mime)
    if not extension:
        path = urlparse(url).path.lower()
        match = re.search(r"\.(jpg|jpeg|png|webp|gif|avif|mp4|webm|mov)$", path)
        extension = "." + match.group(1) if match else (".jpg" if kind == "image" else ".mp4")
    return ("facebook_photo_" if kind == "image" else "facebook_video_") + str(index) + extension


def download_public_candidates(candidates, output_dir, kind, log, on_progress=None):
    """Download only progressive video or image candidates; return saved paths."""
    import requests

    if kind not in ("image", "video"):
        raise ValueError("Unsupported Facebook media kind.")

    selected = []
    for item in candidates or []:
        if item.get("kind") != ("image" if kind == "image" else "progressive"):
            continue
        url = str(item.get("url") or "")
        if url.startswith("https://") and _allowed_host(url):
            selected.append(item)
    if kind == "video":
        selected.sort(key=lambda item: (
            item.get("quality") != "HD",
            item.get("quality") == "Unknown",
        ))
        selected = selected[:1]

    if not selected:
        raise RuntimeError("No direct public " + kind + " URL was exposed by Facebook.")

    os.makedirs(output_dir, exist_ok=True)
    saved = []
    headers = {
        "User-Agent": "Mozilla/5.0 (Linux; Android 10) AppleWebKit/537.36 Chrome/120.0.0.0 Mobile Safari/537.36",
        "Referer": "https://www.facebook.com/",
    }
    for index, item in enumerate(selected, 1):
        url = item["url"]
        response = requests.get(url, headers=headers, stream=True, timeout=(15, 60), allow_redirects=False)
        try:
            response.raise_for_status()
            if 300 <= response.status_code < 400:
                raise RuntimeError("Facebook media URL redirected; refusing an unverified redirect.")
            if not _allowed_host(response.url):
                raise RuntimeError("Facebook media redirected outside an allowed Facebook media host.")
            content_type = response.headers.get("Content-Type", "").split(";", 1)[0].lower()
            if kind == "image" and content_type and not content_type.startswith("image/"):
                raise RuntimeError("Facebook image candidate returned a non-image response.")
            if kind == "video" and content_type and not (
                    content_type.startswith("video/") or content_type == "application/octet-stream"):
                raise RuntimeError("Facebook video candidate returned a non-video response.")

            filename = _filename(kind, content_type, response.url, index)
            destination = os.path.join(output_dir, filename)
            temporary = destination + ".part"
            total = int(response.headers.get("Content-Length") or 0)
            downloaded = 0
            try:
                with open(temporary, "wb") as handle:
                    for chunk in response.iter_content(chunk_size=128 * 1024):
                        if not chunk:
                            continue
                        handle.write(chunk)
                        downloaded += len(chunk)
                        if on_progress and total:
                            on_progress(min(100.0, downloaded * 100.0 / total))
                if downloaded <= 0:
                    raise RuntimeError("Facebook returned an empty media response.")
                os.replace(temporary, destination)
            except Exception:
                try:
                    if os.path.exists(temporary):
                        os.remove(temporary)
                except OSError:
                    pass
                raise
            saved.append(destination)
            log("Facebook public " + kind + " candidate downloaded (" +
                str(downloaded) + " bytes).")
        finally:
            response.close()
    return saved
