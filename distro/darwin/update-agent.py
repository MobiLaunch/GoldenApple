#!/usr/bin/env python3
"""CitronOS Darwin updater: installs only the CitronOS-managed layer."""
from __future__ import annotations
import argparse, hashlib, io, json, os, re, stat, sys, tarfile, tempfile
import urllib.error, urllib.parse, urllib.request
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

REPO="MobiLaunch/GoldenApple"
BRANCH="darwin/citronos"
API="https://api.github.com"
STATE_REL="Library/Application Support/CitronOS/UpdateState.json"
MAX_META=4*1024*1024
MAX_BUNDLE=64*1024*1024
MAX_FILE=16*1024*1024
MANAGED={
 "Applications/Settings.app/Contents/MacOS/Settings",
 "Applications/.PDSettings.app/Contents/MacOS/pdsettings",
 "Applications/.PDSettings.app/Contents/XPCServices/org.puredarwin.settings.system.xpc/Contents/MacOS/org.puredarwin.settings.system",
 "Library/Themes/Default.theme/Info.plist",
 "System/Library/Desktop Pictures/Club Soda.jpg",
 "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak.png",
 "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak@2x.png",
 "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak-large.png",
 "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center.png",
 "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center@2x.png",
 "System/Library/CoreServices/Dock.app/Contents/MacOS/Dock",
 "System/Library/CoreServices/Dock.app/Contents/Resources/applications.png",
 "System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar",
 "Library/Application Support/CitronOS/Edition.plist",
 "etc/citronos-darwin-release",
 "usr/local/libexec/citronos-darwin-update.py",
 "usr/local/bin/citronos-update",
}
EXECUTABLES={"usr/local/libexec/citronos-darwin-update.py","usr/local/bin/citronos-update", 
 "Applications/Settings.app/Contents/MacOS/Settings", 
 "Applications/.PDSettings.app/Contents/MacOS/pdsettings", 
 "Applications/.PDSettings.app/Contents/XPCServices/org.puredarwin.settings.system.xpc/Contents/MacOS/org.puredarwin.settings.system",
 "System/Library/CoreServices/Dock.app/Contents/MacOS/Dock",
 "System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar"}
ADOPT_EXISTING={
 "Applications/Settings.app/Contents/MacOS/Settings",
 "Applications/.PDSettings.app/Contents/MacOS/pdsettings",
 "Applications/.PDSettings.app/Contents/XPCServices/org.puredarwin.settings.system.xpc/Contents/MacOS/org.puredarwin.settings.system",
 "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak.png",
 "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak@2x.png",
 "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak-large.png",
 "System/Library/CoreServices/Dock.app/Contents/MacOS/Dock",
 "System/Library/CoreServices/Dock.app/Contents/Resources/applications.png",
 "System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar",
}
COMMIT_RE=re.compile(r"^[0-9a-f]{40}$")
TAG_RE=re.compile(r"^(darwin-edge|darwin-native)-([0-9a-f]{12})$")
ROOT=Path(os.environ.get("CITRONOS_DARWIN_UPDATE_ROOT","/"))
TESTING=os.environ.get("CITRONOS_DARWIN_TESTING")=="1"
STATUS_PATH=Path(os.environ.get("CITRONOS_DARWIN_UPDATE_STATUS","/var/run/citronos-update-status.json"))


class UpdateError(RuntimeError): pass


def write_status(state: str, message: str, progress: float) -> None:
    """Publish non-sensitive progress for the Settings pane; failures never block updates."""
    payload = {
        "state": state,
        "message": message[:500],
        "progress": min(max(float(progress), 0.0), 1.0),
        "updated_at": datetime.now(timezone.utc).timestamp(),
    }
    temporary = None
    try:
        STATUS_PATH.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary = tempfile.mkstemp(prefix=".citronos-update-", dir=str(STATUS_PATH.parent))
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(payload, stream, separators=(",", ":"))
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, STATUS_PATH)
    except OSError:
        pass
    finally:
        if temporary:
            try:
                os.unlink(temporary)
            except FileNotFoundError:
                pass


