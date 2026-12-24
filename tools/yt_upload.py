#!/usr/bin/env python3
"""Upload YouTube videos via Data API v3 using OAuth2. Requires google-auth and google-api-python-client."""
import json, sys, os, time, tempfile, urllib.request

CREDS_FILE = os.path.join(os.path.dirname(__file__), "yt_credentials.json")

def get_youtube_client():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    with open(CREDS_FILE) as f:
        c = json.load(f)
    creds = Credentials(
        token=None,
        refresh_token=c["refresh_token"],
        token_uri="https://oauth2.googleapis.com/token",
        client_id=c["client_id"],
        client_secret=c["client_secret"],
        scopes=["https://www.googleapis.com/auth/youtube"],
    )
    return build("youtube", "v3", credentials=creds)

def upload_video(youtube, video_url, title, description, tags, publish_at, category_id="22"):
    from googleapiclient.http import MediaFileUpload

    print(f"Téléchargement de {video_url}...")
    with tempfile.NamedTemporaryFile(suffix=".mp4", delete=False) as tmp:
        tmp_path = tmp.name
    urllib.request.urlretrieve(video_url, tmp_path)
    print(f"Fichier: {os.path.getsize(tmp_path)/1024/1024:.1f} MB")

    body = {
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
        },
    }

    media = MediaFileUpload(tmp_path, mimetype="video/mp4", resumable=True)
    request = youtube.videos().insert(part="snippet,status", body=body, media_body=media)

    print("Upload en cours...")
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"  {int(status.progress() * 100)}%", end="\r")

    os.unlink(tmp_path)
    video_id = response["id"]
    print(f"\n✅ Uploadé: https://www.youtube.com/watch?v={video_id}")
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
    youtube = get_youtube_client()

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
            youtube=youtube,
            video_url=video_url,
            title=v["title"],
            description=v["description"],
            tags=v.get("tags", []),
            publish_at=v["publish_at"],
        )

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
