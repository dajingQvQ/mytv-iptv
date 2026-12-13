#!/usr/bin/env python3
"""Merge several M3U subscription playlists into one deduplicated file.

Usage:
    python3 merge_iptv.py <output.m3u> [source1 ...]

With no sources, the five default subscription URLs below are fetched
fresh, so re-running the script refreshes the merged file. Sources may
be local files or http(s) URLs, given in *channel order* priority
(first source decides the channel ordering). Line priority inside a
channel is handled separately in SOURCE_LINE_PRIORITY below, keyed by
a substring of the filename/URL.
"""
import re
import sys
import urllib.request
from collections import OrderedDict

DEFAULT_SOURCES = [
    "https://cdn.jsdelivr.net/gh/lilei6900s/iptv@main/iptv.m3u",
    "https://gcore.jsdelivr.net/gh/amygoTV/MyTV@master/TVLives_v2.m3u",
    "https://live.zbds.top/tv/iptv4.m3u",
    "https://live.fanmingming.cn/tv/m3u/ipv6.m3u",
    "https://iptv-org.github.io/iptv/countries/cn.m3u",
]

# Lower = preferred line. amygo lines are individually playability-tested,
# lilei is curated/deduplicated, zbds is a grab-bag, fanmingming is IPv6-only,
# iptv-org is the fallback.
SOURCE_LINE_PRIORITY = [
    ("TVLives", 0),
    ("lilei", 1),
    ("iptv4", 2),
    ("ipv6", 3),
    ("cn", 4),
]

EPG_URLS = (
    "https://cdn.jsdelivr.net/gh/lilei6900s/iptv@main/epg/epg.xml,"
    "https://live.fanmingming.cn/e.xml"
)

JUNK_NAMES = {"支持作者", "更新时间"}
GROUP_MAP = {
    "央视频道": "央视",
    "央视台": "央视",
    "卫视频道": "卫视",
    "卫视台": "卫视",
    "电影频道": "电影轮播",
    "影视轮播": "电影轮播",
    "地方频道": "地方台",
    "浙江频道": "地方台",
    "内蒙频道": "地方台",
    "儿童频道": "少儿动漫",
}
GROUP_ORDER = [
    "央视", "卫视", "港澳台", "地方台", "体育频道", "少儿动漫",
    "纪录频道", "音乐频道", "电影轮播", "日本", "韩国", "新加坡",
    "泰国", "越南", "菲律宾", "老挝", "其他", "iptv-org备用",
]

ATTR_RE = re.compile(r'([\w-]+)="([^"]*)"')
CCTV_RE = re.compile(
    r"^CCTV[- ]?(\d{1,2})(\+)?(?:综合|财经|综艺|中文国际|体育赛事|体育|电影|"
    r"国防军事|电视剧|纪录|科教|戏曲|社会与法|新闻|少儿|音乐|奥林匹克|农业农村)?$",
    re.IGNORECASE,
)
CETV_RE = re.compile(r"^CETV[- ]?(\d)$", re.IGNORECASE)


def line_priority(path):
    for key, prio in SOURCE_LINE_PRIORITY:
        if key in path:
            return prio
    return 5


def normalize_name(name):
    name = name.strip().strip(",")
    name = re.sub(r"\s+", " ", name)
    m = CCTV_RE.match(name.replace(" ", ""))
    if m:
        return f"CCTV-{m.group(1)}{m.group(2) or ''}"
    m = CETV_RE.match(name.replace(" ", ""))
    if m:
        return f"CETV-{m.group(1)}"
    # CCTV13 / CCTV17 style without dash, possibly with suffix text
    m = re.match(r"^CCTV(\d{1,2})(\+)?$", name, re.IGNORECASE)
    if m:
        return f"CCTV-{m.group(1)}{m.group(2) or ''}"
    if re.match(r"^CCTV[- ]?4K", name, re.IGNORECASE):
        return "CCTV-4K"
    if name in ("海峡卫视", "福建海峡卫视"):
        return "福建海峡卫视"
    return name


def map_group(group, name, source_path):
    if "cn.m3u" in source_path or source_path.endswith("/cn"):
        return "iptv-org备用"
    if re.match(r"^(CCTV|CETV|CGTN)", name, re.IGNORECASE):
        return "央视"
    if name.startswith("凤凰") or name in ("人间卫视", "澳门莲花卫视"):
        return "港澳台"
    if name.endswith("卫视"):
        return "卫视"
    group = GROUP_MAP.get((group or "").strip(), (group or "").strip())
    return group or "其他"


def read_source(path):
    if path.startswith("http://") or path.startswith("https://"):
        req = urllib.request.Request(path, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=30) as resp:
            text = resp.read().decode("utf-8", errors="ignore")
    else:
        with open(path, encoding="utf-8", errors="ignore") as f:
            text = f.read()
    return [ln.strip() for ln in text.splitlines()]