def request_bytes(url: str, limit: int) -> bytes:
    parsed=urllib.parse.urlparse(url)
    if parsed.scheme!="https" or not parsed.hostname:
        raise UpdateError("GitHub returned an invalid HTTPS URL.")
    req=urllib.request.Request(url,headers={
        "Accept":"application/vnd.github+json",
        "User-Agent":"CitronOS-Darwin-Updater/1",
        "X-GitHub-Api-Version":"2022-11-28"})
    try:
        with urllib.request.urlopen(req,timeout=30) as response:
            final=urllib.parse.urlparse(response.geturl())
            host=final.hostname or ""
            if final.scheme!="https" or not (host in {"api.github.com","github.com"} or host.endswith(".githubusercontent.com")):
                raise UpdateError("The download was redirected outside GitHub.")
            length=response.headers.get("Content-Length")
            if length and int(length)>limit:
                raise UpdateError("The GitHub update asset exceeds its size limit.")
            data=response.read(limit+1)
            if len(data)>limit:
                raise UpdateError("The GitHub update asset exceeds its size limit.")
            return data
    except urllib.error.HTTPError as exc:
        if exc.code in (403,429):
            raise UpdateError("GitHub temporarily limited update requests. Try again later.") from exc
        raise UpdateError(f"GitHub returned HTTP {exc.code} while checking for updates.") from exc
    except (urllib.error.URLError,TimeoutError,OSError) as exc:
        raise UpdateError(f"Couldn't reach GitHub: {getattr(exc,'reason',exc)}") from exc


def installed_state(root: Path=ROOT) -> dict[str,Any]:
    try:
        value=json.loads((root/STATE_REL).read_text(encoding="utf-8"))
        return value if isinstance(value,dict) else {}
    except (OSError,json.JSONDecodeError): return {}


def asset(release: dict[str,Any],name: str):
    return next((a for a in release.get("assets",[]) if isinstance(a,dict) and a.get("name")==name),None)


def validate_manifest(m: dict[str,Any]) -> None:
    if m.get("format")!=1 or m.get("product")!="CitronOS Darwin":
        raise UpdateError("This is not a supported CitronOS Darwin update.")
    if m.get("repository")!=REPO or m.get("branch")!=BRANCH:
        raise UpdateError("This update is not from the configured CitronOS Darwin branch.")
    commit=m.get("commit")
    if not isinstance(commit,str) or not COMMIT_RE.fullmatch(commit):
        raise UpdateError("The update has an invalid source commit.")
    tag_match=TAG_RE.fullmatch(str(m.get("tag","")))
    if tag_match is None or tag_match.group(2)!=commit[:12]:
        raise UpdateError("The update tag does not match its source commit.")
    if not isinstance(m.get("version"),str) or not re.fullmatch(r"[0-9A-Za-z.-]{1,40}",m["version"]):
        raise UpdateError("The update has an invalid version.")
    if not isinstance(m.get("bundle_sha256"),str) or not re.fullmatch(r"[0-9a-f]{64}",m["bundle_sha256"]):
        raise UpdateError("The update has an invalid bundle checksum.")
    files=m.get("files")
    if not isinstance(files,list) or not files: raise UpdateError("The update contains no files.")
    seen=set()
    for item in files:
        if not isinstance(item,dict): raise UpdateError("The update file list is malformed.")
        name,sha,size,mode=item.get("path"),item.get("sha256"),item.get("size"),item.get("mode")
        if not isinstance(name,str) or name not in MANAGED: raise UpdateError(f"Unapproved update destination: {name!r}.")
        if name in seen: raise UpdateError(f"Duplicate update destination: {name}.")
        seen.add(name)
        if not isinstance(sha,str) or not re.fullmatch(r"[0-9a-f]{64}",sha): raise UpdateError(f"Invalid checksum for {name}.")
        if not isinstance(size,int) or size<0 or size>MAX_FILE: raise UpdateError(f"Invalid size for {name}.")
        if mode!=(0o755 if name in EXECUTABLES else 0o644): raise UpdateError(f"Invalid permissions for {name}.")
    if "Library/Themes/Default.theme/Info.plist" not in seen:
        raise UpdateError("The update is missing the CitronOS theme.")


