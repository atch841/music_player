# Raspberry Pi Music Player

Plays a random song from a local music folder through omxplayer and keeps that folder in sync with a YouTube playlist. Everything is controlled through a small Flask HTTP API on port 80.

## Branches
- master: using kkbox playlist (youtube api required)
- ytplaylist: using youtube playlist

## Hardware / OS
- Raspberry Pi 4 Model B, Raspberry Pi OS (Raspbian) Buster, 32-bit (armv7l)
- System Python 3.7 runs the app (Flask, omxplayer-wrapper)
- yt-dlp runs in its own Python 3.13 under /opt (see Setup step 5), because current yt-dlp does not run on Buster's Python 3.7 / glibc 2.28
- The Pi has no RTC: the clock is set by NTP after boot. Times in this README are the Pi's local time (`timedatectl`, currently Asia/Taipei; change it with `sudo timedatectl set-timezone <zone>`)

## Setup
1. install Raspberry Pi OS Buster on raspberry pi (https://www.raspberrypi.com/software/operating-systems/#raspberry-pi-os-legacy)
2. install patchelf: https://snapcraft.io/install/patchelf/raspbian
3. clone this repo to `/home/ubuntu/music_player`
4. install requirements (`sudo pip3 install -r requirement.txt`)
5. install yt-dlp (`bash install_ytdlp.sh`): builds Python 3.13 and QuickJS into /opt (takes about an hour on a Pi 4), then installs yt-dlp into the venv `/opt/yt-dlp`. YouTube needs a JavaScript runtime for yt-dlp; QuickJS is used because deno has no 32-bit ARM build.
6. modify config.py (see Configuration)
7. start the app at boot: add this line to `/etc/rc.local` before `exit 0`:
   ```
   sudo python3 /home/ubuntu/music_player/mflask.py &
   ```

## Configuration (config.py)
- `APP_FOLDER`: data folder, `/home/ubuntu/music_player_data/` (see Data folder)
- `SONG_URL`: the YouTube playlist to sync, e.g. `https://www.youtube.com/playlist?list=...`. The playlist must be public or unlisted.
- `YTDLP_CMD`, `YTDLP_JS_RUNTIME`: where install_ytdlp.sh installed yt-dlp and QuickJS
- `AUTO_DOWNLOAD_TIME`: mflask runs a download every day at this time (`'HH:MM'`, default `'00:00'`). Set it to `None` to turn the daily download off.

Changes to config.py take effect after mflask is restarted.

## Running
mflask.py runs as root on port 80 (started by /etc/rc.local at boot). It does not start playing by itself: call `/play` after it starts.

Restart it after changing the code or config. The simplest way is `sudo reboot`. Without rebooting:
```bash
curl -s http://127.0.0.1/stop   # stop omxplayer first, otherwise it keeps playing with nothing controlling it
sudo pkill -f '[p]ython3 /home/ubuntu/music_player/mflask.py'
sleep 3
cd / && sudo systemd-run --unit=mflask -p WorkingDirectory=/ /usr/bin/python3 /home/ubuntu/music_player/mflask.py
curl -s http://127.0.0.1/play
```
When started with systemd-run, its output is in `sudo journalctl -u mflask`. At the next boot rc.local starts it again as usual.

## APIs
### play and stop
- /play: play a random song; when it ends, the next random song starts
- /stop
- /delete: stop and delete the song that is playing. It is not downloaded again, because its music_meta entry is kept; remove it from the playlist to forget it for good.
### adjust volume for the song
- /vol_up
- /vol_down
### adjust overall volume
- /vol_up_all
- /vol_down_all
### download/update musics
- /download: download new songs in the playlist and remove local songs that are no longer in it. Removing is skipped when more than half of the local songs would be removed, or when any download failed.
- /download?force=1: same as /download, but also remove songs when more than half would be removed (still skipped when any download failed)
- Only one download runs at a time: /download answers `already downloading` while one is running.
### status
- /now: name of the song that is playing
- /log: the last ~50 log lines (songs played, downloads, removed songs, errors)
- /download_status: `i/n` while downloading song i of n, otherwise `Not downloading` (also `Not downloading` during the first few seconds while the playlist is read)
### other
- /update: runs `git pull`, but mflask runs with working directory `/`, so it does not update the repo. Update by running `git pull` in /home/ubuntu/music_player and restarting instead.

Example: `curl http://<pi-ip>/download`

## Downloading
Songs are downloaded automatically every day at `AUTO_DOWNLOAD_TIME` (00:00 by default), and on demand with `/download`. Both do the same thing:
1. read the playlist with yt-dlp
2. download every song that is not already in the music folder (best m4a audio, no re-encoding), using the playlist title as the song name. A song is downloaded into `download_tmp` first and moved into the music folder when finished, so the player never picks a partial file.
3. remove local songs that are no longer in the playlist, unless any download failed, or (without `force=1`) more than half of the songs would be removed

Each step is written to `/log`. The daily download is skipped if the Pi is off at that time, and it is skipped (logged as `download already running, skip`) if a download is already running.

Resolving each new song takes about 30 s on a Pi 4 (QuickJS solves YouTube's JavaScript challenge), then it downloads at network speed. Songs already in the folder are skipped, so a run with no playlist changes takes a few seconds.

## Data folder (`/home/ubuntu/music_player_data/`)
- `music/`: the songs, named `<video id>.mp3`. The files are actually AAC audio in an m4a container; omxplayer plays them fine.
- `music_meta`: JSON `{video id: {"name": title, "volume": per-song volume}}`
- `log`: what /log shows
- `now_playing`: path of the song that is playing
- `vol_all`: overall volume
- `download_status`: exists only while downloading
- `download_tmp/`: exists only while a song is downloading

## Maintenance
- Update yt-dlp when downloads start failing (YouTube changes often):
  ```bash
  sudo env PIP_CONFIG_FILE=/dev/null /opt/yt-dlp/bin/pip install -U "yt-dlp[default]"
  ```
  `PIP_CONFIG_FILE=/dev/null` skips piwheels from /etc/pip.conf, whose wheels need a newer glibc than Buster's.
- Test yt-dlp against the playlist without changing anything:
  ```bash
  /opt/yt-dlp/bin/yt-dlp --js-runtimes quickjs:/opt/quickjs/bin/qjs --flat-playlist --print "%(id)s %(title)s" "<SONG_URL>"
  ```
- Replace all songs with a new playlist: change `SONG_URL`, restart, then call `/download?force=1`. Back up `music/` and `music_meta` first if you may want the old songs back.
- The Pi has no GitHub credentials. To push a commit made on the Pi, fetch it from another machine and push from there:
  ```bash
  git fetch ubuntu@<pi-ip>:music_player ytplaylist
  git push origin FETCH_HEAD:refs/heads/ytplaylist
  ```
