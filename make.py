"""Builds the app store list of this server.

    python make.py            build the store list and one app for every file in "packs"
    python make.py --update   also fetch the newest versions of the ready-made apps

packs/NAME.txt     one app per file.  First line: "# Name shown in the store".  Then one channel, film or station per line:
                   <group><name><address>
my-apps/NAME.zip   finished apps of your own (a zip with applet.json and the .o file)
apps.json          which ready-made apps to show, in this order
icons/ID.bmp       picture of a store app; without it a ready-made app shows its original picture
wifi.txt           channels inside the satellite list that play over Wi-Fi: the first line plays ch/1.m3u8, the second ch/2.m3u8 and so on
channels.db        satellite channel list for "Online Channel List" in the Updates menu
"""
import hashlib, io, json, os, re, struct, sys, urllib.parse, urllib.request, zipfile
os.chdir(os.path.dirname(os.path.abspath(__file__)))
SERVER = "http://hassanfiras.me/tv"
STORE = "https://www.stbware.com:5576"
DIR = "applets/V1.0.0/csky-ecos"
CODE = bytes.fromhex(
    "7024009f01651005021203600465097f0a770a760697b7620097097710970212097f02600165101c008f7020cf000260cf000000a85a13"
    "9000000000ecc74290000000007cda0090")
OPEN, CLOSE, URL_AT, NAME_AT = 0, 46, 56, 64


def elf(name, url):
    """A small loadable program for the receiver: its code, then the web address and the name as text."""
    text = bytearray(CODE)
    where = {}
    for key, s in (("url", url), ("name", name)):
        where[key] = len(text)
        text += s.encode("utf-8") + b"\0"
        text += b"\0" * (-len(text) % 4)
    names = [b"", b"app_open", b"app_close"]
    strtab = b"\0" + b"app_open\0" + b"app_close\0"
    sym = struct.pack("<IIIBBH", 0, 0, 0, 0, 0, 0) + struct.pack("<IIIBBH", 0, 0, 0, 3, 0, 1)
    sym += struct.pack("<IIIBBH", 1, OPEN, 0, 0x12, 0, 1) + struct.pack("<IIIBBH", 10, CLOSE, 0, 0x12, 0, 1)
    rela = struct.pack("<IIi", URL_AT, 1 << 8 | 1, where["url"]) + struct.pack("<IIi", NAME_AT, 1 << 8 | 1, where["name"])
    parts = [(b"", 0, 0, b"", 0, 0, 0, 0), (b".text", 1, 6, bytes(text), 0, 0, 4, 0), (b".rela.text", 4, 0, rela, 3, 1, 4, 12),
             (b".symtab", 2, 0, sym, 4, 2, 4, 16), (b".strtab", 3, 0, strtab, 0, 0, 1, 0)]
    shstr = b"\0"
    at = []
    for p in parts[1:] + [(b".shstrtab",)]:
        at.append(len(shstr))
        shstr += p[0] + b"\0"
    parts.append((b".shstrtab", 3, 0, shstr, 0, 0, 1, 0))
    body = b""
    heads = b""
    for i, (n, kind, flags, data, link, info, align, size) in enumerate(parts):
        body += b"\0" * (-len(body) % 4)
        heads += struct.pack("<10I", at[i - 1] if i else 0, kind, flags, 0, 52 + len(body) if i else 0, len(data), link, info, align, size)
        body += data
    body += b"\0" * (-len(body) % 4)
    head = b"\x7fELF\x01\x01\x01" + b"\0" * 9 + struct.pack("<HHIIIIIHHHHHH", 1, 39, 1, 0, 0, 52 + len(body), 0x10000001, 52, 0, 0, 40, len(parts), len(parts) - 1)
    return head + body + heads


def pack(files):
    """A zip that comes out the same every time, so nothing changes on the server when nothing changed here."""
    f = io.BytesIO()
    with zipfile.ZipFile(f, "w", zipfile.ZIP_DEFLATED) as z:
        for n, b in files:
            z.writestr(zipfile.ZipInfo(n, (2027, 1, 1, 0, 0, 0)), b, zipfile.ZIP_DEFLATED)
    return f.getvalue()