def latest_update():
    for page in range(1,4):
        url=f"{API}/repos/{REPO}/releases?per_page=100&page={page}"
        try: releases=json.loads(request_bytes(url,MAX_META).decode("utf-8"))
        except (UnicodeDecodeError,json.JSONDecodeError) as exc: raise UpdateError("GitHub returned an invalid releases list.") from exc
        if not isinstance(releases,list): raise UpdateError("GitHub returned an invalid releases list.")
        candidates=sorted((r for r in releases if isinstance(r,dict) and not r.get("draft")
                           and TAG_RE.fullmatch(str(r.get("tag_name","")))),
                          key=lambda r: (r.get("published_at") or r.get("created_at") or "",
                                         str(r.get("tag_name","")).startswith("darwin-native-")),
                          reverse=True)
        for rel in candidates:
            tag=rel["tag_name"]; short=TAG_RE.fullmatch(tag).group(2)
            prefix=f"citronos-darwin-update-{short}"
            ma=asset(rel,prefix+".json"); ba=asset(rel,prefix+".tar.gz")
            if not ma or not ba: continue
            raw=request_bytes(str(ma.get("browser_download_url","")),MAX_META)
            md=ma.get("digest")
            if isinstance(md,str) and md.startswith("sha256:") and hashlib.sha256(raw).hexdigest()!=md[7:]:
                raise UpdateError("The published update manifest failed its GitHub asset digest check.")
            try: manifest=json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError,json.JSONDecodeError): continue
            if not isinstance(manifest,dict): continue
            validate_manifest(manifest)
            if manifest["tag"]==tag and manifest["commit"][:12]==short:
                return rel,manifest,ba
        if len(releases)<100: break
    raise UpdateError("No published CitronOS Darwin edge update was found.")


def download_bundle(bundle_asset,manifest):
    data=request_bytes(str(bundle_asset.get("browser_download_url","")),MAX_BUNDLE)
    digest=hashlib.sha256(data).hexdigest()
    if digest!=manifest["bundle_sha256"]: raise UpdateError("The downloaded update failed its SHA-256 integrity check.")
    published=bundle_asset.get("digest")
    if isinstance(published,str) and published.startswith("sha256:") and published[7:]!=digest:
        raise UpdateError("GitHub's published asset digest does not match the download.")
    return data


def read_archive(data: bytes,manifest: dict[str,Any]):
    expected={f["path"]:f for f in manifest["files"]}; found={}
    try:
        with tarfile.open(fileobj=io.BytesIO(data),mode="r:gz") as tar:
            members=tar.getmembers()
            if len(members)!=len(expected): raise UpdateError("The update archive has unexpected or missing files.")
            for member in members:
                name=member.name
                if name not in expected or not member.isfile() or PurePosixPath(name).is_absolute() or ".." in PurePosixPath(name).parts:
                    raise UpdateError(f"Unsafe or unexpected archive entry: {name!r}.")
                if member.size>MAX_FILE: raise UpdateError(f"File too large: {name}.")
                stream=tar.extractfile(member); payload=stream.read(MAX_FILE+1) if stream else b""
                item=expected[name]
                if len(payload)!=member.size or len(payload)!=item["size"] or hashlib.sha256(payload).hexdigest()!=item["sha256"]:
                    raise UpdateError(f"File integrity check failed: {name}.")
                found[name]=(payload,item["mode"])
    except (tarfile.TarError,OSError) as exc: raise UpdateError(f"The update archive is invalid: {exc}") from exc
    if set(found)!=set(expected): raise UpdateError("The archive does not match its manifest.")
    return found


def file_digest(path: Path): return hashlib.sha256(path.read_bytes()).hexdigest()


