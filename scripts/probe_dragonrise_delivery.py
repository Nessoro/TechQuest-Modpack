"""Read-only CurseForge consent and checksum probe. Never infer a missing download URL."""
import json
import os
from pathlib import Path
import sys
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts import dragonrise_delivery as delivery

PROJECT = delivery.PROJECT_ID
FILE = delivery.FILE_ID
NAME = delivery.NAME
API = "https://api.curseforge.com/v1"
HOSTS={"mediafilez.forgecdn.net","media.forgecdn.net","edge.forgecdn.net"}

def allowed(url):
    u=urllib.parse.urlsplit(url)
    return (u.scheme=="https" and u.netloc in HOSTS and
            u.path=="/files/9208/25/"+NAME and not u.query and not u.fragment)

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

class CDNRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not allowed(newurl):
            raise ValueError("Untrusted CDN redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def probe():
    key=os.environ.get("CURSEFORGE_API_KEY")
    if not key:
        raise ValueError("approved CurseForge API key unavailable in workflow secret CURSEFORGE_API_KEY")
    api=urllib.request.build_opener(NoRedirect())
    def get(path):
        request=urllib.request.Request(API+path,headers={"x-api-key":key,"Accept":"application/json"})
        with api.open(request,timeout=30) as response:
            return json.loads(response.read(256 * 1024 + 1))["data"]
    mod=get(f"/mods/{PROJECT}")
    if mod.get("id")!=PROJECT or mod.get("allowModDistribution") is not True:
        raise ValueError("third-party distribution permission not explicitly true")
    file=get(f"/mods/{PROJECT}/files/{FILE}")
    if file.get("id")!=FILE or file.get("modId")!=PROJECT or file.get("fileName")!=NAME:
        raise ValueError("wrong file identity")
    if not {"1.21.1","NeoForge"}.issubset(set(file.get("gameVersions",[]))):
        raise ValueError("wrong game version or loader")
    if not any(x.get("relationType")==3 and x.get("modId")==1218165 for x in file.get("dependencies",[])):
        raise ValueError("required dependency metadata absent")
    url=get(f"/mods/{PROJECT}/files/{FILE}/download-url")
    if not isinstance(url,str) or url!=file.get("downloadUrl") or not allowed(url):
        raise ValueError("authorized download URL absent or outside exact CDN allowlist")
    if file.get("fileLength") != delivery.SIZE:
        raise ValueError("official file size differs from the original in PR #79")
    cdn = urllib.request.build_opener(CDNRedirect())
    # Keep the key inside the API and its exact, approved file route.
    with cdn.open(urllib.request.Request(url, headers={"x-api-key": key}), timeout=120) as response:
        if not allowed(response.geturl()):
            raise ValueError("unexpected final download URL")
        data = response.read(delivery.SIZE + 1)
    delivery.verify_original(data)
    print(json.dumps({"project": PROJECT, "file": FILE, "filename": NAME, "file_size": delivery.SIZE,
                      "sha256": delivery.SHA256, "sha512": delivery.SHA512,
                      "allowModDistribution": True}, indent=2))
    print("Authenticated diagnostic only. This is not a public release URL or authorization to mirror the JAR.")


if __name__=="__main__":
    try:
        probe()
    except urllib.error.HTTPError as exc:
        print(f"::warning::DragonRise automatic delivery remains BLOCKED: official endpoint HTTP {exc.code}")
        raise SystemExit(1)
    except ValueError as exc:
        print("::error::DragonRise automatic delivery remains BLOCKED: "+str(exc))
        raise SystemExit(1)
    except Exception as exc:
        # Do not log request headers, secrets, response bodies or signed URLs.
        print("::error::DragonRise automatic delivery remains BLOCKED: "+type(exc).__name__)
        raise SystemExit(1)
