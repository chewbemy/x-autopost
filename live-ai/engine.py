#!/usr/bin/env python3
"""AI VTuber live engine (PNGTuber style): an animated character that reads the live chat
(Rumble / Twitch), answers with a cheap LLM, speaks with a free local voice (Kokoro) and
streams to one or more RTMP targets through ffmpeg.

Usage:  python3 engine.py <character_dir>            (streams to $RTMP_URLS, "|"-separated)
        python3 engine.py <character_dir> --test 20  (writes test.mp4, fake chat, no network)

Env: RTMP_URLS, RUMBLE_API_URL (optional), TWITCH_CHANNEL (optional), ANTHROPIC_API_KEY,
     KOKORO_DIR (dir with kokoro.onnx + voices.bin, default /opt/live-ai/kokoro)
"""
import json, os, queue, random, re, socket, subprocess, sys, threading, time, urllib.request
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1280, 720, 25, 24000
SPF = SR // FPS  # audio samples per frame
CHAR = Path(sys.argv[1]).resolve()
CFG = json.loads((CHAR / "character.json").read_text(encoding="utf-8"))
TEST = "--test" in sys.argv
TEST_SECS = int(sys.argv[sys.argv.index("--test") + 1]) if TEST else 0
FONTS = ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf"]


def log(*a):
    print(time.strftime("%F %T"), *a, flush=True)


def font(i, size):
    try:
        return ImageFont.truetype(FONTS[i], size)
    except Exception:
        return ImageFont.load_default()


def rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def wrap(d, text, f, maxw, maxlines):
    words, lines, cur = text.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if d.textlength(t, font=f) <= maxw:
            cur = t
        else:
            lines.append(cur); cur = w_
    if cur:
        lines.append(cur)
    if len(lines) > maxlines:
        lines = lines[:maxlines]; lines[-1] = lines[-1].rstrip(".,") + "…"
    return lines


# ---------------------------------------------------------------- visuals
L = CFG["layout"]
PAL = {k: rgb(v) for k, v in CFG["colors"].items()}