def check(path):
    """Name and number of entries of a list; stops with a clear message when a line is wrong."""
    t = open(path, encoding="utf-8-sig").read()
    name = re.match(r"#\s*([^\n]+)", t)
    if not name:
        sys.exit(f"{path}: the first line must be  # Name shown in the store")
    n = 0
    for i, line in enumerate(t.splitlines(), 1):
        if not line.strip() or line.startswith("#"):
            if ">" in line:
                sys.exit(f"{path}, line {i}: a note must not contain the sign >")
            continue
        m = re.fullmatch(r"<([^<>]{2,})><([^<>]{2,})><(\w+://[^<>\s]+)>\s*", line)
        if not m:
            sys.exit(f"{path}, line {i}: must look like  <group><name><address>  (group and name at least 2 letters)")
        n += 1
    return name[1].strip(), n


def one_quality(text, base, height=720):
    """A short playlist with the best picture up to "height" lines and its sound, so the receiver starts faster."""
    if "#EXTM3U" not in text:
        raise ValueError("not a playlist")
    lines = text.splitlines()
    best = None
    for i, line in enumerate(lines):
        if line.startswith("#EXT-X-STREAM-INF:"):
            size = re.search(r"RESOLUTION=\d+x(\d+)", line)
            rate = int(re.search(r"(?<!-)BANDWIDTH=(\d+)", line)[1])
            h = int(size[1]) if size else 0
            rank = (h <= height, h if h <= height else -h, rate)
            address = next(x for x in lines[i + 1:] if x.strip() and not x.startswith("#"))
            if best is None or rank > best[0]:
                best = rank, line, urllib.parse.urljoin(base, address.strip())
    if not best:
        return f"#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=2000000\n{base}\n"
    out = ["#EXTM3U", "#EXT-X-VERSION:3"]
    group = re.search(r'AUDIO="([^"]*)"', best[1])
    for line in lines:
        if group and line.startswith("#EXT-X-MEDIA:") and "TYPE=AUDIO" in line and f'GROUP-ID="{group[1]}"' in line:
            out.append(re.sub(r'URI="([^"]*)"', lambda m: f'URI="{urllib.parse.urljoin(base, m[1])}"', line))
    return "\n".join(out + [best[1], best[2]]) + "\n"


def wifi():
    check("wifi.txt")
    entries = re.findall(r"^<[^<>]+><([^<>]+)><([^<>]+)>", open("wifi.txt", encoding="utf-8-sig").read(), re.M)
    if len(entries) > 9:
        sys.exit("wifi.txt: at most 9 channels")
    os.makedirs("ch", exist_ok=True)
    for i, (name, url) in enumerate(entries, 1):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=20) as r:
                text = one_quality(r.read().decode("utf-8"), r.url)
            open(f"ch/{i}.m3u8", "w", encoding="utf-8", newline="\n").write(text)
            print(f"wi-fi channel {i}: {name}")
        except (OSError, ValueError) as e:
            if not os.path.exists(f"ch/{i}.m3u8"):
                sys.exit(f"wifi.txt: {name} cannot be reached: {e}")
            print(f"wi-fi channel {i}: {name} cannot be reached now, the old file stays")


