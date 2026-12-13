import json
import os
import shutil
import subprocess
import threading
import traceback
import urllib.parse
import urllib.request

from config import DOWNLOAD_STATUS, MUSIC_META, MUSIC_PATH
from config import SONG_URL, YTDLP_CMD, YTDLP_JS_RUNTIME
from utils import log

MUSIC_META_NAME = 'name'
MUSIC_META_VOL = 'volume'
# skip removing songs when more than this fraction of local songs would be removed
MAX_REMOVE_RATIO = 0.5
# songs are downloaded here first and then moved into MUSIC_PATH,
# so the player never picks a partially downloaded file
DOWNLOAD_TMP = os.path.join(os.path.dirname(os.path.normpath(MUSIC_PATH)), 'download_tmp')
DOWNLOAD_TIMEOUT = 3 * 60 * 60
# only one download runs at a time (/download and the daily auto download share it)
_download_lock = threading.Lock()


def is_downloading():
    return _download_lock.locked()


def ytdlp(*args, timeout=None):
    cmd = [YTDLP_CMD, '--js-runtimes', YTDLP_JS_RUNTIME, '--no-progress'] + list(args)
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            universal_newlines=True, timeout=timeout)
    if result.returncode != 0:
        raise RuntimeError(f'yt-dlp failed ({result.returncode}): {result.stderr.strip()[-1000:]}')
    return result.stdout


def video_url(vid):
    return f"https://www.youtube.com/watch?v={vid}"


def get_playlist():
    # [(vid, title), ...] of the available videos in the playlist
    out = ytdlp('--flat-playlist', '--compat-options', 'no-youtube-unavailable-videos',
                '--print', '%(id)s\t%(title)s', SONG_URL, timeout=10 * 60)
    playlist = []
    for line in out.splitlines():
        if line.strip():
            vid, _, title = line.partition('\t')
            playlist.append((vid.strip(), title.strip()))
    return playlist


def get_music(vid):
    _filename = os.path.join(MUSIC_PATH, vid + ".mp3")
    if os.path.exists(_filename):
        return
    shutil.rmtree(DOWNLOAD_TMP, ignore_errors=True)
    os.makedirs(DOWNLOAD_TMP)
    # keep the original audio (m4a preferred, omxplayer plays it fine) and name it vid.mp3 like before
    out = ytdlp('-f', 'bestaudio[ext=m4a]/bestaudio',
                '-o', os.path.join(DOWNLOAD_TMP, '%(id)s.%(ext)s'),
                '--print', 'after_move:filepath', '--no-simulate',
                video_url(vid), timeout=DOWNLOAD_TIMEOUT)
    downloaded = out.strip().splitlines()[-1]
    os.replace(downloaded, _filename)
    shutil.rmtree(DOWNLOAD_TMP, ignore_errors=True)


def get_song_name(VideoID):
    params = {"format": "json", "url": video_url(VideoID)}
    url = "https://www.youtube.com/oembed"
    query_string = urllib.parse.urlencode(params)
    url = url + "?" + query_string

    with urllib.request.urlopen(url) as response:
        response_text = response.read()
        data = json.loads(response_text.decode())
        return data['title']


def get_song(vid, title=''):
    if os.path.exists(MUSIC_META):
        music_meta = json.load(open(MUSIC_META, 'r'))
    else:
        music_meta = {}

    if vid in music_meta.keys():
        return
    get_music(vid)
    if not title or title == 'NA':
        title = get_song_name(vid)
    music_meta[vid] = {MUSIC_META_NAME: title, MUSIC_META_VOL: 100}
    json.dump(music_meta, open(MUSIC_META, 'w'))


def remove_songs_not_in_playlist(playlist_vids, force=False):
    # delete local songs (mp3 and music_meta entry) that are no longer in the playlist
    playlist_vids = set(playlist_vids)
    if not playlist_vids:
        log('playlist is empty, skip removing songs')
        return

    local_vids = {f[:-len('.mp3')] for f in os.listdir(MUSIC_PATH) if f.endswith('.mp3')}
    to_remove = local_vids - playlist_vids

    # guard against a wrong playlist url or a broken playlist parser wiping out every song
    if not force and len(to_remove) > len(local_vids) * MAX_REMOVE_RATIO:
        log(f'skip removing {len(to_remove)}/{len(local_vids)} songs not in playlist '
            f'(more than {MAX_REMOVE_RATIO:.0%}), use /download?force=1 to remove them')
        return

    if os.path.exists(MUSIC_META):
        music_meta = json.load(open(MUSIC_META, 'r'))
    else:
        music_meta = {}

    for vid in sorted(to_remove):
        os.remove(os.path.join(MUSIC_PATH, vid + '.mp3'))
        name = music_meta.get(vid, {}).get(MUSIC_META_NAME, '')
        log(f'removed {vid} {name} (not in playlist)')

    stale_vids = [vid for vid in music_meta if vid not in playlist_vids]
    for vid in stale_vids:
        del music_meta[vid]
    if stale_vids:
        json.dump(music_meta, open(MUSIC_META, 'w'))


def download_music(force_remove=False):
    if not _download_lock.acquire(blocking=False):
        log('download already running, skip')
        return
    try:
        _download_music(force_remove)
    finally:
        _download_lock.release()


def _download_music(force_remove):
    os.makedirs(os.path.dirname(DOWNLOAD_STATUS), exist_ok=True)
    os.makedirs(MUSIC_PATH, exist_ok=True)

    try:
        playlist = get_playlist()
    except Exception:
        print(traceback.format_exc())
        log('failed to read playlist: ' + str(traceback.format_exc()))
        return

    failed = []
    for idx, (vid, title) in enumerate(playlist):
        with open(DOWNLOAD_STATUS, 'w') as file:
            file.write(f'{idx}/{len(playlist)}')
        log(f'downloading {vid} {title} ({idx}/{len(playlist)})')

        try:
            get_song(vid, title)
        except Exception:
            failed.append(vid)
            print(traceback.format_exc())
            log(str(traceback.format_exc()))

    # never remove songs when downloads are failing, even with force,
    # otherwise a broken downloader could leave the player with no songs
    if failed:
        log(f'skip removing songs because {len(failed)} downloads failed: {", ".join(failed)}')
    else:
        try:
            remove_songs_not_in_playlist([vid for vid, _ in playlist], force=force_remove)
        except Exception:
            print(traceback.format_exc())
            log(str(traceback.format_exc()))

    if os.path.exists(DOWNLOAD_STATUS):
        os.remove(DOWNLOAD_STATUS)

if __name__ == '__main__':
    download_music()
