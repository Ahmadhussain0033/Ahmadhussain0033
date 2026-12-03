#!/usr/bin/env python3
"""
Live "now playing" card for the profile README, drawn from your Spotify presence.

Data: Lanyard (https://api.lanyard.rest/v1/users/<discord.userId>), the same source the site's
"listening" panel uses. Lanyard only knows what is playing *right now*, so this script also keeps a
small history.json of the tracks it has seen, and shows the last few as "recently played".

usage:  pip install fonttools && python3 tools/nowplaying.py <out_dir>
  <out_dir>/nowplaying.svg   the card
  <out_dir>/history.json     recent tracks (read back on the next run)

Runs every few minutes in .github/workflows/nowplaying.yml, which publishes the result to the
`nowplaying` branch (not main, so your history doesn't fill up with 5-minute commits).
Text is converted to vector paths (SVGs inside <img> can't load web fonts).
"""
import base64
import datetime as dt
import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import readme_cards as rc  # noqa: E402  (T, frame, http, colours)
from readme_cards import ACC, BG, DIM, GREEN, HI, LINE2, MUTE, esc  # noqa: E402

KEEP = 4  # tracks kept in history (the current one + the previous few)


def lanyard(uid):
    j = rc.http(f"https://api.lanyard.rest/v1/users/{uid}")
    if not j or not j.get("success"):
        return None
    return j["data"]


def hires(url):
    """Spotify serves the same cover at several sizes; the 300px one is plenty for a 150px tile"""
    return url.replace("ab67616d0000b273", "ab67616d00001e02")


def art_data_uri(url):
    raw = rc.http(hires(url), binary=True) or rc.http(url, binary=True)
    return "data:image/jpeg;base64," + base64.b64encode(raw).decode() if raw else None


def playlist(url):
    """public playlist info from Spotify's embed page (no API key needed); None if it can't be read"""
    m = re.search(r"playlist/([A-Za-z0-9]+)", url or "")
    if not m:
        return None
    raw = rc.http(f"https://open.spotify.com/embed/playlist/{m.group(1)}", binary=True)
    if not raw:
        return None
    try:
        h = raw.decode("utf-8", "ignore")
        blob = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', h, re.S).group(1)
        e = json.loads(blob)["props"]["pageProps"]["state"]["data"]["entity"]
        cover = ((e.get("coverArt") or {}).get("sources") or [{}])[0].get("url")
        return {"name": e.get("name") or e.get("title"), "owner": e.get("subtitle") or "", "cover": cover,
                "tracks": [{"song": x.get("title"), "artist": x.get("subtitle")} for x in e.get("trackList", [])], "id": m.group(1)}
    except Exception as ex:  # noqa: BLE001
        print("  (playlist unreadable:", ex, ")")
        return None