def main():
    apps = json.load(open("apps.json", encoding="utf-8"))
    if "--update" in sys.argv:
        new = json.load(urllib.request.urlopen(urllib.request.Request(f"{STORE}/{DIR}/applet_list.json", headers={"User-Agent": "APPLETS1.0"}), timeout=30))
        new = {a["id"]: a for a in new}
        apps = [new.get(a["id"], a) for a in apps]
        json.dump(apps, open("apps.json", "w", encoding="utf-8"), indent=1)
    full = lambda u: u if u.startswith("http") else f"{STORE}/{u}"
    ready = [dict(a, url=full(a["url"]), icon=f"{SERVER}/icons/{a['id']}.bmp" if os.path.exists(f"icons/{a['id']}.bmp") else full(a["icon"])) for a in apps]
    os.makedirs(DIR, exist_ok=True)
    mine = []
    keep = {"applet_list.json"}

    def add(app, name, version, data, icon):
        f = f"{app}_{version}.zip"
        keep.add(f)
        if not os.path.exists(f"{DIR}/{f}") or open(f"{DIR}/{f}", "rb").read() != data:
            open(f"{DIR}/{f}", "wb").write(data)
        icon = icon if os.path.exists(f"icons/{icon}.bmp") else "pack"
        mine.append({"id": app, "name": name, "url": f"{SERVER}/{DIR}/{f}", "md5": hashlib.md5(data).hexdigest(), "icon": f"{SERVER}/icons/{icon}.bmp", "version": version})

    for f in sorted(os.listdir("packs")) if os.path.isdir("packs") else []:
        if not f.endswith(".txt"):
            continue
        if not re.fullmatch(r"[a-z0-9-]+\.txt", f):
            sys.exit(f"packs/{f}: use only small English letters, numbers and - in the file name")
        app = "my-" + f[:-4]                    # the receiver always shows apps whose id starts with my-
        name, n = check(f"packs/{f}")
        info = {"id": app, "file": app + ".o", "category": "video", "need_templet": True, "version": "1.0.0", "title": name, "icon": "", "description": f"{n} entries", "entry_func": "app_open", "exit_func": "app_close"}
        add(app, name, "1.0.0", pack([("applet.json", json.dumps(info, indent=1, ensure_ascii=False).encode()), (app + ".o", elf(name, f"{SERVER}/packs/{f}"))]), f[:-4])
        print(f"pack  {name}: {n} entries")
    for f in sorted(os.listdir("my-apps")) if os.path.isdir("my-apps") else []:
        if f.endswith(".zip"):
            data = open(f"my-apps/{f}", "rb").read()
            info = json.loads(zipfile.ZipFile(io.BytesIO(data)).read("applet.json"))
            if not info["id"].startswith("my-"):
                sys.exit(f"my-apps/{f}: the id in applet.json must start with my-")
            add(info["id"], info["title"], info["version"], data, info["id"][3:])
            print(f"app   {info['title']} {info['version']}")
    if os.path.exists("wifi.txt"):
        wifi()
    if os.path.exists("channels.db"):
        db = open("channels.db", "rb").read()
        if db[:4] != b"Sg8K" or db[-4:] != b"Eg8K":
            sys.exit("channels.db is not a channel list of this receiver")
        os.makedirs("update", exist_ok=True)
        key = b"3wRoT8N7zpQM9CZU"
        open("update/channels.bin", "wb").write(bytes(c ^ key[i % 16] for i, c in enumerate(db + bytes(16))))
        n = struct.unpack_from("<I", db, 12)[0]
        open("update/iqbgch_ar.xml", "w", encoding="utf-8", newline="\n").write(f'<?xml version="1.0"  encoding="utf-8"?>\n<upgrade>\n<version>Satellite channel list</version>\n<url>{SERVER}/update/channels.bin</url>\n<log>{n} channels</log>\n</upgrade>\n')
        print(f"satellite channel list: {n} channels")
    ids = [a["id"] for a in ready + mine]
    twice = {i for i in ids if ids.count(i) > 1}
    if twice:
        sys.exit(f"two apps have the same name: {', '.join(sorted(twice))}")
    json.dump(ready + mine, open(f"{DIR}/applet_list.json", "w", encoding="utf-8", newline="\n"), indent=1, ensure_ascii=False)
    for f in os.listdir(DIR):
        if f not in keep:
            os.remove(f"{DIR}/{f}")
    for f in sorted(os.listdir(".")):
        if f.endswith(".txt"):
            print(f"list  {f}: {check(f)[1]} entries")
    print(f"store: {len(ready)} ready-made apps, {len(mine)} of your own")


main()
