# Viral Clip

Video ka link daalo, AI sabse viral 30 sec / 1 min ka hissa kaat dega.

- `backend/`: Python server (yt-dlp + Gemini AI + FFmpeg)
- `app/`: Android app (Capacitor)
- `.github/workflows/apk.yml`: APK apne aap banata hai

## Step 1: Gemini API key (free)
aistudio.google.com par jao, "Get API key" dabao, key copy kar lo.

## Step 2: Server chalao (Render, free)
1. Is poore folder ko apne GitHub repo me daalo.
2. render.com par New > Web Service > apna repo chuno.
3. Runtime: **Docker**, Root Directory: `backend`.
4. Environment variable: `GEMINI_API_KEY` = aapki key.
5. Deploy ke baad milne wala link (https://....onrender.com) copy kar lo.

Note: free server 15 min idle rehne par so jata hai, pehli baar clip me thoda zyada time lagega.
Note: YouTube kabhi kabhi cloud servers ko block karta hai. Aisa ho to server apne computer par chalao:
`cd backend && pip install -r requirements.txt && uvicorn main:app --host 0.0.0.0` (FFmpeg install hona chahiye).

## Step 3: APK banao
1. GitHub repo me **Actions** tab > "Build APK" > Run workflow.
2. Khatam hone par neeche **Artifacts** se `viral-clip-apk` download karo, zip kholo.
3. `app-debug.apk` phone me install karo (Unknown sources allow karna padega).

## Step 4: Use karo
App kholo > "Server ki setting" me Render ka link daalo > video link paste karo > "Clip banao".

## Kaise kaam karta hai
yt-dlp video + captions leta hai > Gemini transcript se viral hissa chunta hai > FFmpeg clip kaatta hai.
Captions na hon ya key na ho to hissa andaaze se chuna jata hai.
