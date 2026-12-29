"""Control the e-ink photo frame from the command line.

  framectl.py status                 what's showing, battery, next change, settings
  framectl.py list                   photos in rotation, newest first
  framectl.py show <photo|latest|random>   queue a photo; appears at the frame's next check-in
  framectl.py next                   queue a random photo
  framectl.py delete <photo|latest>  remove a photo from the library
  framectl.py interval <minutes>     how often the photo changes
  framectl.py quiet <HH:MM> <HH:MM>  no changes between these times
  framectl.py pause | resume         stop/start automatic rotation
  framectl.py clear                  whiten the panel at the next check-in and pause (before storing the frame)
  framectl.py preview <photo>        print the path of a PNG showing how it will look on the panel

<photo> may be any unique part of the file name.
"""

import json
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://127.0.0.1:8377"


def call(path, body=None):
    req = urllib.request.Request(BASE + path, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        return json.loads(e.read() or b'{"error": "http error"}')


def match_one(photos, name):
    """Exact path, then exact filename stem (so '1' is not ambiguous with 10/11), then unique substring."""
    if name in photos:
        return [name]
    stems = [p for p in photos if p.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower() == name.lower()]
    if len(stems) == 1:
        return stems
    return [p for p in photos if name.lower() in p.lower()]


def main(argv):
    if not argv or argv[0] in ("-h", "--help", "help"):
        print(__doc__)
        return 0
    cmd, args = argv[0], argv[1:]
    if cmd == "status":
        out = call("/api/status")
    elif cmd == "list":
        out = call("/api/photos")
    elif cmd == "show":
        out = call("/api/show", {"photo": args[0] if args else "latest"})
    elif cmd == "next":
        out = call("/api/show", {"photo": "random"})
    elif cmd == "delete":
        out = call("/api/delete", {"photo": args[0]})
    elif cmd == "interval":
        out = call("/api/settings", {"interval_minutes": int(args[0])})
    elif cmd == "quiet":
        out = call("/api/settings", {"quiet_start": args[0], "quiet_end": args[1]})
    elif cmd == "clear":
        out = call("/api/clear", {})
    elif cmd in ("pause", "resume"):
        out = call("/api/settings", {"paused": cmd == "pause"})
    elif cmd == "preview":
        photos = [p["photo"] for p in call("/api/photos")]
        matches = match_one(photos, args[0]) or (photos[:1] if args[0] == "latest" else [])
        if len(matches) != 1:
            out = {"error": f"{len(matches)} photos match {args[0]!r}"}
        else:
            path = f"/tmp/frame-preview-{abs(hash(matches[0]))}.png"
            urllib.request.urlretrieve(f"{BASE}/preview?p={urllib.parse.quote(matches[0])}", path)
            out = {"photo": matches[0], "preview_png": path}
    else:
        print(__doc__)
        return 2
    print(json.dumps(out, indent=2))
    return 1 if isinstance(out, dict) and "error" in out else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
