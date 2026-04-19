from __future__ import annotations

import json
import os
import subprocess
import threading
import webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib import parse, request
import mimetypes
import xml.etree.ElementTree as ET
from dotenv import load_dotenv

from urllib import parse, request, error


load_dotenv()
api_key = os.getenv("GROQ_API_KEY")



ROOT = Path(__file__).resolve().parent
STATIC_DIR = ROOT / "static"
DATA_DIR = ROOT / "data"
MEMORY_FILE = DATA_DIR / "memory.json"
CONFIG_FILE = ROOT / "config.json"
HOST = "127.0.0.1"
PORT = 8765


DEFAULT_CONFIG = {
    "assistant_name": "Sidhu",
    "hotword": "heyy sidhu",
    "alpha_vantage_api_key": "demo",
    "groq_api_key": "",
    "groq_model": "llama-3.3-70b-versatile",
    "cloud_memory": {
        "enabled": False,
        "provider": "jsonbin",
        "jsonbin_bin_id": "",
        "jsonbin_api_key": ""
    }
}


APP_ALIASES = {
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "notepad": "notepad.exe",
    "paint": "mspaint.exe",
    "camera": "microsoft.windows.camera:",
    "settings": "ms-settings:",
    "command prompt": "cmd.exe",
    "cmd": "cmd.exe",
    "powershell": "powershell.exe",
    "file explorer": "explorer.exe",
    "explorer": "explorer.exe",
    "chrome": "chrome.exe",
    "edge": "msedge.exe",
    "word": "winword.exe",
    "excel": "excel.exe",
    "powerpoint": "powerpnt.exe",
    "whatsapp": "whatsapp:",
    "spotify": "spotify.exe",
    "vscode": "code.exe",
    "visual studio code": "code.exe",
    "task manager": "taskmgr.exe",
}


def ensure_files() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_FILE.exists():
        CONFIG_FILE.write_text(json.dumps(DEFAULT_CONFIG, indent=2), encoding="utf-8")
    if not MEMORY_FILE.exists():
        MEMORY_FILE.write_text(json.dumps({"items": []}, indent=2), encoding="utf-8")


def load_json(path: Path, fallback: dict) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return fallback


def save_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_config() -> dict:
    data = DEFAULT_CONFIG.copy()
    data.update(load_json(CONFIG_FILE, DEFAULT_CONFIG))
    return data


def load_memory() -> dict:
    return load_json(MEMORY_FILE, {"items": []})


def save_memory(memory: dict) -> None:
    save_json(MEMORY_FILE, memory)


def cloud_sync_push(memory: dict, config: dict) -> str | None:
    cloud = config.get("cloud_memory", {})
    if not cloud.get("enabled"):
        return None
    if cloud.get("provider") != "jsonbin":
        return "Cloud sync provider is not supported in this build."

    bin_id = cloud.get("jsonbin_bin_id", "").strip()
    api_key = cloud.get("jsonbin_api_key", "").strip()
    if not bin_id or not api_key:
        return "Cloud sync is enabled but JSONBin keys are missing in config.json."

    url = f"https://api.jsonbin.io/v3/b/{bin_id}"
    req = request.Request(
        url,
        data=json.dumps(memory).encode("utf-8"),
        method="PUT",
        headers={
            "Content-Type": "application/json",
            "X-Access-Key": api_key,
            "X-Bin-Versioning": "false",
        },
    )
    try:
        with request.urlopen(req, timeout=20) as response:
            response.read()
        return None
    except Exception as exc:
        return f"Cloud sync failed: {exc}"


def cloud_sync_pull(config: dict) -> tuple[dict | None, str | None]:
    cloud = config.get("cloud_memory", {})
    if not cloud.get("enabled"):
        return None, None
    if cloud.get("provider") != "jsonbin":
        return None, "Cloud sync provider is not supported in this build."

    bin_id = cloud.get("jsonbin_bin_id", "").strip()
    api_key = cloud.get("jsonbin_api_key", "").strip()
    if not bin_id or not api_key:
        return None, "Cloud sync is enabled but JSONBin keys are missing in config.json."

    url = f"https://api.jsonbin.io/v3/b/{bin_id}/latest"
    req = request.Request(url, headers={"X-Access-Key": api_key})
    try:
        with request.urlopen(req, timeout=20) as response:
            payload = json.loads(response.read().decode("utf-8"))
        record = payload.get("record", {"items": []})
        return record, None
    except Exception as exc:
        return None, f"Cloud pull failed: {exc}"


