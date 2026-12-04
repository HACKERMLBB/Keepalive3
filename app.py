import os
import requests
import threading
import time
import random
from datetime import date, datetime
from flask import Flask, request

app = Flask(__name__)

MIXDROP_EMAIL = os.environ.get("MIXDROP_EMAIL")
MIXDROP_KEY = os.environ.get("MIXDROP_KEY")

CACHE = {"videos": [], "time": 0}
STATUS = {"last_check": "තවම Check වෙලා නෑ", "today_checked": 0, "total_videos": 0, "failed": []}
FAILED_LIST = []

def get_videos():
    if time.time() - CACHE["time"] < 3600 and CACHE["videos"]:
        return CACHE["videos"]
    videos = []
    seen = set()
    def fetch_all_folders(folder_id=0):
        page = 1
        while True:
            url = f"https://api.mixdrop.ag/folderlist?email={MIXDROP_EMAIL}&key={MIXDROP_KEY}&id={folder_id}&page={page}"
            try:
                data = requests.get(url, timeout=20).json()
            except:
                break
            if not data.get('success'):
                break
            result = data.get('result', {})
            for f in result.get('files', []):
                fileref = f.get('fileref')
                if fileref and fileref not in seen:
                    seen.add(fileref)
                    videos.append({
                        'title': f.get('title', 'No Title'),
                        'embed': f.get('embedurl') or f"https://mixdrop.ag/e/{fileref}",
                        'link': f.get('url') or f"https://mixdrop.ag/f/{fileref}",
                        'folder_id': folder_id
                    })
            for folder in result.get('folders', []):
                fid = folder.get('id')
                if fid is not None:
                    fetch_all_folders(folder_id=fid)
            total_pages = data.get('pages', 1)
            if page >= total_pages:
                break
            page += 1
    fetch_all_folders(folder_id=0)
    CACHE["videos"] = videos
    CACHE["time"] = time.time()
    STATUS["total_videos"] = len(videos)
    return videos

