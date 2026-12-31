"""Read-only cleanup proof after the signature gate failed; no restore retry or mutation."""
import json
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

root=Path('/Users/josh/jarvis-maintenance-corrected-qualification-20261231')
sys.path.insert(0,str(root))
from lease_observer import GCLOUD, discover, run_proof, snapshot

folder=root/'phase-b';run_id='52892826109'
run=run_proof('recovery',run_id)
assert run['status']=='completed' and run['conclusion']=='failure'
jobs=json.loads(subprocess.check_output(['gh','api',f'repos/qtrpartners/jarvis/actions/runs/{run_id}/jobs'],text=True,timeout=30))['jobs']
steps=[s for j in jobs for s in j['steps']]
assert any(s['name']=='Reverify the exact maintenance image signature before restore' and s['conclusion']=='failure' for s in steps)
assert any(s['name']=='Run isolated restore exercises' and s['conclusion']=='skipped' for s in steps)
(folder/'actual-job-steps.json').write_text(json.dumps(jobs,indent=2)+'\n')
baseline=json.loads((folder/'baseline.json').read_text())
samples=[];first_completed=None
while True:
    current=snapshot()
    ledger=discover(baseline,current,{},'recovery',run_id)
    assert not ledger,'Unexpected new drill resources; ownership review required before any cleanup action'
    query_start=datetime.now(UTC).isoformat();timer=time.monotonic()
    pending=json.loads(subprocess.check_output([GCLOUD,'sql','operations','list','--instance=research-stage-airflow','--project=qtr-jarvis-stage','--filter=operationType=CLONE AND status!=DONE','--format=json(name,status,operationType,targetId)'],text=True,timeout=40))
    assert not pending,'Pending source clone operation; absence is unverified'
    completed=time.monotonic();first_completed=first_completed or completed
    sample={'scan_started_at':current['captured_at'],'scan_completed_at':datetime.now(UTC).isoformat(),'new_drill_resource_count':0,'source_sql_pending_clone_operations':pending,'sql_instance':'research-stage-airflow','sql_query_requested_at':query_start,'sql_control_call_seconds':round(time.monotonic()-timer,3),'observation_window_seconds':round(completed-first_completed,3),'duration_is_server_cleanup_time':False}
    samples.append(sample)
    (folder/'readonly-cleanup-samples.json').write_text(json.dumps(samples,indent=2)+'\n')
    print(json.dumps(sample),flush=True)
    if completed-first_completed>=180:break
    time.sleep(30)
run=run_proof('recovery',run_id)
assert run['status']=='completed' and run['conclusion']=='failure'
receipt={'run_id':run_id,'phase':'recovery','observed_at':datetime.now(UTC).isoformat(),'workflow_result':'failure at signature gate','restore_exercises':'skipped; no clone/create commands executed','method':'independent read-only metadata baseline comparison and correctly instance-scoped SQL operation query','samples':len(samples),'repeated_absence_observation_window_seconds':samples[-1]['observation_window_seconds'],'task_resources_absent':True,'pending_source_clone_operations':0,'resource_mutations':0,'qualification_restarts':0,'qualification_passed':False,'source_state_restoration':'separate approved supervisor will restore original staging RUNNING state','original_observer_failure':'SQL operations list omitted mandatory --instance; retained separately','server_cleanup_duration':'not inferred from control latency or scan intervals'}
(folder/'active-resources-absent.json').write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt),flush=True)
