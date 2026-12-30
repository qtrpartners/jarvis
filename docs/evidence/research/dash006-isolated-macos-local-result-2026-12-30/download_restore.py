import hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
from datetime import datetime,UTC
root=Path('/Users/josh/jarvis-dash006-client-qualification-2026-12-28/safari-isolated-macos-vm-plan');sys.path.insert(0,str(root))
from lease_guard import require_owner
p=require_owner(root);mount=Path(p['mountpoint']);assert os.path.ismount(mount)
assert shutil.disk_usage('/Users/josh').free>=p['minimum_host_free_reserve_bytes']+p['image']['filesize']
claim=root/'one-restore-download.json'
with claim.open('x') as f: json.dump({'started_at':datetime.now(UTC).isoformat(),'attempts':1,'max_seconds':p['maximum_download_seconds'],'expected_bytes':p['image']['filesize']},f)
image=mount/'UniversalMac_15.1_24B83_Restore.ipsw';assert not image.exists()
start=time.monotonic()
try:
    with (root/'private-download-stderr.txt').open('wb') as err:
        r=subprocess.run(['/usr/bin/curl','--fail','--location','--max-redirs','3','--proto','=https','--proto-redir','=https','--retry','0','--connect-timeout','30','--max-time',str(p['maximum_download_seconds']),'--max-filesize',str(p['image']['filesize']),'--silent','--show-error','--output',str(image),'--write-out','%{http_code}',p['image']['url']],stdout=subprocess.PIPE,stderr=err,timeout=p['maximum_download_seconds']+10)
    assert r.returncode==0,('DownloadFailed',r.returncode)
    assert r.stdout==b'200',('UnexpectedHTTPStatus',r.stdout.decode())
    assert image.stat().st_size==p['image']['filesize'],'WrongRestoreSize'
    h=hashlib.sha256()
    with image.open('rb') as f:
        for block in iter(lambda:f.read(8*1024*1024),b''):h.update(block)
    assert h.hexdigest()==p['image']['sha256sum'],'WrongRestoreSHA256'
    result={'completed_at':datetime.now(UTC).isoformat(),'download_seconds':time.monotonic()-start,'bytes':image.stat().st_size,'sha256':h.hexdigest(),'official_Apple_HTTP_status':200,'host_free_bytes':shutil.disk_usage('/Users/josh').free,'VM_created':False,'GCP_starts':0,'verified':True}
except BaseException as e:
    result={'completed_at':datetime.now(UTC).isoformat(),'elapsed_seconds':time.monotonic()-start,'failure_type':type(e).__name__,'verified':False,'VM_created':False,'GCP_starts':0}
    (root/'restore-download-result.json').write_text(json.dumps(result,indent=2)+'\n')
    raise
(root/'restore-download-result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
