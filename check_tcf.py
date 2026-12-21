import hashlib
import json
import os
import requests
from bs4 import BeautifulSoup

URL = "https://www.afcalgary.ca/exams/tcf/tcf-registrations-open-1612-turtle/"
STATE_FILE = "state.json"
NTFY_TOPIC = os.environ["NTFY_TOPIC"]

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
}


def get_page_snapshot():
    resp = requests.get(URL, headers=HEADERS, timeout=20)
    resp.raise_for_status()
    soup = BeautifulSoup(resp.text, "html.parser")

    main = soup.find("main") or soup.body
    text = " ".join(main.get_text(separator=" ", strip=True).split())

    links = sorted(
        {
            f"{a.get_text(strip=True)} -> {a['href']}"
            for a in main.find_all("a", href=True)
            if "afcalgary.ca" in a["href"] or "registration" in a.get_text(strip=True).lower()
        }
    )

    snapshot_str = text + "\n" + "\n".join(links)
    snapshot_hash = hashlib.sha256(snapshot_str.encode("utf-8")).hexdigest()
    return snapshot_hash, links


def send_alert(title, message, priority="urgent"):
    requests.post(
        f"https://ntfy.sh/{NTFY_TOPIC}",
        data=message.encode("utf-8"),
        headers={
            "Title": title,
            "Priority": priority,
            "Tags": "rotating_light,calendar",
            "Click": URL,
        },
        timeout=15,
    )


def main():
    current_hash, current_links = get_page_snapshot()

    if not os.path.exists(STATE_FILE):
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"hash": current_hash, "links": current_links}, f, indent=2)
        send_alert(
            "TCF Cloud Monitor Active",
            f"Baseline saved ({len(current_links)} links tracked). Checking every 5 minutes.",
            priority="default",
        )
        print("Baseline initialized.")
        return

    with open(STATE_FILE, "r", encoding="utf-8") as f:
        old_state = json.load(f)

    if current_hash != old_state.get("hash"):
        new_links = sorted(set(current_links) - set(old_state.get("links", [])))
        detail = (
            "New links detected:\n" + "\n".join(new_links)
            if new_links
            else "Page content changed (a session status or date may have updated)."
        )
        send_alert("TCF Calgary Spot Update!", f"{detail}\n\nOpen now: {URL}")
        with open(STATE_FILE, "w", encoding="utf-8") as f:
            json.dump({"hash": current_hash, "links": current_links}, f, indent=2)
        print("Change detected and alert sent.")
    else:
        print("No change.")


if __name__ == "__main__":
    main()