def safe_destination(root: Path,relative: str) -> Path:
    pure=PurePosixPath(relative)
    if pure.is_absolute() or ".." in pure.parts or relative not in (MANAGED|{STATE_REL}):
        raise UpdateError(f"Refusing unsafe update destination: {relative}.")
    dest=root.joinpath(*pure.parts); current=root
    for part in pure.parts[:-1]:
        current=current/part
        if current.is_symlink(): raise UpdateError(f"Refusing to write through a symbolic link: {current}.")
    if dest.is_symlink(): raise UpdateError(f"Refusing to replace a symbolic link: {dest}.")
    return dest


def atomic_write(dest: Path,data: bytes,mode: int):
    dest.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=f".{dest.name}.citronos-",dir=str(dest.parent))
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(data); stream.flush(); os.fsync(stream.fileno())
        os.chmod(tmp,mode); os.replace(tmp,dest)
    finally:
        try: os.unlink(tmp)
        except FileNotFoundError: pass


def confirm(initial: bool,yes: bool):
    if yes: return
    prompt=("No updater state exists. This first update replaces only CitronOS-managed files, not your home folder or PureDarwin base. Continue? [y/N] "
            if initial else "Install this CitronOS update? [y/N] ")
    if not sys.stdin.isatty() or input(prompt).strip().lower() not in ("y","yes"):
        raise UpdateError("Update cancelled. Run in a terminal, or use --yes to confirm.")


def apply_update(manifest,files,root: Path=ROOT,yes: bool=False):
    if not TESTING and os.geteuid()!=0:
        raise UpdateError("Administrator privileges are required. Run: sudo citronos-update install")
    state_path=safe_destination(root,STATE_REL)
    old=installed_state(root); previous=old.get("files",{}) if isinstance(old.get("files"),dict) else {}
    initial=not bool(old.get("commit")) or not previous
    confirm(initial,yes)
    actions=[]; conflicts=[]; next_hashes={}
    for name,(payload,mode) in files.items():
        dest=safe_destination(root,name); new_hash=hashlib.sha256(payload).hexdigest()
        old_hash=previous.get(name)
        # These are known PureDarwin native app binaries and stock shell artwork
        # on images built before CitronOS adopted its native Settings/Dock layer.
        # Replace that upstream baseline once; later updates are hash-checked.
        adopting_upstream = name in ADOPT_EXISTING and not old_hash
        if dest.exists() and old and not adopting_upstream and (not old_hash or file_digest(dest) not in (old_hash,new_hash)):
            sidecar=Path(str(dest)+".citronos-new")
            if sidecar.is_symlink():
                raise UpdateError(f"Refusing to replace a symbolic-link update sidecar: {sidecar}.")
            if not sidecar.is_file() or file_digest(sidecar) != new_hash:
                actions.append((sidecar,payload,mode))
            conflicts.append(name)
            if old_hash: next_hashes[name]=old_hash
            continue
        actions.append((dest,payload,mode)); next_hashes[name]=new_hash
    backups=[]
    try:
        total_actions = max(1, len(actions))
        for index, (dest,payload,mode) in enumerate(actions, start=1):
            write_status("installing", f"Installing CitronOS file {index} of {total_actions}…", 0.72 + 0.23 * index / total_actions)
            exists=dest.exists(); original=dest.read_bytes() if exists else None
            old_mode=stat.S_IMODE(dest.stat().st_mode) if exists else None
            backups.append((dest,original,old_mode)); atomic_write(dest,payload,mode)
        state={"format":1,"product":"CitronOS Darwin","version":manifest["version"],
               "branch":BRANCH,"commit":manifest["commit"],"tag":manifest["tag"],
               "updated_at":datetime.now(timezone.utc).isoformat(),"files":next_hashes}
        prior=state_path.read_bytes() if state_path.exists() else None
        prior_mode=stat.S_IMODE(state_path.stat().st_mode) if state_path.exists() else None
        backups.append((state_path,prior,prior_mode))
        atomic_write(state_path,(json.dumps(state,indent=2,sort_keys=True)+"\n").encode(),0o644)
    except Exception:
        for dest,original,mode in reversed(backups):
            try:
                if original is None: dest.unlink(missing_ok=True)
                else: atomic_write(dest,original,mode or 0o644)
            except OSError: pass
        raise
    return conflicts