def respond_json(handler: BaseHTTPRequestHandler, payload: dict, status: int = 200) -> None:
    body = json.dumps(payload).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.send_header("Cache-Control", "no-store")
    handler.end_headers()
    handler.wfile.write(body)


def serve_file(handler: BaseHTTPRequestHandler, relative_path: str) -> None:
    file_path = (STATIC_DIR / relative_path.lstrip("/")).resolve()
    if not str(file_path).startswith(str(STATIC_DIR.resolve())) or not file_path.exists():
        handler.send_error(404)
        return

    content_type = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
    data = file_path.read_bytes()
    handler.send_response(200)
    handler.send_header("Content-Type", content_type)
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


def fetch_json(url: str) -> dict:
    with request.urlopen(url, timeout=20) as response:
        return json.loads(response.read().decode("utf-8"))


def fetch_text(url: str) -> str:
    with request.urlopen(url, timeout=20) as response:
        return response.read().decode("utf-8", errors="replace")
    
def fetch_json(url: str) -> dict:
    ...

def fetch_text(url: str) -> str:
    ...

def generate_code_with_groq(prompt: str) -> str:
    config = load_config()
    api_key = config.get("groq_api_key", "").strip()
    model = config.get("groq_model", "llama-3.3-70b-versatile")

    if not api_key:
        return "Groq API key missing in config.json"

    url = "https://api.groq.com/openai/v1/chat/completions"
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": "You are a coding assistant. Return only code. No explanation."
            },
            {
                "role": "user",
                "content": prompt
            }
        ],
        "temperature": 0.2
    }

    req = request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    try:
        with request.urlopen(req, timeout=30) as response:
            data = json.loads(response.read().decode("utf-8"))
        return data["choices"][0]["message"]["content"]
    except error.HTTPError as exc:
        return f"Groq API error: {exc.read().decode('utf-8', errors='replace')}"
    except Exception as exc:
        return f"Groq request failed: {exc}"

def normalize(text: str) -> str:
    ...



def normalize(text: str) -> str:
    return " ".join(text.lower().strip().split())


def remember_fact(text: str) -> dict:
    memory = load_memory()
    item = {
        "id": len(memory["items"]) + 1,
        "text": text.strip(),
        "created_at": datetime.now().isoformat(timespec="seconds"),
    }
    memory["items"].append(item)
    save_memory(memory)
    config = load_config()
    cloud_error = cloud_sync_push(memory, config)
    return {"ok": True, "item": item, "cloud_error": cloud_error}


def search_memory(query: str) -> list[dict]:
    memory = load_memory()
    q = normalize(query)
    if not q:
        return memory["items"][-10:][::-1]
    results = [item for item in memory["items"] if q in normalize(item["text"])]
    return results[::-1][:10]


def sync_memory_from_cloud() -> tuple[bool, str]:
    config = load_config()
    record, error = cloud_sync_pull(config)
    if error:
        return False, error
    if record is None:
        return False, "Cloud memory is disabled."
    save_memory(record)
    return True, "Cloud memory synced."


def open_website(target: str) -> str:
    target = target.strip()
    if not target:
        return "Website name is missing."
    lowered = target.lower()
    if lowered.startswith(("http://", "https://")):
        url = target
    elif "." in target and " " not in target:
        url = f"https://{target}"
    else:
        url = f"https://www.google.com/search?q={parse.quote(target)}"
    webbrowser.open(url)
    return f"Opened {target}."


def open_youtube(query: str) -> str:
    query = query.strip()
    if not query:
        webbrowser.open("https://www.youtube.com")
        return "Opened YouTube."
    webbrowser.open(f"https://www.youtube.com/results?search_query={parse.quote(query)}")
    return f"Opened YouTube for {query}."


def open_software(app_name: str) -> str:
    app_name = normalize(app_name)
    if not app_name:
        return "Software name is missing."

    target = APP_ALIASES.get(app_name, app_name)
    try:
        if target.endswith(":"):
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            subprocess.Popen([target], shell=False)
        return f"Opening {app_name}."
    except Exception:
        try:
            subprocess.Popen(
                ["powershell", "-NoProfile", "-Command", f"Start-Process '{target}'"],
                shell=False,
            )
            return f"Opening {app_name}."
        except Exception as exc:
            return f"Could not open {app_name}: {exc}"