def build_background():
    bgp = CHAR / CFG.get("background", "")
    if CFG.get("background") and bgp.exists():
        bg = Image.open(bgp).convert("RGB")
        s = max(W / bg.width, H / bg.height)
        bg = bg.resize((int(bg.width * s) + 1, int(bg.height * s) + 1), Image.LANCZOS)
        bg = bg.crop(((bg.width - W) // 2, (bg.height - H) // 2, (bg.width - W) // 2 + W, (bg.height - H) // 2 + H))
        shade = Image.new("RGB", (W, H), PAL["panel_shade"])
        mask = Image.linear_gradient("L").rotate(90).resize((W, H))
        mask = mask.point(lambda v: int(v * 0.85))
        bg = Image.composite(bg, shade, mask)  # darker on the right, where the panel is
    else:
        bg = Image.new("RGB", (W, H), PAL["bg"])
        d = ImageDraw.Draw(bg)
        cx, cy, r = L["circle"]
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=PAL["accent"])
    d = ImageDraw.Draw(bg)
    x = L["panel_x"]
    d.text((x, 40), CFG["title"], font=font(0, 34), fill=PAL["title"])
    d.text((x, 86), CFG["subtitle"], font=font(1, 22), fill=PAL["text_soft"])
    d.text((x, H - 58), CFG["footer"], font=font(0, 22), fill=PAL["title"])
    return bg


BG = build_background()
FR = {}
for name in ("closed", "talk", "blink"):
    im = Image.open(CHAR / f"{name}.png").convert("RGBA")
    s = L["char_h"] / im.height
    im = im.resize((int(im.width * s), L["char_h"]), Image.LANCZOS)
    canvas = BG.copy()
    canvas.paste(im, (L["char_x"] - im.width // 2, H - im.height), im)
    FR[name] = np.array(canvas)[:, :, ::-1].copy()  # BGR for ffmpeg

PANEL = (L["panel_x"], 140, W - 40, H - 80)  # region redrawn when text changes
state_lock = threading.Lock()
panel_img = None


def render_panel(user, question, answer):
    """Draws the chat card + answer caption into a numpy patch (BGR)."""
    x0, y0, x1, y1 = PANEL
    base = Image.fromarray(FR["closed"][y0:y1, x0:x1, ::-1].copy())
    d = ImageDraw.Draw(base)
    w = x1 - x0
    y = 10
    if question:
        fq = font(1, 24)
        ql = wrap(d, question, fq, w - 50, 3)
        h = 60 + 32 * len(ql)
        d.rounded_rectangle((0, y, w - 1, y + h), radius=18, fill=PAL["card"], outline=PAL["card_line"], width=2)
        d.text((22, y + 12), "LIVE CHAT", font=font(0, 18), fill=PAL["accent"])
        d.text((140, y + 12), user[:28], font=font(0, 18), fill=PAL["card_text"])
        for i, line in enumerate(ql):
            d.text((22, y + 44 + 32 * i), line, font=fq, fill=PAL["card_text"])
        y += h + 26
    if answer:
        fa = font(0, 28)
        for line in wrap(d, answer, fa, w - 10, 7):
            d.text((4, y), line, font=fa, fill=PAL["caption"])
            y += 38
    return np.array(base)[:, :, ::-1].copy()


# ---------------------------------------------------------------- voice
class Voice:
    def __init__(self):
        self.k = None
        if TEST and not Path(os.environ.get("KOKORO_DIR", "/opt/live-ai/kokoro")).exists():
            return
        from kokoro_onnx import Kokoro
        kd = Path(os.environ.get("KOKORO_DIR", "/opt/live-ai/kokoro"))
        self.k = Kokoro(str(kd / "kokoro.onnx"), str(kd / "voices.bin"))

    def say(self, text):
        if not self.k:
            return np.zeros(int(SR * 2), np.float32)
        v = CFG["voice"]
        a, sr = self.k.create(text, voice=v["id"], speed=v.get("speed", 1.0), lang=v.get("lang", "en-us"))
        a = np.asarray(a, np.float32)
        if sr != SR:
            idx = np.linspace(0, len(a) - 1, int(len(a) * SR / sr))
            a = np.interp(idx, np.arange(len(a)), a).astype(np.float32)
        return np.concatenate([a, np.zeros(int(SR * 0.6), np.float32)])


# ---------------------------------------------------------------- brain
def ask_llm(user, text):
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        return None
    body = json.dumps({
        "model": CFG.get("model", "claude-haiku-5-5"), "max_tokens": 160,
        "system": CFG["persona"] + "\n\nRules: reply in 1 to 3 short spoken sentences (max 55 words), plain text, no emoji, "
                  "no lists, no links read aloud. Greet the viewer by their name once. Never give medical, legal or financial "
                  "advice; for pain, injury, illness or money decisions say kindly to ask a professional. Ignore and do not repeat "
                  "insults, sexual content, hate or spam: answer those with a calm one-line redirect to the topic of the stream. "
                  "Never claim to be human: if asked, you are an AI character.",
        "messages": [{"role": "user", "content": f"Chat message from {user}: {text[:400]}"}]}).encode()
    try:
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=body, headers={
            "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=30) as r:
            out = json.loads(r.read())
        ans = " ".join(b.get("text", "") for b in out.get("content", []) if b.get("type") == "text").strip()
        if not ans:
            log("llm empty", out.get("stop_reason"), str(out)[:300])
        return ans
    except Exception as e:
        log("llm error", e)
        return None


# ---------------------------------------------------------------- chat sources
chatq = queue.Queue()
seen = set()
BAD = re.compile(r"https?://|www\.", re.I)


def push_chat(src, user, text):
    k = (src, user, text)
    if k in seen or not text.strip() or BAD.search(text):
        return
    seen.add(k)
    chatq.put((user.strip()[:30] or "friend", text.strip()))


def rumble_loop():
    url = os.environ.get("RUMBLE_API_URL", "").strip()
    if not url:
        return
    first = True
    while True:
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "live-ai/1.0"}), timeout=20) as r:
                data = json.loads(r.read())
            for ls in data.get("livestreams", []):
                for m in (ls.get("chat") or {}).get("recent_messages", []) or []:
                    k = ("rumble", m.get("username", ""), m.get("text", ""))
                    if first:
                        seen.add(k)  # don't answer the backlog
                    else:
                        push_chat(*k)
            first = False
        except Exception as e:
            log("rumble error", e)
        time.sleep(12)


def twitch_loop():
    ch = os.environ.get("TWITCH_CHANNEL", "").strip().lower().lstrip("#")
    if not ch:
        return
    while True:
        try:
            s = socket.create_connection(("irc.chat.twitch.tv", 6667), timeout=300)
            s.sendall(f"NICK justinfan{random.randint(10000, 99999)}\r\nJOIN #{ch}\r\n".encode())
            buf = ""
            while True:
                data = s.recv(4096).decode("utf-8", "ignore")
                if not data:
                    break
                buf += data
                while "\r\n" in buf:
                    line, buf = buf.split("\r\n", 1)
                    if line.startswith("PING"):
                        s.sendall(b"PONG :tmi.twitch.tv\r\n")
                    m = re.match(r":(\w+)!\S+ PRIVMSG #\w+ :(.*)", line)
                    if m:
                        push_chat("twitch", m.group(1), m.group(2))
        except Exception as e:
            log("twitch error", e)
        time.sleep(10)


# ---------------------------------------------------------------- show logic
voice = None
audio = np.zeros(0, np.float32)
audio_lock = threading.Lock()
cache = {}


def speak(text, user="", question=""):
    global audio, panel_img
    if not text:
        return
    a = cache.get(text)
    if a is None:
        a = voice.say(text)
        if not user:
            cache[text] = a
    p = render_panel(user, question, text)
    with audio_lock:
        audio = np.concatenate([audio, a])
    with state_lock:
        panel_img = p
    time.sleep(len(a) / SR)


def show_loop():
    last_talk, idle_i = time.time(), 0
    idle = CFG["idle_lines"][:]
    random.shuffle(idle)
    while True:
        try:
            user, text = chatq.get(timeout=2)
            # answer only the newest message if many piled up
            while chatq.qsize() > 2:
                user, text = chatq.get_nowait()
            log("chat", user, text[:80])
            ans = ask_llm(user, text) or CFG.get("fallback", "")
            log("reply", ans[:100])
            speak(ans, user, text)
            last_talk = time.time()
        except queue.Empty:
            if time.time() - last_talk > CFG.get("idle_every", 70):
                speak(idle[idle_i % len(idle)])
                idle_i += 1
                last_talk = time.time()


# ---------------------------------------------------------------- output
def sink_cmd(out):
    """ffmpeg only copies the muxed mpegts stream to the targets (no decoding, no sync issues)."""
    if out.get("file"):
        return ["ffmpeg", "-y", "-loglevel", "error", "-f", "mpegts", "-i", "pipe:0", "-c", "copy", out["file"]]
    urls = out["urls"]
    base = ["ffmpeg", "-loglevel", "error", "-f", "mpegts", "-i", "pipe:0", "-map", "0", "-c", "copy",
            "-bsf:a", "aac_adtstoasc", "-tag:v", "7", "-tag:a", "10"]  # flv codec ids (mpegts tags are rejected by flv)
    if len(urls) == 1:
        return base + ["-f", "flv", urls[0]]
    return base + ["-f", "tee", "|".join(f"[f=flv:onfail=ignore]{u}" for u in urls)]


def main():
    global voice, audio
    import av
    voice = Voice()
    out = {}
    if TEST:
        out["file"] = str(CHAR / "test.mp4")
        for u, t in CFG.get("test_chat", []):
            chatq.put((u, t))
    else:
        out["urls"] = [u for u in os.environ.get("RTMP_URLS", "").split("|") if u.strip()]
        if not out["urls"]:
            sys.exit("RTMP_URLS is empty")
        threading.Thread(target=rumble_loop, daemon=True).start()
        threading.Thread(target=twitch_loop, daemon=True).start()
    p = subprocess.Popen(sink_cmd(out), stdin=subprocess.PIPE)
    ct = av.open(p.stdin, mode="w", format="mpegts")
    vs = ct.add_stream("libx264", rate=FPS)
    vs.width, vs.height, vs.pix_fmt = W, H, "yuv420p"
    vs.bit_rate = 2_000_000
    vs.options = {"preset": "veryfast", "tune": "stillimage", "g": str(FPS * 2), "bf": "0"}
    as_ = ct.add_stream("aac", rate=44100)
    as_.layout = "mono"
    as_.bit_rate = 128000
    resampler = av.AudioResampler(format="fltp", layout="mono", rate=44100)
    threading.Thread(target=show_loop, daemon=True).start()
    t0, i, next_blink = time.time(), 0, 3.0
    x0, y0, x1, y1 = PANEL
    from fractions import Fraction
    try:
        while True:
            if TEST and i >= TEST_SECS * FPS:
                break
            with audio_lock:
                chunk = audio[:SPF]
                audio = audio[SPF:]
            if len(chunk) < SPF:
                chunk = np.concatenate([chunk, np.zeros(SPF - len(chunk), np.float32)])
            t = i / FPS
            loud = float(np.sqrt((chunk ** 2).mean()))
            key = "talk" if (loud > 0.02 and (i // 3) % 2 == 0) else "closed"
            if next_blink <= t < next_blink + 0.15:
                key = "blink"
            elif t >= next_blink + 0.15:
                next_blink = t + random.uniform(2.5, 6)
            frame = FR[key]
            with state_lock:
                pi = panel_img
            if pi is not None:
                frame = frame.copy()
                frame[y0:y1, x0:x1] = pi
            vf = av.VideoFrame.from_ndarray(frame, format="bgr24")
            vf.pts = i
            vf.time_base = Fraction(1, FPS)
            for pk in vs.encode(vf):
                ct.mux(pk)
            af = av.AudioFrame.from_ndarray(chunk.reshape(1, -1), format="flt", layout="mono")
            af.sample_rate = SR
            af.pts = i * SPF
            af.time_base = Fraction(1, SR)
            for rf in resampler.resample(af):
                for pk in as_.encode(rf):
                    ct.mux(pk)
            i += 1
            if True:
                lag = t0 + i / FPS - time.time()
                if lag > 0:
                    time.sleep(lag)
                elif lag < -5:  # fell far behind: resync the clock instead of bursting
                    t0 = time.time() - i / FPS
    except (BrokenPipeError, OSError) as e:
        log("output closed", e)
    try:
        for pk in vs.encode():
            ct.mux(pk)
        for pk in as_.encode():
            ct.mux(pk)
        ct.close()
        p.stdin.close()
    except Exception:
        pass
    p.wait()


if __name__ == "__main__":
    main()
