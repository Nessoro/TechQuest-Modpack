"""Contract for the original DragonRise JAR and approved public delivery."""

import hashlib
import io
import re
import urllib.parse
import urllib.request
import zipfile

NAME = "dragonrise_reforge-1.5.1-release.jar"
PROJECT_ID = 1346094
FILE_ID = 9208025
SIZE = 42645288
SHA256 = "80ef4546d78bd7e0d5733ace4aa32448dc3c899905aaedfa2cf0c706538397f9"
SHA512 = "ed3081e59a4477f0629e7207d855752c9c5092e70b9cd0a2bc9b965dfb04f353b45c6b840d6b6326253ccfe0fc15b19ef20798012bb4ce16a08bc46d967a8162"
SBW_SHA256 = "c06b4da8258adbc7d623c5c8e36ffc642c28831ddf6c9aa9c05c10dd18997490"
SIDES = {"client": "required", "server": "required"}
OFFICIAL_FILE = "https://www.curseforge.com/minecraft/mc-mods/sbw-drr/files/9208025"


def is_dragonrise(name):
    return name.casefold().startswith("dragonrise")


def public_download(url):
    """Recognize only portable release URLs, with no credentials or access tokens."""
    if not isinstance(url, str):
        return False
    uri = urllib.parse.urlsplit(url)
    if uri.scheme != "https" or uri.query or uri.fragment:
        return False
    name = re.escape(NAME)
    if uri.netloc == "cdn.modrinth.com":
        return bool(re.fullmatch(r"/data/[A-Za-z0-9]+/versions/[A-Za-z0-9]+/" + name, uri.path))
    if uri.netloc == "github.com":
        component = r"[A-Za-z0-9_-][A-Za-z0-9._-]*"
        return bool(re.fullmatch(rf"/{component}/{component}/releases/download/{component}/" + name, uri.path))
    return False


def required_for(version):
    parsed = re.fullmatch(r"0\.3\.3\.([1-9][0-9]{0,8})", version)
    # Experimental .24/.25 used the mandatory manifest. The independently
    # built .26–.29 releases still use the historical optional layout.
    return bool(parsed and (int(parsed[1]) in (24, 25) or int(parsed[1]) >= 30))


def check_config(rows, version=""):
    """Stop release builds before resolution when the reviewed source is absent."""
    candidates = [m for m in rows if is_dragonrise(m.get("file_name", ""))]
    if not candidates and not required_for(version):
        return  # Historical TechQuest manifests
    identity = {
        "file_name": NAME, "file_size": SIZE, "sha256": SHA256, "sha512": SHA512,
        "curseforge_project_id": PROJECT_ID, "curseforge_file_id": FILE_ID,
        "version": "1.5.1", "source": OFFICIAL_FILE, "environment": SIDES,
    }
    if len(candidates) != 1 or candidates[0].get("required") is not True or any(
            candidates[0].get(k) != v for k, v in identity.items()):
        raise ValueError("Invalid locked DragonRise identity")
    row = candidates[0]
    approval = row.get("authorization_evidence")
    evidence = urllib.parse.urlsplit(approval) if isinstance(approval, str) else None
    if (not public_download(row.get("download_url")) or evidence is None or
            evidence.scheme != "https" or not evidence.hostname or evidence.username or evidence.password or evidence.query):
        raise ValueError("Mandatory DragonRise is blocked: missing reviewed public download and authorization evidence")


def check_index(index):
    rows = [entry for entry in index.get("files", [])
            if is_dragonrise(entry.get("path", "").removeprefix("mods/"))]
    if not rows and not required_for(index.get("versionId", "")):
        return  # Earlier packs can still be installed or repaired.
    if len(rows) != 1:
        raise ValueError("Package must contain a single mandatory DragonRise entry")
    item = rows[0]
    hashes = item.get("hashes", {})
    urls = item.get("downloads", [])
    if (item["path"] != "mods/" + NAME or item.get("env") != SIDES or
            item.get("fileSize") != SIZE or hashes.get("sha512") != SHA512 or
            not re.fullmatch(r"[a-f0-9]{40}", hashes.get("sha1", "")) or
            len(urls) != 1 or not public_download(urls[0])):
        raise ValueError("Invalid mandatory DragonRise entry in package")


class ReleaseRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        uri = urllib.parse.urlsplit(newurl)
        if (urllib.parse.urlsplit(req.full_url).netloc not in
                {"github.com", "release-assets.githubusercontent.com", "objects.githubusercontent.com"} or
                uri.scheme != "https" or uri.netloc not in
                {"release-assets.githubusercontent.com", "objects.githubusercontent.com"} or uri.fragment):
            raise ValueError("DragonRise download redirected outside its release host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_original(url):
    if not public_download(url):
        raise ValueError("Invalid public DragonRise download")
    request = urllib.request.Request(url, headers={"User-Agent": "TechQuest DragonRise installer"})
    with urllib.request.build_opener(ReleaseRedirect()).open(request, timeout=120) as response:
        payload = response.read(SIZE + 1)
    verify_original(payload)
    return payload


def verify_original(payload):
    if (len(payload) != SIZE or hashlib.sha256(payload).hexdigest() != SHA256 or
            hashlib.sha512(payload).hexdigest() != SHA512):
        raise ValueError("DragonRise size or pinned digest mismatch")
    with zipfile.ZipFile(io.BytesIO(payload)) as archive:
        if "META-INF/neoforge.mods.toml" not in archive.namelist() or archive.testzip() is not None:
            raise ValueError("DragonRise NeoForge metadata or archive integrity failed")


def check_superb_warfare(mods, expected=SBW_SHA256):
    jars = [p for p in mods.iterdir() if p.name.casefold().startswith("superbwarfare-")
            and p.suffix.casefold() == ".jar"]
    if len(jars) == 1 and not jars[0].is_symlink() and jars[0].is_file():
        digest = hashlib.sha256()
        with jars[0].open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                digest.update(block)
        if digest.hexdigest() == expected:
            return
    raise ValueError("Staged Superb Warfare is not the compatible pinned original; update cancelled")