def geocode_city(city: str) -> tuple[float, float, str]:
    url = (
        "https://geocoding-api.open-meteo.com/v1/search?"
        f"name={parse.quote(city)}&count=1&language=en&format=json"
    )
    payload = fetch_json(url)
    results = payload.get("results") or []
    if not results:
        raise ValueError("City not found.")
    result = results[0]
    label = ", ".join(part for part in [result.get("name"), result.get("country")] if part)
    return float(result["latitude"]), float(result["longitude"]), label


def get_weather(city: str) -> dict:
    lat, lon, label = geocode_city(city)
    url = (
        "https://api.open-meteo.com/v1/forecast?"
        f"latitude={lat}&longitude={lon}"
        "&current=temperature_2m,wind_speed_10m,weather_code"
        "&daily=temperature_2m_max,temperature_2m_min"
        "&timezone=auto"
    )
    payload = fetch_json(url)
    current = payload.get("current", {})
    daily = payload.get("daily", {})
    return {
        "location": label,
        "temperature": current.get("temperature_2m"),
        "wind_speed": current.get("wind_speed_10m"),
        "weather_code": current.get("weather_code"),
        "today_max": daily.get("temperature_2m_max", [None])[0],
        "today_min": daily.get("temperature_2m_min", [None])[0],
    }


def get_trading_news(api_key: str) -> list[dict]:
    url = (
        "https://www.alphavantage.co/query?function=NEWS_SENTIMENT"
        f"&topics=financial_markets&sort=LATEST&limit=8&apikey={parse.quote(api_key)}"
    )
    payload = fetch_json(url)
    feed = payload.get("feed", [])
    items = []
    for item in feed[:6]:
        items.append(
            {
                "title": item.get("title"),
                "source": item.get("source"),
                "url": item.get("url"),
                "time_published": item.get("time_published"),
                "summary": item.get("summary", "")[:240],
            }
        )
    return items


def parse_google_news_rss(query: str) -> list[dict]:
    if query:
        url = (
            "https://news.google.com/rss/search?"
            f"q={parse.quote(query)}&hl=en-IN&gl=IN&ceid=IN:en"
        )
    else:
        url = "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en"

    xml_text = fetch_text(url)
    root = ET.fromstring(xml_text)
    items = []
    for item in root.findall(".//item")[:8]:
        items.append(
            {
                "title": item.findtext("title"),
                "link": item.findtext("link"),
                "pubDate": item.findtext("pubDate"),
            }
        )
    return items


