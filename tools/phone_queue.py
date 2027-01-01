#!/usr/bin/env python3
"""
Hands the next days' videos to the posting phone (instead of Buffer) and writes phone-queue.json, which the phone
reads to know what to post and when.

Since 2026-12-29 a spare Android phone posts the daily video itself, through the Instagram, TikTok and YouTube
apps (the tooling lives on the Mac in ~/.GitHub.nosync/vinylduel-phone-helper). Every hour it fetches
phone-queue.json from this repo and sets a timer for each job. A post handed to it gets "scheduled": true (so
rotation.py keeps its time, as it does for posts in Buffer) and "poster": "phone". Posts already in Buffer
("bufferId") stay with Buffer; a video can be split (for example YouTube on the phone, Instagram and TikTok in
Buffer), and then the phone posts only its own apps.

A photo post (TikTok slideshow) is handed over by hand: its backlog item gets "scheduled": true, "poster": "phone"
and image assets; its job then has "images" (instead of "video_url"), and tiktok.title / tiktok.sound from the
item's metadata.tiktok (the song is picked from TikTok's Favorites on the phone, where it was put by hand).

Usage (repo root, after tools/rotation.py):  python3 tools/phone_queue.py [--days 10]
Running it twice changes nothing more.
"""
import argparse, datetime as dt, json

PLATFORM = {"6adb5ec6778b240e2f9d4ea5": "instagram", "6adb5f07778b240e2f9d51b0": "tiktok",
            "6adb5f1d778b240e2f9d52af": "youtube"}
ORDER = ["youtube", "instagram", "tiktok"]          # the order the phone posts in
KEEP_PAST = dt.timedelta(days=2)                     # recent jobs stay listed (the phone skips what it posted)


def base_of(iid):
    for p in ("yt-reel-", "yt-ttv-", "yt-"):
        if iid.startswith(p): return iid[len(p):]
    return iid


def video_url(post):
    for a in post.get("assets", []):
        u = (a.get("video") or {}).get("url")
        if u: return u
    return None


def image_urls(post):
    return [u for a in post.get("assets", []) for u in [(a.get("image") or {}).get("url")] if u]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=10, help="hand over posts due within this many days")
    args = ap.parse_args()
    now = dt.datetime.now(dt.timezone.utc)
    b = json.load(open("backlog.json")); pk = json.load(open("pack.json"))

    handed = []
    for i in b["items"]:
        p = i["post"]
        if i.get("paused") or i.get("scheduled") or p.get("schedulingType") != "automatic": continue
        due = dt.datetime.fromisoformat(p["dueAt"])
        if now < due <= now + dt.timedelta(days=args.days):      # overdue ones get a new day from rotation.py
            i["scheduled"], i["poster"] = True, "phone"
            handed.append(i["id"])

    hooks = {p["id"]: p.get("hook") or p.get("ytTitle") for p in pk.get("posts", [])}
    jobs, problems = {}, []
    for i in b["items"]:
        if i.get("poster") != "phone" or i.get("paused"): continue
        p = i["post"]
        if dt.datetime.fromisoformat(p["dueAt"]) < now - KEEP_PAST: continue
        base, plat = base_of(i["id"]), PLATFORM.get(p["channelId"])
        if not plat: problems.append(f"{i['id']}: unknown channel"); continue
        j = jobs.setdefault(base, {"id": base, "label": hooks.get(base) or base, "due": p["dueAt"],
                                   "video_url": video_url(p), "platforms": []})
        if dt.datetime.fromisoformat(j["due"]) != dt.datetime.fromisoformat(p["dueAt"]):
            problems.append(f"{base}: the apps have different times ({j['due']} / {p['dueAt']})")
        if video_url(p) != j.get("video_url"):
            problems.append(f"{base}: the apps use different video files")
        if image_urls(p):                                        # a photo post (slideshow): the phone shares the pictures
            j["images"] = image_urls(p)
            if not j.get("video_url"): j.pop("video_url", None)
        j["platforms"].append(plat)
        if plat == "youtube":
            title = ((p.get("metadata") or {}).get("youtube") or {}).get("title")
            if not title: problems.append(f"{i['id']}: no YouTube title")
            j["youtube"] = {"title": title or j["label"], "description": p["text"]}
        else:
            j[plat] = {"caption": p["text"]}
            tt = (p.get("metadata") or {}).get("tiktok") or {}
            if plat == "tiktok" and j.get("images"):
                # photo post: TikTok's title field, and the song to pick from TikTok's Favorites (put there by hand)
                if tt.get("title"):
                    j[plat]["title"] = tt["title"]
                    if j["label"] == j["id"]: j["label"] = tt["title"]
                if tt.get("sound"): j[plat]["sound"] = tt["sound"]
    for j in jobs.values():
        j["platforms"].sort(key=ORDER.index)
        if j["label"] == j["id"] and "youtube" in j: j["label"] = j["youtube"]["title"]

    queue = {"about": "What the posting phone posts, and when (written by tools/phone_queue.py; read by the "
                      "phone every hour). due = Israel time. Each job lists only the apps the phone posts.",
             "generated": now.isoformat(timespec="seconds"),
             "jobs": sorted(jobs.values(), key=lambda j: dt.datetime.fromisoformat(j["due"]))}
    json.dump(queue, open("phone-queue.json", "w"), indent=1, ensure_ascii=False)
    json.dump(b, open("backlog.json", "w"), indent=1, ensure_ascii=False)

    print(f"handed to the phone: {len(handed)} posts; phone queue: {len(queue['jobs'])} videos")
    for j in queue["jobs"]:
        print(f"  {j['due']}  {', '.join(j['platforms']):27}  {j['id']}")
    for line in problems: print("PROBLEM:", line)


if __name__ == "__main__":
    main()