def parse(path):
    """Yield (name, group, tvg_id, logo, [(url, [vlcopt...]), ...])."""
    lines = read_source(path)
    entries = []
    cur = None
    pending_opts = []
    for ln in lines:
        if ln.startswith("#EXTINF"):
            if cur:
                entries.append(cur)
            attrs = dict(ATTR_RE.findall(ln))
            name = ln.rsplit(",", 1)[-1].strip() if "," in ln else ""
            cur = {
                "name": name,
                "group": attrs.get("group-title", ""),
                "tvg_id": attrs.get("tvg-id", ""),
                "logo": attrs.get("tvg-logo", ""),
                "urls": [],
            }
            pending_opts = []
        elif ln.startswith("#EXTVLCOPT"):
            pending_opts.append(ln)
        elif ln.startswith("#") or not ln:
            continue
        elif cur is not None:
            # amygo joins several URLs with ", "; some playlists use "#http"
            parts = re.split(r",\s*(?=https?://)|#(?=https?://)", ln)
            for part in parts:
                part = part.strip().rstrip(",")
                if part.startswith("http"):
                    cur["urls"].append((part, list(pending_opts)))
            pending_opts = []
    if cur:
        entries.append(cur)
    return entries


def is_ipv6(url):
    return "://[" in url


def main():
    out_path = sys.argv[1]
    source_paths = sys.argv[2:] or DEFAULT_SOURCES
    channels = OrderedDict()  # (group, name) -> dict
    seen_urls_global = {}  # url -> (group, name) first owner
    stats = {"in_entries": 0, "in_urls": 0, "junk": 0, "mp4": 0,
             "dup_url": 0, "cross_channel_dup": 0, "capped": 0}

    ok_sources = 0
    for path in source_paths:
        prio = line_priority(path)
        try:
            entries = parse(path)
        except Exception as exc:  # one dead source must not kill the merge
            print(f"warning: skipping {path}: {exc}", file=sys.stderr)
            continue
        ok_sources += 1
        for e in entries:
            stats["in_entries"] += 1
            name = normalize_name(e["name"])
            if not name or name in JUNK_NAMES or "广告" in name:
                stats["junk"] += 1
                continue
            group = map_group(e["group"], name, path)
            key = (group, name)
            ch = channels.setdefault(key, {
                "name": name, "group": group, "tvg_id": "", "logo": "",
                "lines": [], "url_set": set(),
            })
            if not ch["tvg_id"] and e["tvg_id"]:
                ch["tvg_id"] = e["tvg_id"]
            if not ch["logo"] and e["logo"]:
                ch["logo"] = e["logo"]
            for url, opts in e["urls"]:
                stats["in_urls"] += 1
                if url.split("?")[0].lower().endswith(".mp4"):
                    stats["mp4"] += 1
                    continue
                if url in ch["url_set"]:
                    stats["dup_url"] += 1
                    continue
                owner = seen_urls_global.get(url)
                if owner is not None and owner != key:
                    stats["cross_channel_dup"] += 1
                    continue
                seen_urls_global[url] = key
                ch["url_set"].add(url)
                ch["lines"].append((prio, is_ipv6(url), url, opts))

    if ok_sources == 0:
        sys.exit("error: every source failed, keeping the old file")

    # Sort channels: group order first, keep first-appearance order inside.
    def group_rank(g):
        return GROUP_ORDER.index(g) if g in GROUP_ORDER else len(GROUP_ORDER) - 1

    ordered = sorted(channels.values(), key=lambda c: group_rank(c["group"]))

    out_lines = [f'#EXTM3U x-tvg-url="{EPG_URLS}"']
    kept_channels = 0
    kept_lines = 0
    group_counts = {}
    for ch in ordered:
        if not ch["lines"]:
            continue
        # Preferred sources first; IPv4 before IPv6 within a source.
        lines = sorted(ch["lines"], key=lambda x: (x[0], x[1]))
        cap = 6 if ch["group"] in ("央视", "卫视") else 4
        # Reserve one slot for an IPv6 line when one exists, so the
        # IPv6 source is not crowded out by IPv4 lines; at most 2 IPv6.
        has_v6 = any(item[1] for item in lines)
        v4_cap = cap - 1 if has_v6 else cap
        picked, v4, v6 = [], 0, 0
        for item in lines:
            if item[1]:
                if v6 >= 2 or len(picked) >= cap:
                    stats["capped"] += 1
                    continue
                v6 += 1
            else:
                if v4 >= v4_cap:
                    stats["capped"] += 1
                    continue
                v4 += 1
            picked.append(item)
        # If no IPv6 line was actually picked, top up with IPv4 lines.
        if v6 == 0 and len(picked) < cap:
            for item in lines:
                if not item[1] and item not in picked:
                    picked.append(item)
                    if len(picked) >= cap:
                        break
        if not picked:
            continue
        kept_channels += 1
        group_counts[ch["group"]] = group_counts.get(ch["group"], 0) + 1
        tvg_id = ch["tvg_id"] or ch["name"]
        for _, _, url, opts in picked:
            kept_lines += 1
            out_lines.append(
                f'#EXTINF:-1 tvg-id="{tvg_id}" tvg-name="{ch["name"]}" '
                f'tvg-logo="{ch["logo"]}" group-title="{ch["group"]}",{ch["name"]}'
            )
            out_lines.extend(opts)
            out_lines.append(url)

    with open(out_path, "w", encoding="utf-8") as f:
        f.write("\n".join(out_lines) + "\n")

    print(f"sources: {source_paths}")
    print(f"input entries={stats['in_entries']} urls={stats['in_urls']}")
    print(f"filtered: junk={stats['junk']} mp4={stats['mp4']} "
          f"dup_url={stats['dup_url']} cross_channel_dup={stats['cross_channel_dup']} "
          f"capped={stats['capped']}")
    print(f"output channels={kept_channels} lines={kept_lines}")
    print(f"groups: {group_counts}")


if __name__ == "__main__":
    main()