def handle_command(command: str) -> dict:
    config = load_config()
    text = normalize(command)

    if not text:
        return {"reply": "I did not catch that.", "action": "none"}

    if text.startswith("remember "):
        content = command.strip()[9:]
        result = remember_fact(content)
        reply = f"I saved that in memory. {result['cloud_error']}" if result["cloud_error"] else "I saved that in memory."
        return {"reply": reply, "action": "remember", "data": result}

    if text.startswith("save my data "):
        content = command.strip()[13:]
        result = remember_fact(content)
        reply = f"Your data is saved. {result['cloud_error']}" if result["cloud_error"] else "Your data is saved."
        return {"reply": reply, "action": "remember", "data": result}

    if text.startswith("what do you remember") or text.startswith("show my data") or text.startswith("show memory"):
        items = search_memory("")
        if not items:
            return {"reply": "Your memory is empty right now.", "action": "memory_search", "data": []}
        return {"reply": f"I found {len(items)} memory items.", "action": "memory_search", "data": items}

    if text.startswith("find in memory "):
        query = command.strip()[15:]
        items = search_memory(query)
        reply = "I found matching memory." if items else "I could not find that in memory."
        return {"reply": reply, "action": "memory_search", "data": items}

    if text.startswith("sync memory"):
        ok, message = sync_memory_from_cloud()
        return {"reply": message, "action": "sync_memory", "data": {"ok": ok}}

    if text.startswith("weather in "):
        city = command.strip()[11:]
        weather = get_weather(city)
        reply = (
            f"{weather['location']} is {weather['temperature']}°C right now. "
            f"Today's range is {weather['today_min']}°C to {weather['today_max']}°C."
        )
        return {"reply": reply, "action": "weather", "data": weather}

    if text == "weather":
        weather = get_weather("New Delhi")
        reply = (
            f"{weather['location']} is {weather['temperature']}°C right now. "
            f"Today's range is {weather['today_min']}°C to {weather['today_max']}°C."
        )
        return {"reply": reply, "action": "weather", "data": weather}

    if "trading news" in text or "market news" in text or "stock news" in text:
        items = get_trading_news(config.get("alpha_vantage_api_key", "demo"))
        return {"reply": "Here is the latest trading news.", "action": "trading_news", "data": items}

    if text == "news" or text.startswith("news about "):
        query = command.strip()[11:] if text.startswith("news about ") else ""
        items = parse_google_news_rss(query)
        return {"reply": "Here are the latest headlines.", "action": "news", "data": items}

    if text.startswith("open website "):
        target = command.strip()[13:]
        return {"reply": open_website(target), "action": "open_website"}

    if text.startswith("open youtube "):
        query = command.strip()[13:]
        return {"reply": open_youtube(query), "action": "youtube"}

    if text.startswith("play youtube "):
        query = command.strip()[13:]
        return {"reply": open_youtube(query), "action": "youtube"}

    if text.startswith("play song "):
        query = command.strip()[10:]
        return {"reply": open_youtube(query), "action": "youtube"}

    if text.startswith("open app "):
        app_name = command.strip()[9:]
        return {"reply": open_software(app_name), "action": "open_app"}

    if text.startswith("open software "):
        app_name = command.strip()[14:]
        return {"reply": open_software(app_name), "action": "open_app"}

    if text.startswith("open "):
        target = command.strip()[5:]
        if "." in target or "website" in target.lower():
            return {"reply": open_website(target), "action": "open_website"}
        return {"reply": open_software(target), "action": "open_app"}
    
    if text.startswith("write code "):
        prompt = command.strip()[11:]
        code = generate_code_with_groq(prompt)
        return {"reply": "Here is your code.", "action": "code", "data": {"code": code}}

    if text.startswith("code for "):
        prompt = command.strip()[9:]
        code = generate_code_with_groq(prompt)
        return {"reply": "Here is your code.", "action": "code", "data": {"code": code}}


    return {
        "reply": (
            "Try commands like: weather in Mumbai, trading news, news, remember my passport number is 1234, "
            "open app calculator, open website github.com, or play youtube Arijit Singh songs."
        ),
        "action": "help",
    }
    


class SidhuHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        parsed = parse.urlparse(self.path)
        if parsed.path == "/":
            serve_file(self, "index.html")
            return
        if parsed.path.startswith("/static/"):
            serve_file(self, parsed.path.replace("/static/", "", 1))
            return
        if parsed.path == "/api/config":
            config = load_config()
            respond_json(self, {"assistant_name": config["assistant_name"], "hotword": config["hotword"]})
            return
        if parsed.path == "/api/memory":
            respond_json(self, load_memory())
            return
        self.send_error(404)

    def do_POST(self) -> None:
        content_length = int(self.headers.get("Content-Length", "0"))
        raw_body = self.rfile.read(content_length) if content_length else b"{}"
        try:
            body = json.loads(raw_body.decode("utf-8"))
        except Exception:
            respond_json(self, {"error": "Invalid JSON."}, 400)
            return

        if self.path == "/api/command":
            try:
                result = handle_command(body.get("command", ""))
                respond_json(self, result)
            except Exception as exc:
                respond_json(self, {"reply": f"Something went wrong: {exc}", "action": "error"}, 500)
            return

        if self.path == "/api/remember":
            text = body.get("text", "")
            if not text.strip():
                respond_json(self, {"error": "Text is required."}, 400)
                return
            result = remember_fact(text)
            respond_json(self, result)
            return

        if self.path == "/api/search-memory":
            respond_json(self, {"items": search_memory(body.get("query", ""))})
            return

        respond_json(self, {"error": "Not found."}, 404)

    def log_message(self, format: str, *args) -> None:
        return


def open_browser() -> None:
    webbrowser.open(f"http://{HOST}:{PORT}")


def main() -> None:
    ensure_files()
    server = ThreadingHTTPServer((HOST, PORT), SidhuHandler)
    threading.Timer(1.2, open_browser).start()
    print(f"Sidhu AI Assistant is running at http://{HOST}:{PORT}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
