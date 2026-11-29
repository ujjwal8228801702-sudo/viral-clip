import os, re, json, uuid, glob, shutil, subprocess, requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

OUT = "clips"
os.makedirs(OUT, exist_ok=True)
app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
app.mount("/files", StaticFiles(directory=OUT), name="files")


class Req(BaseModel):
    url: str
    duration: int = 30
    vertical: bool = True


def to_sec(s):
    h, m, x = s.split(":")
    return int(h) * 3600 + int(m) * 60 + float(x)


def parse_vtt(path):
    out, last, cur = [], "", None
    for line in open(path, encoding="utf-8"):
        line = line.strip()
        m = re.match(r"(\d+:\d\d:\d\d\.\d+) -->", line)
        if m:
            cur = to_sec(m.group(1))
            continue
        if not line or line.startswith(("WEBVTT", "Kind:", "Language:")) or "-->" in line:
            continue
        t = re.sub(r"<[^>]+>", "", line).strip()
        if t and t != last and cur is not None:
            out.append((cur, t))
            last = t
    return out


def pick_with_ai(lines, dur):
    key = os.environ.get("GEMINI_API_KEY")
    if not key or not lines:
        return None
    text = "\n".join(f"[{int(t)}] {x}" for t, x in lines)[:60000]
    prompt = (
        f"Neeche ek video ka transcript hai ([seconds] text). Isme se sabse viral aur dilchasp "
        f"{dur} second ka continuous hissa chuno: strong hook se shuru ho aur baat poori hone par khatam. "
        'Sirf JSON do: {"start": <seconds>, "title": "<Hindi title>", "reason": "<ek line Hinglish me>"}. '
        f"start kisi vakya ki shuruaat par ho.\n\n{text}"
    )
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    r = requests.post(
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        params={"key": key},
        json={"contents": [{"parts": [{"text": prompt}]}],
              "generationConfig": {"responseMimeType": "application/json"}},
        timeout=90,
    )
    r.raise_for_status()
    return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])


@app.get("/")
def health():
    return {"ok": True}


@app.post("/clip")
def clip(r: Req):
    if r.duration not in (30, 60):
        raise HTTPException(400, "duration 30 ya 60 hi ho sakta hai")
    jid = uuid.uuid4().hex[:10]
    tmp = f"/tmp/{jid}"
    os.makedirs(tmp)
    try:
        p = subprocess.run(
            ["yt-dlp", "--no-playlist", "-f", "best[height<=720][ext=mp4]/best[height<=720]/best",
             "--write-subs", "--write-auto-subs", "--sub-langs", "hi.*,en.*", "--sub-format", "vtt",
             "--print", "duration", "--no-simulate", "-o", f"{tmp}/v.%(ext)s", r.url],
            capture_output=True, text=True, timeout=600,
        )
        vids = [f for f in glob.glob(f"{tmp}/v.*") if not f.endswith(".vtt")]
        if p.returncode != 0 or not vids:
            raise HTTPException(400, "Video download nahi hua. Link check karo.")
        total = float(p.stdout.strip().splitlines()[0])
        dur = min(r.duration, int(total))

        subs = glob.glob(f"{tmp}/*.vtt")
        lines = parse_vtt(subs[0]) if subs else []
        ai, info = False, {}
        try:
            info = pick_with_ai(lines, dur) or {}
            ai = bool(info)
        except Exception:
            info = {}
        start = float(info.get("start", total * 0.1))
        start = max(0.0, min(start, total - dur))

        vf = ["-vf", "crop=ih*9/16:ih,scale=720:1280"] if r.vertical else []
        subprocess.run(
            ["ffmpeg", "-y", "-ss", str(start), "-i", vids[0], "-t", str(dur), *vf,
             "-c:v", "libx264", "-preset", "veryfast", "-c:a", "aac", f"{OUT}/{jid}.mp4"],
            check=True, capture_output=True, timeout=600,
        )
        return {"url": f"/files/{jid}.mp4", "start": round(start), "duration": dur,
                "title": info.get("title", ""), "reason": info.get("reason", ""), "ai": ai}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
