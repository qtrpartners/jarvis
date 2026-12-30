import json,os,plistlib,shutil,subprocess,sys
from pathlib import Path
from datetime import datetime,UTC
root=Path('/Users/josh/jarvis-dash006-client-qualification-2026-12-28/safari-isolated-macos-vm-plan')
sys.path.insert(0,str(root))
from lease_guard import require_owner,capacity
p=require_owner(root);capacity(p,shutil.disk_usage('/Users/josh').free)
store=Path(p['storage_root']);store.mkdir(mode=0o700)
image=Path(p['scratch_image']);mount=Path(p['mountpoint']);mount.mkdir(mode=0o700)
def run(args,timeout):
    return subprocess.run(args,check=True,capture_output=True,timeout=timeout).stdout
run(['/usr/bin/hdiutil','create','-size','44g','-type','SPARSEBUNDLE','-fs','APFS','-volname','DASH006-Safari-20261230','-nospotlight',str(image)],120)
out=run(['/usr/bin/hdiutil','attach','-nobrowse','-noautoopen','-mountpoint',str(mount),'-plist',str(image)],60)
(root/'private-volume-attach.plist').write_bytes(out)
entities=plistlib.loads(out)['system-entities']
assert any(x.get('mount-point')==str(mount) for x in entities)
assert os.path.ismount(mount)
info=plistlib.loads(run(['/usr/sbin/diskutil','info','-plist',str(mount)],30))
assert info['MountPoint']==str(mount)
assert info['TotalSize']<=p['scratch_volume_max_bytes']
Path(p['vm_parent']).mkdir(mode=0o700)
receipt={'at':datetime.now(UTC).isoformat(),'mountpoint':str(mount),'device':info['DeviceIdentifier'],'volume_bytes':info['TotalSize'],'volume_free_bytes':shutil.disk_usage(mount).free,'host_free_bytes':shutil.disk_usage('/Users/josh').free,'VM_created':False,'VM_started':False,'GCP_starts':0}
(root/'volume-preparation.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt))
