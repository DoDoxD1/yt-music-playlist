"""Copy every song from YouTube Music "Liked music" into a playlist, in batches."""

import argparse
import logging
import time
from pathlib import Path

import truststore
from ytmusicapi import YTMusic

# Trust the Windows certificate store, so a company network that inspects HTTPS still verifies.
truststore.inject_into_ssl()

AUTH_FILE = Path(__file__).with_name("browser.json")
BATCH_SIZE = 100
PAUSE_SECONDS = 2

log = logging.getLogger("copy_liked")


def liked_video_ids(yt: YTMusic) -> list[str]:
    """Return the video IDs of all liked songs, newest first, skipping unavailable ones."""
    tracks = yt.get_liked_songs(limit=None)["tracks"]
    playable = [t["videoId"] for t in tracks if t.get("videoId")]
    ids = list(dict.fromkeys(playable))
    log.info(
        "Liked songs found: %d (%d without a playable video skipped, %d repeats removed)",
        len(ids), len(tracks) - len(playable), len(playable) - len(ids),
    )
    return ids


def existing_video_ids(yt: YTMusic, playlist_id: str) -> set[str]:
    """Return the video IDs already in a playlist."""
    tracks = yt.get_playlist(playlist_id, limit=None)["tracks"]
    return {t["videoId"] for t in tracks if t.get("videoId")}


def add_in_batches(yt: YTMusic, playlist_id: str, video_ids: list[str]) -> int:
    """Add videos to the playlist in batches; return how many were sent successfully."""
    added = 0
    for start in range(0, len(video_ids), BATCH_SIZE):
        batch = video_ids[start:start + BATCH_SIZE]
        result = yt.add_playlist_items(playlist_id, batch, duplicates=False)
        status = result.get("status", "") if isinstance(result, dict) else str(result)
        if "SUCCEEDED" not in status:
            raise RuntimeError(f"Batch starting at song {start + 1} failed: {result}")
        added += len(batch)
        log.info("Added %d / %d", added, len(video_ids))
        time.sleep(PAUSE_SECONDS)
    return added


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--title", default="Liked music (copy)", help="Name of the new playlist")
    parser.add_argument("--privacy", default="PRIVATE", choices=["PRIVATE", "UNLISTED", "PUBLIC"])
    parser.add_argument("--playlist-id", help="Fill an existing playlist instead of creating a new one")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    if not AUTH_FILE.exists():
        raise SystemExit(f"Missing {AUTH_FILE.name}. Run: .\\.venv\\Scripts\\ytmusicapi.exe browser --file {AUTH_FILE}")

    yt = YTMusic(str(AUTH_FILE))
    ids = liked_video_ids(yt)

    if args.playlist_id:
        playlist_id = args.playlist_id
        already = existing_video_ids(yt, playlist_id)
        ids = [v for v in ids if v not in already]
        log.info("Filling existing playlist %s; %d songs already there, %d to add", playlist_id, len(already), len(ids))
    else:
        playlist_id = yt.create_playlist(args.title, "Copy of my Liked music", privacy_status=args.privacy)
        if not isinstance(playlist_id, str):
            raise RuntimeError(f"Could not create the playlist: {playlist_id}")
        log.info("Created playlist '%s' (%s)", args.title, playlist_id)

    added = add_in_batches(yt, playlist_id, ids)
    log.info("Done: %d songs sent. Open https://music.youtube.com/playlist?list=%s", added, playlist_id)


if __name__ == "__main__":
    main()
