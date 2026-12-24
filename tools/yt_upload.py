#!/usr/bin/env python3
"""Upload a YouTube video using OAuth2 refresh token. No external dependencies needed."""
import json, sys, os, time, urllib.request, urllib.parse, tempfile

CREDS_FILE = os.path.join(os.path.dirname(__file__), "yt_credentials.json")
TOKEN_URL  = "https://oauth2.googleapis.com/token"
UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"

def get_access_token():
    with open(CREDS_FILE) as f:
        c = json.load(f)
    data = urllib.parse.urlencode({
        "client_id":     c["client_id"],
        "client_secret": c["client_secret"],
        "refresh_token": c["refresh_token"],
        "grant_type":    "refresh_token",
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=data, method="POST")
    with urllib.request.urlopen(req) as r:
        return json.load(r)["access_token"]

def upload_video(video_url, title, description, tags, publish_at, category_id="22"):
    print(f"Téléchargement de {video_url}...")
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp_path = tmp.name
    urllib.request.urlretrieve(video_url, tmp_path)
    file_size = os.path.getsize(tmp_path)
    print(f"Fichier: {file_size/1024/1024:.1f} MB")

    token = get_access_token()
    metadata = {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": category_id,
        },
        "status": {
            "privacyStatus": "private",
            "publishAt": publish_at,
            "madeForKids": False,
        }
    }
    meta_bytes = json.dumps(metadata).encode()

    # Initiate resumable upload
    headers = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4",
        "X-Upload-Content-Length": str(file_size),
    }
    req = urllib.request.Request(UPLOAD_URL, data=meta_bytes, headers=headers, method="POST")
    with urllib.request.urlopen(req) as r:
        upload_uri = r.getheader("Location")

    # Upload file in one chunk
    print("Upload en cours...")
    with open(tmp_path, "rb") as f:
        video_data = f.read()
    headers2 = {
        "Authorization": f"Bearer {token}",
        "Content-Type": "video/mp4",
        "Content-Length": str(file_size),
    }
    req2 = urllib.request.Request(upload_uri, data=video_data, headers=headers2, method="PUT")
    with urllib.request.urlopen(req2) as r:
        result = json.load(r)

    os.unlink(tmp_path)
    video_id = result["id"]
    print(f"✅ Uploadé: https://www.youtube.com/watch?v={video_id}")
    print(f"   Programmé: {publish_at}")
    return video_id

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python yt_upload.py <slug> [slug2 ...]")
        sys.exit(1)

    queue_file = os.path.join(os.path.dirname(__file__), "queue.json")
    with open(queue_file) as f:
        queue = json.load(f)

    slugs = sys.argv[1:]
    items = {v["slug"]: v for v in queue["file"]}

    for slug in slugs:
        if slug not in items:
            print(f"⚠️  Slug '{slug}' introuvable dans queue.json")
            continue
        v = items[slug]
        if v["status"] == "programme":
            print(f"⏭️  {slug} déjà programmé, on saute")
            continue

        video_url = f"https://raw.githubusercontent.com/D4N94/short/main/videos/{slug}.mp4"
        video_id = upload_video(
            video_url=video_url,
            title=v["title"],
            description=v["description"],
            tags=v.get("tags", []),
            publish_at=v["publish_at"],
            category_id="22",
        )

        # Update queue.json
        for item in queue["file"]:
            if item["slug"] == slug:
                item["status"] = "programme"
                item["video_id"] = video_id
                break
        with open(queue_file, "w") as f:
            json.dump(queue, f, ensure_ascii=False, indent=1)
        print(f"   queue.json mis à jour")

        if len(slugs) > 1:
            print("Pause 3s...")
            time.sleep(3)
