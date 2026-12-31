"""Finish cleanup evidence using only GETs; never restart qualification or mutate resources."""
import json
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

root=Path('/Users/josh/jarvis-maintenance-corrected-qualification-20261231')
sys.path.insert(0,str(root))
from lease_observer import GCLOUD, run_proof

run_id='52890311095'
folder=root/'phase-a'
run=run_proof('integration',run_id)
assert run['status']=='completed' and run['conclusion']=='success'
prior=json.loads((folder/'job-execution-cleanup-readback.json').read_text())
assert len(prior['known_execution_completion_readback'])==2
assert all(x.get('completionTime') for x in prior['known_execution_completion_readback'])
token=subprocess.check_output([GCLOUD,'auth','print-access-token'],text=True,timeout=30).strip()
base='https://run.googleapis.com/v2/projects/qtr-jarvis-stage/locations/us-central1/jobs/jarvis-p43-52890311095-1'

def read(url,fields):
    requested_at=datetime.now(UTC).isoformat();started=time.monotonic()
    request=urllib.request.Request(url+'?'+urllib.parse.urlencode({'fields':fields}),headers={'Authorization':'Bearer '+token},method='GET')
    try:
        with urllib.request.urlopen(request,timeout=30) as response:status=response.status;payload=json.load(response)
    except urllib.error.HTTPError as error:
        if error.code!=404:raise
        status=404;payload={}
    return {'requested_at':requested_at,'readback_at':datetime.now(UTC).isoformat(),'http_status':status,'data':payload,'control_call_seconds':round(time.monotonic()-started,3),'duration_is_server_cleanup_time':False}

samples=[];first_completed=None
while True:
    job=read(base,'name,uid')
    executions=read(base+'/executions','executions(name,runningCount,startTime,completionTime,conditions),nextPageToken')
    assert job['http_status']==404,'Job reappeared; stop and review identity'
    assert executions['http_status']==200 and not executions['data'].get('executions') and not executions['data'].get('nextPageToken'),'Execution absence unverified'
    completed=time.monotonic();first_completed=first_completed or completed
    sample={'job':job,'executions':executions,'completed_absence_window_seconds':round(completed-first_completed,3)}
    samples.append(sample)
    (folder/'readonly-absence-samples.json').write_text(json.dumps(samples,indent=2)+'\n')
    print(json.dumps({'completed_at':executions['readback_at'],'job_http_status':404,'execution_count':0,'observation_window_seconds':sample['completed_absence_window_seconds']}),flush=True)
    if completed-first_completed>=180:break
    time.sleep(30)
run=run_proof('integration',run_id)
assert run['status']=='completed' and run['conclusion']=='success'
receipt={'run_id':run_id,'phase':'integration','observed_at':datetime.now(UTC).isoformat(),'method':'fresh independent read-only GET window after original observer metadata-read failure','samples':len(samples),'first_complete_readback':samples[0]['executions']['readback_at'],'last_complete_readback':samples[-1]['executions']['readback_at'],'repeated_absence_observation_window_seconds':samples[-1]['completed_absence_window_seconds'],'all_job_readbacks_http404':True,'all_execution_lists_empty_without_omitted_pages':True,'both_previously_observed_executions_completed':True,'source_run_identity_reverified_before_and_after':True,'resource_mutations':0,'qualification_restarts':0,'server_cleanup_duration':'not inferred from API latency or sampling interval','original_observer_failure':'retained; original failed-call stderr not captured, underlying cause unconfirmed; subsequent exact GitHub identity reads pass'}
(folder/'active-resources-absent.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt),flush=True)