# --- 1MB Download + View 1 ---
def ping_list(videos_list):
    for v in videos_list:
        success = False
        try:
            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/120.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml',
                'Referer': 'https://mixdrop.ag/'
            }
            # View 1 වැටෙන්න Embed එක Open කරනවා
            r = requests.get(v['embed'], timeout=30, headers=headers, stream=True)
            downloaded = 0
            # 1MB වෙනකන් Download කරනවා
            for chunk in r.iter_content(chunk_size=8192):
                if chunk:
                    downloaded += len(chunk)
                    if downloaded >= 1024 * 1024:  # 1MB
                        break
            r.close()
            if downloaded > 0:
                success = True
        except:
            success = False

        if success:
            STATUS["today_checked"] += 1
            STATUS["last_check"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S") + " - " + v['title'][:30]
        else:
            # Fail උනොත් පහුවදා ආයේ Check කරන්න List එකට දානවා
            FAILED_LIST.append(v)
        time.sleep(30)

def do_ping_in_background():
    try:
        videos = get_videos()
        if not videos:
            return
        # කලින් Fail උන ටික මුලින්ම Check කරනවා
        batch = []
        if FAILED_LIST:
            batch.extend(FAILED_LIST[:50])
            FAILED_LIST.clear()

        total = len(videos)
        per_day = max(1, total // 55)
        day_num = date.today().toordinal()
        start = (day_num * per_day) % total
        for i in range(per_day):
            batch.append(videos[(start + i) % total])
        random.shuffle(batch)
        ping_list(batch)
    except:
        pass

@app.route('/')
def home():
    all_videos = get_videos()
    
    # --- SEARCH BAR එකේ වැඩේ මෙතනින් පටන් ---
    search_query = request.args.get('search', '').strip()
    if search_query:
        # Title එකේ search වචනේ තියෙන ඒවා විතරක් ගන්නවා (case-insensitive)
        videos = [v for v in all_videos if search_query.lower() in v.get('title', '').lower()]
    else:
        videos = all_videos
    # --- SEARCH BAR එකේ වැඩේ මෙතනින් ඉවරයි ---

    page = int(request.args.get('page', 1))
    per_page = 12
    total_pages = max(1, (len(videos) + per_page - 1) // per_page)
    page_videos = videos[(page-1)*per_page : page*per_page]

    # Page එකේ 12ටම 1MB + View 1
    thread = threading.Thread(target=ping_list, args=(page_videos,))
    thread.start()

    cards = ""
    for v in page_videos:
        cards += f"""
        <div class="card">
            <div class="video-box">
                <iframe src="{v['embed']}" frameborder="0" allowfullscreen></iframe>
            </div>
            <div class="card-body">
                <h3>{v['title']}</h3>
                <a href="{v['link']}" target="_blank" class="btn">▶ Watch / Download</a>
            </div>
        </div>
        """
    
    # Search වෙලා කිසිම එකක් නැත්නම් පෙන්නන message එක
    if not cards:
        cards = f"<p style='text-align:center; grid-column:1/-1; padding:40px; font-size:18px;'>😢 '{search_query}' වලට කිසිම video එකක් හම්බුනේ නෑ බන්</p>"

    html = f"""
    <!DOCTYPE html><html><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width, initial-scale=1.0"><title>MLBB Videos</title>
    <style>
        * {{ margin:0; padding:0; box-sizing:border-box; font-family:Arial; }}
        body {{ background:#0f0f0f; color:white; }}
        header {{ background: linear-gradient(135deg, #ff2d55, #7b2ff7); padding:22px 15px; text-align:center; position:sticky; top:0; z-index:10; }}
        .search-box {{ display:flex; max-width:600px; margin:15px auto 0; gap:8px; }}
        .search-box input {{ flex:1; padding:12px 15px; border:none; border-radius:25px; font-size:15px; outline:none; }}
        .search-box button {{ background:#0f0f0f; color:white; border:none; padding:12px 22px; border-radius:25px; font-weight:bold; cursor:pointer; font-size:15px; }}
        .search-box button:hover {{ background:#222; }}
        .clear-btn {{ background:#fff !important; color:#000 !important; text-decoration:none; padding:12px 18px; border-radius:25px; font-weight:bold; font-size:14px; display:flex; align-items:center; }}
        .grid {{ display:grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap:18px; padding:18px 15px; max-width:1200px; margin:0 auto; }}
        .card {{ background:#1a1a1a; border-radius:15px; overflow:hidden; }}
        .video-box {{ position:relative; width:100%; padding-top:56.25%; background:#000; }}
        .video-box iframe {{ position:absolute; top:0; left:0; width:100%; height:100%; }}
        .card-body {{ padding:14px; }} .card-body h3 {{ font-size:15px; height:42px; overflow:hidden; }}
        .btn {{ display:block; text-align:center; background:#ff2d55; color:white; text-decoration:none; padding:10px; border-radius:10px; font-weight:bold; margin-top:10px; }}
        .pages {{ text-align:center; padding:20px; }} .pages a {{ color:white; background:#222; padding:10px 18px; margin:5px; border-radius:20px; text-decoration:none; display:inline-block; }}
        @media (max-width:600px) {{ .grid {{ grid-template-columns:1fr; }} }}
    </style></head>
    <body><header><h1>🎬 CAM4 FULL VIDEOS</h1><p>Total: {len(videos)} Videos • Page {page}/{total_pages}</p>
    <form class="search-box" action="/" method="get">
        <input type="text" name="search" placeholder="🔍 Video එකක් හොයන්න..." value="{search_query}">
        <button type="submit">Search</button>
        <a href="/" class="clear-btn">✖ Clear</a>
    </form>
    </header>
    <div class="grid">{cards}</div>
    <div class="pages"><a href="/?search={search_query}&page={max(1,page-1)}">⬅ Prev</a><a href="/?search={search_query}&page={min(total_pages,page+1)}">Next ➡</a></div>
    </body></html>
    """
    return html

# UptimeRobot එකට
@app.route('/keepalive')
def keepalive():
    thread = threading.Thread(target=do_ping_in_background)
    thread.start()
    return "OK - Active Check Started - 1MB Mode"

# Cron-job.org එකට - දෙවෙනි Keepalive එක
@app.route('/cron')
def cron():
    thread = threading.Thread(target=do_ping_in_background)
    thread.start()
    return "OK - Cron Check Started"

# Status බලන්න
@app.route('/status')
def status():
    return f"""
    <h2>✅ Status</h2>
    <p><b>Total Videos:</b> {STATUS['total_videos']}</p>
    <p><b>Today Checked:</b> {STATUS['today_checked']}</p>
    <p><b>Last Check:</b> {STATUS['last_check']}</p>
    <p><b>Failed Retry List:</b> {len(FAILED_LIST)}</p>
    <p>මේකෙන් වැඩේ වෙනවද කියලා බලන්න පුලුවන්</p>
    """

@app.route('/api/videos')
def api_videos():
    v = get_videos()
    return {"total": len(v), "videos": v}

if __name__ == '__main__':
    port = int(os.environ.get("PORT", 10000))
    app.run(host='0.0.0.0', port=port)