def update_needed(manifest: dict[str,Any], state: dict[str,Any] | None = None, root: Path=ROOT) -> bool:
    """Compare file hashes too: compatibility and native releases may share a commit."""
    state = state if state is not None else installed_state(root)
    hashes = state.get("files", {}) if isinstance(state.get("files"), dict) else {}
    for item in manifest.get("files", []):
        relative = item["path"]
        expected = item["sha256"]
        destination = safe_destination(root, relative)
        if destination.is_file() and hashes.get(relative) == expected and file_digest(destination) == expected:
            continue
        sidecar = Path(str(destination) + ".citronos-new")
        if sidecar.is_file() and not sidecar.is_symlink() and file_digest(sidecar) == expected:
            continue
        return True
    return False


def check_command():
    state=installed_state()
    print(f"Installed: CitronOS Darwin {state.get('version','4.0')} ({str(state.get('commit','unknown'))[:12]})")
    print("Checking the latest published GitHub update…")
    _,manifest,_=latest_update()
    if not update_needed(manifest,state): print(f"You're up to date ({manifest['commit'][:12]}).")
    else:
        print(f"Update available: CitronOS Darwin {manifest['version']} ({manifest['commit'][:12]})")
        print("Run: sudo citronos-update install")
    return 0


def install_command(yes: bool):
    state=installed_state()
    write_status("checking", "Checking for the latest published CitronOS build…", 0.04)
    _,manifest,bundle_asset=latest_update()
    if not update_needed(manifest,state):
        message="CitronOS is already up to date."
        write_status("current", message, 1.0)
        print("You're already on the latest published CitronOS Darwin update.")
        return 0
    write_status("downloading", f"Downloading CitronOS Darwin {manifest['version']}…", 0.18)
    archive=download_bundle(bundle_asset,manifest)
    write_status("verifying", "Verifying GitHub asset metadata and every file checksum…", 0.52)
    files=read_archive(archive,manifest)
    write_status("installing", "Installing the verified CitronOS update…", 0.68)
    conflicts=apply_update(manifest,files,yes=yes)
    if conflicts:
        message="Update installed. Locally modified files were preserved as .citronos-new."
        print("Installed; locally modified files were preserved. New copies are saved as .citronos-new:")
        for name in conflicts: print("  "+name)
    else:
        message="CitronOS update installed successfully."
        print("CitronOS Darwin update installed successfully.")
    write_status("completed",message,1.0)
    print("The PureDarwin base and personal home-directory settings were not replaced.")
    return 0


def main(argv=None):
    parser=argparse.ArgumentParser(prog="citronos-update",description="Check and install CitronOS Darwin updates from GitHub.")
    sub=parser.add_subparsers(dest="command",required=True)
    sub.add_parser("check",help="Check the newest published update.")
    sub.add_parser("status",help="Show the installed revision.")
    install=sub.add_parser("install",help="Download, verify and install the newest update.")
    install.add_argument("--yes",action="store_true",help="Confirm without an interactive prompt.")
    args=parser.parse_args(argv)
    try:
        if args.command=="check": return check_command()
        if args.command=="status":
            s=installed_state()
            print(f"CitronOS Darwin {s.get('version','4.0')}\nBranch: {s.get('branch','unknown')}\nCommit: {s.get('commit','unknown')}")
            return 0
        return install_command(args.yes)
    except (UpdateError,OSError,ValueError,KeyError,TypeError) as exc:
        if args.command == "install":
            write_status("error", str(exc), 0.0)
        print(f"citronos-update: {exc}",file=sys.stderr); return 1


if __name__=="__main__": raise SystemExit(main())
