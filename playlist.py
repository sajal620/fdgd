import re
import sys
import time
import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

# stream number : channel name
CHANNELS = {
    80: "ATN Bangla HD",
}

PAGE = "http://redforce.live/player.php?stream={}"
HEADERS = {"User-Agent": "Mozilla/5.0"}

PATTERN = re.compile(r'https?://[^\s"\'<>]+\.m3u8[^\s"\'<>]*')
TOKEN_TAIL = re.compile(r'-(\d{9,11})-(\d{9,11})$')

# token expire হওয়ার আগে কমপক্ষে এত সেকেন্ড থাকতে হবে, নাহলে warn
MIN_TTL_SECONDS = 300


def make_session():
    session = requests.Session()
    session.headers.update(HEADERS)
    retry = Retry(
        total=3,
        connect=3,
        read=3,
        backoff_factor=1,
        status_forcelist=[500, 502, 503, 504],
        allowed_methods=["GET"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("http://", adapter)
    session.mount("https://", adapter)
    return session


def token_ttl(url):
    """URL-এর শেষে '-start-end' timestamp থাকলে expire পর্যন্ত কত সেকেন্ড বাকি তা দেয়।"""
    match = TOKEN_TAIL.search(url)
    if not match:
        return None
    end = int(match.group(2))
    return end - int(time.time())


def get_link(session, number):
    response = session.get(PAGE.format(number), timeout=20)
    response.raise_for_status()
    html = response.text.replace("\\/", "/")
    matches = PATTERN.findall(html)
    if not matches:
        return None
    # প্রথম match নেওয়া হয়; দরকার হলে এখানে আরও specific logic বসান
    return matches[0].replace("&amp;", "&")


def main():
    session = make_session()
    lines = ["#EXTM3U"]
    ok_count = 0

    for number, name in CHANNELS.items():
        try:
            link = get_link(session, number)
        except requests.RequestException as error:
            print(f"ERROR {name}: {type(error).__name__}: {error}")
            continue

        if not link:
            print(f"NOT FOUND {name}")
            continue

        ttl = token_ttl(link)
        if ttl is not None:
            if ttl <= 0:
                print(f"WARN {name}: token already expired ({ttl}s) — link skipped")
                continue
            if ttl < MIN_TTL_SECONDS:
                print(f"WARN {name}: token expires soon ({ttl}s)")

        lines += [f"#EXTINF:-1,{name}", link]
        ok_count += 1
        print(f"OK {name}" + (f" (ttl={ttl}s)" if ttl is not None else ""))

    if ok_count == 0:
        print("No valid links found. Old playlist kept.")
        sys.exit(1)

    with open("playlist.m3u", "w", encoding="utf-8") as file:
        file.write("\n".join(lines) + "\n")

    print(f"Wrote playlist.m3u with {ok_count} channel(s).")


if __name__ == "__main__":
    main()