def load_history(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return []


def card(t, cur, history, now_ms, pl=None):
    """cur = the spotify dict from Lanyard, or None when nothing is playing"""
    W, H = 1200, 244
    parts = []
    # persona-style skewed shards, same language as the player card
    parts.append(f'<polygon points="600,0 1200,0 1200,{H} 480,{H}" fill="{GREEN}" fill-opacity=".045"/>')
    parts.append(f'<polygon points="648,0 680,0 580,{H} 548,{H}" fill="{GREEN}" fill-opacity=".08"/>')
    parts.append(f'<polygon points="694,0 700,0 600,{H} 594,{H}" fill="{GREEN}" fill-opacity=".5"/>')

    # ---- cover (or a spinning record when idle)
    ax, ay, A = 34, 34, 168
    if cur:
        art = art_data_uri(cur.get("album_art_url") or "")
    else:
        art = None
    parts.append(f'<rect x="{ax - 4}" y="{ay - 4}" width="{A + 8}" height="{A + 8}" rx="14" fill="none" stroke="{LINE2}" stroke-width="2"/>')
    if art:
        parts.append(f'<clipPath id="art"><rect x="{ax}" y="{ay}" width="{A}" height="{A}" rx="10"/></clipPath>'
                     f'<image href="{art}" x="{ax}" y="{ay}" width="{A}" height="{A}" clip-path="url(#art)" preserveAspectRatio="xMidYMid slice"/>')
    else:
        cx, cy = ax + A / 2, ay + A / 2
        grooves = "".join(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="{LINE2}" stroke-width="1"/>' for r in range(30, 80, 5))
        parts.append(f'<rect x="{ax}" y="{ay}" width="{A}" height="{A}" rx="10" fill="#141418"/>'
                     f'<g><circle cx="{cx}" cy="{cy}" r="78" fill="#16161a"/>{grooves}<circle cx="{cx}" cy="{cy}" r="22" fill="{HI}"/>'
                     f'<rect x="{cx - 6}" y="{cy - 20}" width="12" height="7" fill="{ACC}"/><circle cx="{cx}" cy="{cy}" r="5" fill="{BG}"/>'
                     f'<animateTransform attributeName="transform" type="rotate" from="0 {cx} {cy}" to="360 {cx} {cy}" dur="6s" repeatCount="indefinite"/></g>')

    x0 = 246
    # ---- status line
    if cur:
        parts.append(f'<circle cx="{x0 + 5}" cy="52" r="5" fill="{GREEN}"><animate attributeName="opacity" values="1;.25;1" dur="1.6s" repeatCount="indefinite"/></circle>')
        p, _ = t.path(t.monob, "LISTENING NOW  ·  SPOTIFY", 11, x0 + 20, 56, GREEN, 2.5)
    else:
        parts.append(f'<circle cx="{x0 + 5}" cy="52" r="5" fill="{MUTE}"/>')
        p, _ = t.path(t.monob, "NOT PLAYING RIGHT NOW  ·  SPOTIFY", 11, x0 + 20, 56, DIM, 2.5)
    parts.append(p)

    shown = cur or (history[0] if history else None)
    maxw = 360
    if shown:
        title = shown.get("song") or ""
        line, s = t.fit(t.disp, title, 40, maxw, 0.3)
        p, _ = t.path(t.disp, line, s, x0, 104, HI, 0.3)
        parts.append(p)
        by = "by " + (shown.get("artist") or "").replace(";", ",")
        line, s = t.fit(t.semi, by, 19, maxw)
        p, _ = t.path(t.semi, line, s, x0, 134, "#c9c9d0")
        parts.append(p)
        alb = shown.get("album") or ""
        if alb:
            line, s = t.fit(t.mono, "on " + alb, 12.5, maxw)
            p, _ = t.path(t.mono, line, s, x0, 158, DIM)
            parts.append(p)
        if not cur:
            p, _ = t.path(t.mono, "last seen playing", 11, x0, 190, MUTE)
            parts.append(p)
    else:
        p, _ = t.path(t.disp, "SILENCE", 40, x0, 104, HI, 1)
        parts.append(p)
        p, _ = t.path(t.mono, "nothing playing, and nothing played lately", 12.5, x0, 134, DIM)
        parts.append(p)

    # ---- progress bar: starts at the real position and runs to the end of the track
    if cur:
        ts = cur.get("timestamps") or {}
        st, en = ts.get("start"), ts.get("end")
        if st and en and en > st:
            total = (en - st) / 1000
            pos = max(0.0, min(total, (now_ms - st) / 1000))
            left = max(0.0, total - pos)
            bw = maxw
            parts.append(f'<rect x="{x0}" y="186" width="{bw}" height="4" rx="2" fill="{LINE2}"/>')
            parts.append(f'<rect x="{x0}" y="186" width="{bw * pos / total:.1f}" height="4" rx="2" fill="{GREEN}">'
                         f'<animate attributeName="width" from="{bw * pos / total:.1f}" to="{bw}" dur="{left:.0f}s" fill="freeze"/></rect>')
            mm = lambda s: f"{int(s) // 60}:{int(s) % 60:02d}"  # noqa: E731
            p, _ = t.path(t.mono, mm(pos), 10.5, x0, 210, MUTE)
            parts.append(p)
            p, _ = t.path(t.mono, mm(total), 10.5, x0 + bw, 210, MUTE, 0, "end")
            parts.append(p)

    # ---- pinned playlist (right section, on the shard)
    rx = 730
    p, _ = t.path(t.monob, "PINNED PLAYLIST", 11, rx, 56, ACC, 2.5)
    parts.append(p)
    if pl:
        pc = rc.http(pl["cover"], binary=True) if pl.get("cover") else None
        if pc:
            uri = "data:image/jpeg;base64," + base64.b64encode(pc).decode()
            parts.append(f'<clipPath id="pc"><rect x="{rx}" y="72" width="72" height="72" rx="10"/></clipPath>'
                         f'<image href="{uri}" x="{rx}" y="72" width="72" height="72" clip-path="url(#pc)" preserveAspectRatio="xMidYMid slice"/>')
            tx = rx + 90
        else:
            tx = rx
        line, s = t.fit(t.disp, pl["name"] or "playlist", 26, 1170 - tx)
        p, _ = t.path(t.disp, line, s, tx, 104, HI)
        parts.append(p)
        meta = (pl["owner"] or "").replace("Playlist \u00b7 ", "")
        n = len(pl["tracks"])
        line, s = t.fit(t.mono, f"{meta}  ·  {n}{'+' if n >= 100 else ''} songs" if meta else f"{n} songs", 10.5, 1170 - tx)
        p, _ = t.path(t.mono, line, s, tx, 126, DIM)
        parts.append(p)
        for i, tr in enumerate(pl["tracks"][:4]):
            y = 172 + i * 20
            p, _ = t.path(t.monob, f"{i + 1}", 10.5, rx, y, ACC)
            parts.append(p)
            line, s = t.fit(t.semi, f"{tr['song']}  ·  {tr['artist']}", 12.5, 1170 - rx - 22)
            p, _ = t.path(t.semi, line, s, rx + 18, y, "#c9c9d0")
            parts.append(p)
    else:
        p, _ = t.path(t.mono, "(playlist unavailable right now)", 11, rx, 88, MUTE)
        parts.append(p)

    stamp = dt.datetime.fromtimestamp(now_ms / 1000, dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    p, _ = t.path(t.mono, "synced " + stamp, 9.5, 246, H - 14, MUTE, 0)
    parts.append(p)

    label = f"listening now: {cur['song']} by {cur['artist']}" if cur else "not playing on spotify right now"
    return rc.frame(W, H, "\n".join(parts), label)


def main():
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(rc.OUT)
    os.makedirs(out, exist_ok=True)
    C = rc.site_config()
    uid = str((C.get("discord") or {}).get("userId") or "")
    now_ms = int(time.time() * 1000)
    hist_path = os.path.join(out, "history.json")
    history = load_history(hist_path)

    d = lanyard(uid) if uid.isdigit() else None
    if d is None:
        print("lanyard unreachable: leaving the card as it was")
        return 1
    cur = d.get("spotify") if d.get("listening_to_spotify") else None
    if cur:
        entry = {k: cur.get(k) for k in ("track_id", "song", "artist", "album")}
        history = [entry] + [h for h in history if h.get("track_id") != entry["track_id"]]
        history = history[:KEEP + 1]

    pl = playlist(((C.get("spotify") or {}).get("playlist")) or "")
    svg = card(rc.T(), cur, history, now_ms, pl)
    with open(os.path.join(out, "nowplaying.svg"), "w", encoding="utf-8") as fh:
        fh.write(svg)
    with open(hist_path, "w", encoding="utf-8") as fh:
        json.dump(history, fh, ensure_ascii=False, indent=1)
    print("nowplaying.svg", len(svg) // 1024, "KB", "|", f"{cur['song']} - {cur['artist']}" if cur else "idle")
    return 0


if __name__ == "__main__":
    sys.exit(main())
