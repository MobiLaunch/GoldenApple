#!/usr/bin/env python3
from __future__ import annotations
import hashlib,io,json,os,sys,tarfile,tempfile,unittest
from pathlib import Path
os.environ["CITRONOS_DARWIN_TESTING"]="1"
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import importlib.util
source=Path(__file__).resolve().parents[1]/"update-agent.py"
spec=importlib.util.spec_from_file_location("darwin_update",source)
update=importlib.util.module_from_spec(spec); sys.modules[spec.name]=update; spec.loader.exec_module(update)
COMMIT="a"*40; TAG="darwin-edge-"+COMMIT[:12]; THEME="Library/Themes/Default.theme/Info.plist"
def make_payload(data):
 item={"path":THEME,"sha256":hashlib.sha256(data).hexdigest(),"size":len(data),"mode":0o644}
 manifest={"format":1,"product":"CitronOS Darwin","repository":update.REPO,"branch":update.BRANCH,
 "version":"4.0","commit":COMMIT,"tag":TAG,"bundle_sha256":"b"*64,"files":[item]}
 return manifest,{THEME:(data,0o644)}
class Tests(unittest.TestCase):
 def test_rejects_unapproved_destination(self):
  m,_=make_payload(b"x"); m["files"][0]["path"]="../../etc/passwd"
  with self.assertRaises(update.UpdateError): update.validate_manifest(m)
 def test_rejects_wrong_branch(self):
  m,_=make_payload(b"x"); m["branch"]="main"
  with self.assertRaises(update.UpdateError): update.validate_manifest(m)
 def test_installs_and_records_revision(self):
  m,f=make_payload(b"theme-v1")
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp); update.apply_update(m,f,root,yes=True)
   self.assertEqual((root/THEME).read_bytes(),b"theme-v1")
   state=json.loads((root/update.STATE_REL).read_text()); self.assertEqual(state["commit"],COMMIT)
 def test_adopts_stock_native_apps_and_assets_on_first_native_update(self):
  m1,f1=make_payload(b"theme-v1")
  settings_paths=sorted(update.ADOPT_EXISTING)
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp)
   for path in settings_paths:
    target=root/path; target.parent.mkdir(parents=True,exist_ok=True); target.write_bytes(b"stock-puredarwin")
   update.apply_update(m1,f1,root,yes=True)
   next_commit="d"*40
   items=list(m1["files"])
   files=dict(f1)
   for index,path in enumerate(settings_paths):
    content=("citronos-managed-"+str(index)).encode()
    mode=0o755 if path in update.EXECUTABLES else 0o644
    items.append({"path":path,"sha256":hashlib.sha256(content).hexdigest(),"size":len(content),"mode":mode})
    files[path]=(content,mode)
   m2=dict(m1); m2.update(commit=next_commit,tag="darwin-edge-"+next_commit[:12],files=items)
   conflicts=update.apply_update(m2,files,root,yes=True)
   self.assertEqual(conflicts,[])
   for index,path in enumerate(settings_paths):
    self.assertEqual((root/path).read_bytes(),("citronos-managed-"+str(index)).encode())
 def test_native_release_with_same_commit_is_still_an_update(self):
  m1,f1=make_payload(b"theme-v1")
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp); update.apply_update(m1,f1,root,yes=True)
   path=sorted(update.ADOPT_EXISTING)[0]; data=b"patched-settings-app"
   item={"path":path,"sha256":hashlib.sha256(data).hexdigest(),"size":len(data),"mode":0o755}
   m2=dict(m1); m2["tag"]="darwin-native-"+COMMIT[:12]; m2["files"]=list(m1["files"])+[item]
   files=dict(f1); files[path]=(data,0o755)
   state=update.installed_state(root)
   self.assertTrue(update.update_needed(m2,state,root))
   conflicts=update.apply_update(m2,files,root,yes=True)
   self.assertEqual(conflicts,[])
   self.assertFalse(update.update_needed(m2,update.installed_state(root),root))
 def test_accepts_native_tag_prefix(self):
  m,_=make_payload(b"theme")
  m["tag"]="darwin-native-"+COMMIT[:12]
  update.validate_manifest(m)

 def test_native_shell_assets_are_allowlisted(self):
  m,_=make_payload(b"theme")
  resources=(
   "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak.png",
   "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak@2x.png",
   "System/Library/CoreServices/MenuBar.app/Contents/Resources/beak-large.png",
   "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center.png",
   "System/Library/CoreServices/MenuBar.app/Contents/Resources/control-center@2x.png",
   "System/Library/CoreServices/Dock.app/Contents/MacOS/Dock",
   "System/Library/CoreServices/Dock.app/Contents/Resources/applications.png",
   "System/Library/CoreServices/MenuBar.app/Contents/MacOS/MenuBar",
  )
  for path in resources:
   self.assertIn(path,update.MANAGED)
   data=b"citron-mark"
   mode=0o755 if path in update.EXECUTABLES else 0o644
   m["files"].append({"path":path,"sha256":hashlib.sha256(data).hexdigest(),"size":len(data),"mode":mode})
  update.validate_manifest(m)
 def test_custom_theme_is_preserved(self):
  m,f=make_payload(b"theme-v1")
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp); update.apply_update(m,f,root,yes=True)
   target=root/THEME; target.write_bytes(b"custom")
   next_commit="c"*40; m2,f2=make_payload(b"theme-v2"); m2["commit"]=next_commit; m2["tag"]="darwin-edge-"+next_commit[:12]
   self.assertEqual(update.apply_update(m2,f2,root,yes=True),[THEME])
   self.assertEqual(target.read_bytes(),b"custom")
   self.assertEqual(Path(str(target)+".citronos-new").read_bytes(),b"theme-v2")
 def test_modified_file_sidecar_tracks_newer_releases(self):
  m1,f1=make_payload(b"theme-v1")
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp); update.apply_update(m1,f1,root,yes=True)
   target=root/THEME; target.write_bytes(b"customized")
   next_commit="e"*40
   m2,f2=make_payload(b"theme-v2"); m2["commit"]=next_commit; m2["tag"]="darwin-edge-"+next_commit[:12]
   self.assertEqual(update.apply_update(m2,f2,root,yes=True),[THEME])
   sidecar=Path(str(target)+".citronos-new")
   self.assertEqual(sidecar.read_bytes(),b"theme-v2")
   self.assertFalse(update.update_needed(m2,update.installed_state(root),root))
   final_commit="f"*40
   m3,f3=make_payload(b"theme-v3"); m3["commit"]=final_commit; m3["tag"]="darwin-edge-"+final_commit[:12]
   self.assertEqual(update.apply_update(m3,f3,root,yes=True),[THEME])
   self.assertEqual(target.read_bytes(),b"customized")
   self.assertEqual(sidecar.read_bytes(),b"theme-v3")
   self.assertFalse(update.update_needed(m3,update.installed_state(root),root))
 def test_refuses_symlink_parent(self):
  with tempfile.TemporaryDirectory() as tmp,tempfile.TemporaryDirectory() as outside:
   root=Path(tmp); (root/"Library").symlink_to(outside,target_is_directory=True)
   with self.assertRaises(update.UpdateError): update.safe_destination(root,THEME)
 def test_managed_native_executables_are_allowlisted(self):
  m,f=make_payload(b"theme")
  for path in update.EXECUTABLES:
   if path.startswith(("Applications/","System/Library/CoreServices/Dock.app/","System/Library/CoreServices/MenuBar.app/")):
    m["files"].append({"path":path,"sha256":"1"*64,"size":10,"mode":0o755})
  update.validate_manifest(m)
 def test_status_is_atomic_json_for_settings(self):
  with tempfile.TemporaryDirectory() as tmp:
   update.STATUS_PATH=Path(tmp)/"status.json"
   update.write_status("installing","Installing system components…",0.75)
   status=json.loads(update.STATUS_PATH.read_text())
   self.assertEqual(status["state"],"installing")
   self.assertEqual(status["message"],"Installing system components…")
   self.assertEqual(status["progress"],0.75)
   self.assertIsInstance(status["updated_at"],(int,float))
 def test_archive_verifies_file_hash(self):
  m,f=make_payload(b"good"); buffer=io.BytesIO()
  with tarfile.open(fileobj=buffer,mode="w:gz") as tar:
   info=tarfile.TarInfo(THEME); info.size=4; tar.addfile(info,io.BytesIO(b"good"))
  self.assertEqual(update.read_archive(buffer.getvalue(),m)[THEME][0],b"good")
  m["files"][0]["sha256"]="0"*64
  with self.assertRaises(update.UpdateError): update.read_archive(buffer.getvalue(),m)
if __name__=="__main__": unittest.main()
