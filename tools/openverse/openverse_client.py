import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL = "https://api.openverse.org/v1"
USER_AGENT = "ViralVideoStudio/1.0 (+http://localhost:3456)"


def search(media_type: str, query: str, page_size: int = 5, category: str = "", aspect_ratio: str = ""):
    endpoint = "images" if media_type == "images" else "audio"
    params = {
        "q": query,
        "page_size": str(page_size),
        "license": "cc0",
        "mature": "false",
    }
    if endpoint == "audio":
        params["source"] = "freesound"
    if category and endpoint == "audio":
        params["category"] = category
    if aspect_ratio and endpoint == "images":
        params["aspect_ratio"] = aspect_ratio

    url = f"{BASE_URL}/{endpoint}/?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=15) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    results = data.get("results", [])
    if endpoint == "audio":
        results = [
            r for r in results
            if str(r.get("source", "")).lower() == "freesound"
            and str(r.get("license", "")).lower() == "cc0"
        ]
    else:
        results = [r for r in results if str(r.get("license", "")).lower() == "cc0"]
    data["results"] = results
    return data


def download(url: str, out_path: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    dest = Path(out_path)
    dest.parent.mkdir(parents=True, exist_ok=True)
    with urllib.request.urlopen(req, timeout=25) as resp:
        dest.write_bytes(resp.read())
    return str(dest)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: openverse_client.py <images|audio> <query> [page_size]", file=sys.stderr)
        sys.exit(1)
    mtype = sys.argv[1]
    q = sys.argv[2]
    ps = int(sys.argv[3]) if len(sys.argv) > 3 else 5
    data = search(mtype, q, ps)
    print(json.dumps({
        "result_count": data.get("result_count", 0),
        "results": [
            {
                "id": r.get("id"),
                "title": r.get("title"),
                "url": r.get("url"),
                "license": r.get("license"),
                "creator": r.get("creator"),
            }
            for r in data.get("results", [])
        ],
    }, ensure_ascii=False, indent=2))
