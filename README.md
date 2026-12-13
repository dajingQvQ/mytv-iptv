# mytv-iptv

Merged IPTV subscription playlist for [mytv-android](https://github.com/mytv-android/mytv-android),
rebuilt daily by GitHub Actions from five public sources:

- lilei6900s/iptv (all channels, deduplicated)
- amygoTV/MyTV TVLives_v2 (CCTV / satellite / HK-Macau-Taiwan, playability-tested lines)
- vbskycn iptv4 (IPv4 grab-bag)
- fanmingming ipv6 (IPv6 lines)
- iptv-org cn (fallback, kept in its own group)

Same-name channels are merged into one channel with multiple backup lines
(tested lines first, IPv6 last). Duplicate URLs, ad/placeholder entries and
`.mp4` entries are removed. EPG is embedded in the playlist header.

## Subscription URL

```
https://gcore.jsdelivr.net/gh/dajingQvQ/mytv-iptv@main/iptv.m3u
```

Backup CDN:

```
https://cdn.jsdelivr.net/gh/dajingQvQ/mytv-iptv@main/iptv.m3u
```

## Regenerate locally

```
python3 merge_iptv.py iptv.m3u
```
