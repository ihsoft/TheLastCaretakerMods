"""Nexus API client. Credentials stay on the API origin."""

import base64
import hashlib
import json
import re
import ssl
import sys
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, HTTPSHandler, Request


def tls_context():
    if sys.platform != "win32":
        return ssl.create_default_context()
    # Cached Windows intermediates can supersede the server's current chain.
    # Trust only server-auth roots and verify the chain supplied by the server.
    roots = "".join(ssl.DER_cert_to_PEM_cert(cert)
                    for cert, encoding, trust in ssl.enum_certificates("ROOT")
                    if encoding == "x509_asn" and
                    (trust is True or ssl.Purpose.SERVER_AUTH.oid in trust))
    return ssl.create_default_context(cadata=roots)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def write_error(operation, exc):
    # Storage errors can echo the entire signed request. Only report the code.
    data = exc.read(8192)
    code = re.search(rb"<Code>([A-Za-z0-9_]+)</Code>", data)
    detail = code[1].decode() if code else exc.reason
    if operation.startswith("POST") and "json" in exc.headers.get("Content-Type", ""):
        try:
            problem = json.loads(data)
            if isinstance(problem, dict):
                detail = problem.get("detail") or problem.get("title") or detail
        except ValueError:
            pass
    return ValueError(f"{operation} HTTP {exc.code}: {detail}")


class PublicNexus:
    def __init__(self):
        self.http = build_opener(NoRedirect, HTTPSHandler(context=tls_context()))
        self.http.addheaders = [("User-Agent", "TheLastCaretakerMods/0.1 (Nexus releases)")]

    def read(self, url, headers):
        with self.http.open(Request(url, headers=headers), timeout=20) as response:
            return json.load(response)

    def public_page(self, page):
        url = f"https://api.nexusmods.com/v3/games/thelastcaretaker/mods/{page}"
        return self.read(url, {})["data"]

    def gallery_image(self, page, url):
        parts = urlsplit(url)
        if (parts.scheme != "https" or parts.netloc != "staticdelivery.nexusmods.com"
                or not parts.path.startswith(f"/mods/8289/images/{page}/")):
            raise ValueError("Unexpected Nexus gallery image URL")
        limit = 32 * 1024 * 1024
        with self.http.open(Request(url), timeout=30) as response:
            content = response.read(limit + 1)
        if len(content) > limit:
            raise ValueError("Gallery image exceeds 32 MiB comparison limit")
        return content


class Nexus(PublicNexus):
    def __init__(self, key):
        if not key or not key.isascii() or any(c.isspace() for c in key):
            raise ValueError("Invalid Nexus key file")
        super().__init__()
        self.key = key

    def get(self, path):
        return self.read("https://api.nexusmods.com/v3/" + path, {"apikey": self.key})

    def page_summary(self, mod_id, page):
        # v3 details omit the summary and mods/batch can still show the pre-PATCH text.
        url = f"https://api.nexusmods.com/v1/games/thelastcaretaker/mods/{page}.json"
        item = self.read(url, {"apikey": self.key})
        if (str(item["uid"]) != str(mod_id) or str(item["mod_id"]) != str(page)
                or item["status"] != "published" or not isinstance(item.get("summary"), str)):
            raise ValueError("Missing or mismatched Nexus summary")
        return item["summary"]

    def update_page(self, mod_id, fields):
        if not fields or fields.keys() - {"summary", "description"}:
            raise ValueError("Only summary and description can be edited")
        request = Request(f"https://api.nexusmods.com/v3/mods/{mod_id}", method="PATCH",
                          headers={"apikey": self.key, "Content-Type": "application/json"},
                          data=json.dumps(fields).encode())
        with self.http.open(request, timeout=30) as response:
            if response.status != 204:
                raise ValueError(f"Unexpected page response: {response.status}")

    def post(self, path, payload):
        return self._post_json("v3/" + path, payload)["data"]

    def _post_json(self, path, payload):
        request = Request("https://api.nexusmods.com/" + path,
                          data=json.dumps(payload).encode(), method="POST",
                          headers={"apikey": self.key, "Content-Type": "application/json"})
        try:
            with self.http.open(request, timeout=60) as response:
                return json.load(response)
        except HTTPError as exc:
            raise write_error(f"POST {path}", exc) from exc

    def set_dependencies(self, path, definitions):
        request = Request("https://api.nexusmods.com/v3/" + path, method="PUT",
                          headers={"apikey": self.key, "Content-Type": "application/json"},
                          data=json.dumps({"dependency_definitions": definitions}).encode())
        with self.http.open(request, timeout=60) as response:
            if response.status != 204:
                raise ValueError(f"Unexpected dependency response: {response.status}")

    def upload(self, filename, content):
        # Nexus signs the hex digest in the session and the base64 digest in PUT.
        digest = hashlib.md5(content, usedforsecurity=False).digest()
        session = self.post("uploads", dict(filename=filename, size_bytes=len(content),
                                            md5=digest.hex()))
        url = session["presigned_url"]
        parts = urlsplit(url)
        if parts.scheme != "https" or not parts.hostname or parts.username is not None:
            raise ValueError("Unexpected signed upload URL")
        request = Request(url, data=content, method="PUT", headers={
            "Content-Type": "application/octet-stream",
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Content-MD5": base64.b64encode(digest).decode("ascii"),
        })
        try:
            with self.http.open(request, timeout=180) as response:
                if response.status not in (200, 201, 204):
                    raise ValueError(f"Storage returned HTTP {response.status}")
        except HTTPError as exc:
            raise write_error("Storage PUT", exc) from exc
        return session["id"]

    def pages(self, path, field=None):
        page = 1
        items = []
        while True:
            sep = "&" if "?" in path else "?"
            result = self.get(f"{path}{sep}page={page}")
            rows = result["data"] if field is None else result["data"][field]
            items.extend(rows)
            meta = result["meta"]
            if meta["page"] != page or len(items) > meta["total_count"]:
                raise ValueError("Inconsistent pagination")
            if len(items) == meta["total_count"]:
                return items
            if not rows:
                raise ValueError("Incomplete results")
            page += 1

    def owners(self, *, exclude_names=()):
        return {int(row["mod"]["game_scoped_id"]): row["mod"]["id"]
                for row in self.pages("team-mods?game_id=8289", "mods")
                if row["affiliation"] == "owner" and row["mod"]["status"] == "published"
                and row["mod"]["name"].casefold() not in exclude_names}

    def snapshot(self, mod_id):
        path = f"mods/{mod_id}"
        mod = self.get(path)["data"]
        if mod["id"] != mod_id or mod["status"] != "published":
            raise ValueError("Page identity or visibility changed")
        return int(mod["version"]), self.file_history(mod_id), self.pages(path + "/changelogs")

    def file_history(self, mod_id):
        chains = {}
        for file in self.get(f"mods/{mod_id}/files")["data"]["mod_files"]:
            fid = file["id"]
            versions = self.get(f"mod-files/{fid}/versions")["data"]["versions"]
            if len(versions) != file["versions_count"] or any(
                    v["file"]["id"] != fid for v in versions):
                raise ValueError(f"Inconsistent history for file {fid}")
            chains[fid] = versions
        return chains

    def archive(self, version):
        url = version["manifest_url"]
        if not url:
            raise ValueError("Manifest not available yet")
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != "mod-file-manifests.nexusmods.com":
            raise ValueError("Unexpected manifest origin")
        return self.read(url, {})["archive"]
