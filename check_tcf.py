import hashlib
import json
import os
import requests
from bs4 import BeautifulSoup

SITES = {
    "Calgary": "https://www.afcalgary.ca/exams/tcf/tcf-registrations-open-1612-turtle/",
    "Edmonton": "https://www.afedmonton.com/en/exams/tcf/",
}
STATE_FILE = "state.json"
NTFY_TOPIC = os.environ["NTFY_TOPIC"]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


def get_page_snapshot(url):
    resp = requests.get(url, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    main = soup.find("main") or soup.body
    text = " ".join(main.get_text(separator=" ", strip=True).split())

    links = sorted(
        {
            f"{a.get_text(strip=True)} -> {a['href']}"
            for a in main.find_all("a", href=True)
            if any(
                k in a["href"].lower() or k in a.get_text(strip=True).lower()
                for k in ("afcalgary.ca", "afedmonton.com", "registration", "register", "tcf")
            )
        }
    )

    snapshot_str = text + "\n" + "\n".join(links)
    snapshot_hash = hashlib.sha256(snapshot_str.encode("utf-8")).hexdigest()
    return snapshot_hash, links


def send_alert(title, message, click_url, priority="urgent"):
    requests.post(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers={
            "Title": title,
            "Priority": priority,
            "Tags": "rotating_light,calendar",
            "Click": click_url,
        },
        timeout=15,
    )


def main():
    state = {}
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE, "r", encoding="utf-8") as f:
            loaded = json.load(f)
            # Upgrade old single-site state.json automatically
            state = {"Calgary": loaded} if "hash" in loaded else loaded

    state_changed = False

    for city, url in SITES.items():
        try:
            current_hash, current_links = get_page_snapshot(url)
        except Exception as e:
            print(f"[{city}] Error fetching page: {e}")
            continue

        if city not in state:
            state[city] = {"hash": current_hash, "links": current_links}
            state_changed = True
            send_alert(
                f"TCF {city} Monitor Active",
                f"Now watching Alliance Française {city} every 5 minutes.",
                click_url=url,
                priority="default",
            )
            print(f"[{city}] Baseline initialized.")
        elif current_hash != state[city].get("hash"):
            new_links = sorted(set(current_links) - set(state[city].get("links", [])))
            detail = (
                "New links detected:\n" + "\n".join(new_links)
                if new_links
                else "Page content changed (a session status or date may have updated)."
            )
            send_alert(
                f"TCF {city} Spot Update!",
                f"{detail}\n\nOpen now: {url}",
                click_url=url,
            )
            state[city] = {"hash": current_hash, "links": current_links}
            state_changed = True
            print(f"[{city}] Change detected and alert sent.")
        else:
            print(f"[{city}] No change.")

    if state_changed:
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2)


if __name__ == "__main__":
    main()
