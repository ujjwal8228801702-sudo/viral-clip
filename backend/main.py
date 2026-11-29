import os, re, json, uuid, glob, shutil, subprocess
import requests
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

OUT = "clips"
os.makedirs(OUT, exist_ok=True)
app = FastAPI(title="Viral Clip API")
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
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            m = re.match(r"(\d+:\d\d:\d\d\.\d+) -->", line)
            if m:
                cur = to_sec(m.group(1)); continue
            if not line or line.startswith(("WEBVTT", "Kind:", "Language:")) or "-->" in line:
                continue
            t = re.sub(r"<[^>]+>", "", line).strip()
            if t and t != last and cur is not None:
                out.append((cur, t)); last = t
    return out

def pick_with_ai(lines, dur):
    key = os.environ.get("GEMINI_API_KEY")
    if not key or not lines: return None
    transcript = "\n".join(f"[{int(t)}] {x}" for t, x in lines)[:60000]
    prompt = (f"Choose the most engaging continuous {dur}-second segment from this timestamped transcript. "
              'Return only JSON: {"start": seconds, "title": "Hindi title", "reason": "short Hinglish reason"}.\n' + transcript)
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    r = requests.post(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
        params={"key": key}, json={"contents":[{"parts":[{"text":prompt}]}],
        "generationConfig":{"responseMimeType":"application/json"}}, timeout=90)
    r.raise_for_status()
    return json.loads(r.json()["candidates"][0]["content"]["parts"][0]["text"])

@app.get("/")
def health():
    return {"ok": True, "service": "Viral Clip API"}

@app.post("/clip")
def clip(r: Req):
    if r.duration not in (30, 60): raise HTTPException(400, "Duration 30 ya 60 second honi chahiye.")
    jid = uuid.uuid4().hex[:10]; tmp = f"/tmp/{jid}"; os.makedirs(tmp)
    try:
        p = subprocess.run(["yt-dlp", "--no-playlist", "--js-runtimes", "deno",
            "--remote-components", "ejs:github",
            "-f", "best[height<=720][ext=mp4]/best[height<=720]/best",
            "--write-subs", "--write-auto-subs", "--sub-langs", "hi.*,en.*", "--sub-format", "vtt",
            "--print", "duration", "--no-simulate", "-o", f"{tmp}/v.%(ext)s", r.url],
            capture_output=True, text=True, timeout=600)
        vids = [f for f in glob.glob(f"{tmp}/v.*") if not f.endswith(".vtt")]
        if p.returncode != 0 or not vids:
            print(f"yt-dlp failed (exit={p.returncode}); stderr: {p.stderr[-4000:]}", flush=True)
            print(f"yt-dlp stdout: {p.stdout[-1000:]}", flush=True)
            raise HTTPException(400, "Video download nahi hua. YouTube ne request block ki ho sakti hai; Render Logs dekhein.")
        try: total = float(p.stdout.strip().splitlines()[0])
        except Exception:
            print(f"Could not parse yt-dlp duration; stdout: {p.stdout[-1000:]}", flush=True)
            raise HTTPException(400, "Video duration read nahi ho payi.")
        dur = min(r.duration, int(total))
        subs = glob.glob(f"{tmp}/*.vtt"); lines = parse_vtt(subs[0]) if subs else []
        info = {}
        try: info = pick_with_ai(lines, dur) or {}
        except Exception as e: print(f"Gemini clip selection failed: {str(e)[:500]}", flush=True)
        start = max(0.0, min(float(info.get("start", total * 0.1)), max(0, total-dur)))
        vf = ["-vf", "crop=ih*9/16:ih,scale=720:1280"] if r.vertical else []
        subprocess.run(["ffmpeg","-y","-ss",str(start),"-i",vids[0],"-t",str(dur),*vf,
            "-c:v","libx264","-preset","veryfast","-c:a","aac",f"{OUT}/{jid}.mp4"],
            check=True, capture_output=True, timeout=600)
        return {"url":f"/files/{jid}.mp4","start":round(start),"duration":dur,
            "title":info.get("title",""),"reason":info.get("reason",""),"ai":bool(info)}
    except HTTPException: raise
    except subprocess.TimeoutExpired: raise HTTPException(504, "Video process timeout ho gaya.")
    except Exception as e: raise HTTPException(500, f"Processing error: {str(e)[:250]}")
    finally: shutil.rmtree(tmp, ignore_errors=True)
