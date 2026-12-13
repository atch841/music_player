from flask import Flask, request
from threading import Thread
import subprocess
import os
import time
import json
import traceback
from datetime import datetime

from utils import read_log, log
from download_music import download_music, is_downloading, DOWNLOAD_STATUS, MUSIC_META_VOL, MUSIC_META_NAME
from config import MSTATUS, MUSIC_META, FIFO_PATH, NOW_PLAYING, VOL_ALL, AUTO_DOWNLOAD_TIME
from player import Player

# p = subprocess.Popen(['/bin/sh', 'run_music.sh'])

p = Player()

app = Flask(__name__)


@app.route("/log")
def show_log():
    return read_log()

@app.route("/play")
def play():
    # with open(MSTATUS, 'w') as file:
    #     file.write('play')
    p.play()

    return 'play'

@app.route("/stop")
def stop():
    # with open(MSTATUS, 'w') as file:
    #     file.write('stop')
    # os.system(f'echo -n q > {FIFO_PATH}')
    p.stop()
    return 'stop'

@app.route("/delete")
def delete():
    # with open(MSTATUS, 'w') as file:
    #     file.write('delete')
    with open(NOW_PLAYING, 'r') as file:
        now = file.readline().strip()
    # os.system(f'echo -n q > {FIFO_PATH}')
    p.stop()
    if now:
        os.remove(now)
        print('remove', now)
        log(f'remove {now}')
    return 'delete'


@app.route('/download')
def download():
    if is_downloading():
        return 'already downloading'
    else:
        # /download?force=1 also removes songs when most of them are no longer in the playlist
        force_remove = request.args.get('force') == '1'
        download_thread = Thread(target=download_music, kwargs={'force_remove': force_remove})
        download_thread.start()
        return 'start!'

@app.route('/download_status')
def download_status():
    if os.path.exists(DOWNLOAD_STATUS):
        with open(DOWNLOAD_STATUS, 'r') as file:
            status = file.read()
        return status
    else:
        return 'Not downloading'

@app.route('/vol_up_all')
def vol_up_all():
    if os.path.exists(VOL_ALL):
        with open(VOL_ALL, 'r') as file:
            vol = float(file.readline().strip())
    else:
        vol = 100
    vol *= 2
    with open(VOL_ALL, 'w') as file:
        file.write(str(vol))
    # os.system(f'echo -n + > {FIFO_PATH}')
    p.vol_up()
    return f"all volume up {vol}"


@app.route('/vol_down_all')
def vol_down_all():
    if os.path.exists(VOL_ALL):
        with open(VOL_ALL, 'r') as file:
            vol = float(file.readline().strip())
    else:
        vol = 100
    vol /= 2
    with open(VOL_ALL, 'w') as file:
        file.write(str(vol))
    # os.system(f'echo -n - > {FIFO_PATH}')
    p.vol_down()
    return f"all volume down {vol}"

@app.route('/vol_up')
def vol_up():
    with open(NOW_PLAYING, 'r') as file:
        now = file.readline().strip()
    if now == "":
        return "no music playing"
    music_meta = json.load(open(MUSIC_META, 'r'))
    # /path/to/music/vid.mp3 to vid
    vid = now.split('/')[-1].split('.')[0]
    if vid in music_meta:
        vol = music_meta[vid][MUSIC_META_VOL]
    else:
        vol = 100
        music_meta[vid] = {MUSIC_META_NAME: 'unknow', MUSIC_META_VOL: vol}
    vol *= 2
    music_meta[vid][MUSIC_META_VOL] = vol
    json.dump(music_meta, open(MUSIC_META, 'w'))
    # os.system(f'echo -n + > {FIFO_PATH}')
    p.vol_up()
    return f'music vol up {vol}'

@app.route('/vol_down')
def vol_down():
    with open(NOW_PLAYING, 'r') as file:
        now = file.readline().strip()
    if now == "":
        return "no music playing"
    music_meta = json.load(open(MUSIC_META, 'r'))
    # /path/to/music/vid.mp3 to vid
    vid = now.split('/')[-1].split('.')[0]
    if vid in music_meta:
        vol = music_meta[vid][MUSIC_META_VOL]
    else:
        vol = 100
        music_meta[vid] = {MUSIC_META_NAME: 'unknow', MUSIC_META_VOL: vol}
    vol /= 2
    music_meta[vid][MUSIC_META_VOL] = vol
    json.dump(music_meta, open(MUSIC_META, 'w'))
    # os.system(f'echo -n - > {FIFO_PATH}')
    p.vol_down()
    return f'music vol down {vol}'

@app.route('/update')
def update():
    os.system('git pull')
    # os.kill(p)
    # p = subprocess.Popen(['/bin/sh', 'run_music.sh'])

@app.route('/now')
def now():
    with open(NOW_PLAYING, 'r') as file:
        now = file.readline().strip()
    if now == "":
        return "no music playing"
    music_meta = json.load(open(MUSIC_META, 'r'))
    # /path/to/music/vid.mp3 to vid
    vid = now.split('/')[-1].split('.')[0]
    if vid in music_meta:
        name = music_meta[vid][MUSIC_META_NAME]
    return name


def auto_download():
    # run /download every day at AUTO_DOWNLOAD_TIME (HH:MM, Pi local time).
    # Poll the clock instead of sleeping until the target time: the Pi has no RTC,
    # so its clock can jump when NTP syncs after boot.
    last_run = None
    while True:
        now = datetime.now()
        if now.strftime('%H:%M') == AUTO_DOWNLOAD_TIME and last_run != now.date():
            last_run = now.date()
            log(f'auto download {now:%Y-%m-%d %H:%M}')
            try:
                download_music()
            except Exception:
                print(traceback.format_exc())
                log('auto download failed: ' + traceback.format_exc())
        time.sleep(20)


if __name__ == '__main__':
    if AUTO_DOWNLOAD_TIME:
        Thread(target=auto_download, daemon=True).start()
    app.run(debug=False, host='0.0.0.0', port=80)
