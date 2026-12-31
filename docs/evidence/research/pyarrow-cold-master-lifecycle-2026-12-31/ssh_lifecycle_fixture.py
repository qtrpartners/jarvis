"""Real loopback proxy/master lifetime test across tool-parent exit; no cloud."""
import hashlib,json,os,shlex,socket,subprocess,sys,tempfile,threading,time
from pathlib import Path
from datetime import datetime,UTC
import paramiko
from bounded_master import Master,opening_flags
import native_entry as old
ROOT=Path(__file__).parent

def save(name,value):
 p=ROOT/name;p.write_text(json.dumps(value,indent=2,sort_keys=True));p.chmod(0o600)
def server():
 records={'connections':0,'authenticated_connections':0,'commands':[]}
 key=paramiko.Ed25519Key.from_private_key_file(str(ROOT/'host'))
 client=paramiko.Ed25519Key.from_private_key_file(str(ROOT/'client'))
 sock=socket.socket();sock.bind(('127.0.0.1',0));sock.listen(4);sock.settimeout(0.5)
 save('server-ready-private.json',{'port':sock.getsockname()[1],'pid':os.getpid()})
 deadline=time.monotonic()+120;transports=[];channels=[]
 class Server(paramiko.ServerInterface):
  def get_allowed_auths(self,u):return 'publickey'
  def check_auth_publickey(self,u,k):return paramiko.AUTH_SUCCESSFUL if u=='fixture' and k.asbytes()==client.asbytes() else paramiko.AUTH_FAILED
  def check_channel_request(self,kind,channelid):return paramiko.OPEN_SUCCEEDED if kind=='session' else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
  def check_channel_exec_request(self,ch,cmd):
   records['commands'].append(cmd.decode());save('server-records-private.json',records)
   def answer():
    ch.sendall(json.dumps({'fixture':True,'command':cmd.decode()}).encode()+b'\n');ch.send_exit_status(0);ch.close()
   threading.Thread(target=answer,daemon=True).start();return True
 def serve(conn):
  t=paramiko.Transport(conn);transports.append(t);t.add_server_key(key);t.start_server(server=Server());counted=False
  while time.monotonic()<deadline and t.is_active() and not (ROOT/'stop-server').exists():
   if t.is_authenticated() and not counted:
    counted=True;records['authenticated_connections']+=1;save('server-records-private.json',records)
   ch=t.accept(0.1)
   if ch is not None:channels.append(ch)
  t.close()
 try:
  while time.monotonic()<deadline and not (ROOT/'stop-server').exists():
   try:conn,_=sock.accept()
   except TimeoutError:continue
   records['connections']+=1;save('server-records-private.json',records)
   threading.Thread(target=serve,args=(conn,),daemon=True).start()
 finally:
  for t in transports:t.close()
  sock.close();save('server-final-private.json',records)
def setup():
 for name in ['host','client']:
  subprocess.run(['/usr/bin/ssh-keygen','-q','-t','ed25519','-f',str(ROOT/name),'-N',''],check=True,capture_output=True)
 with (ROOT/'server-stdio-private.txt').open('x') as out:
  p=subprocess.Popen([sys.executable,__file__,'server'],stdin=subprocess.DEVNULL,stdout=out,stderr=out,start_new_session=True)
 for _ in range(50):
  if (ROOT/'server-ready-private.json').exists():break
  time.sleep(0.1)
 else:raise RuntimeError('Local server not ready')
 # Candidate differs only in isolating the initial SSH/proxy process session.
 source=(ROOT/'native_entry.py').read_text();needle='argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err\n'
 assert source.count(needle)==1
 patched=source.replace(needle,'argv, stdin=subprocess.DEVNULL, stdout=out, stderr=err, start_new_session=True\n').replace('import shlex\n','import shlex\nimport signal\n').replace('            process.kill()\n','            os.killpg(process.pid, signal.SIGKILL)\n')
 (ROOT/'candidate_native_entry.py').write_text(patched)
 import candidate_native_entry as fixed
 port=json.loads((ROOT/'server-ready-private.json').read_text())['port']
 pub=(ROOT/'host.pub').read_text().split()[:2]
 cases={}
 for name,module in [('inherited',old),('isolated',fixed)]:
  directory=Path(tempfile.mkdtemp(prefix='jarvis-ssh-life-',dir='/private/tmp'));directory.chmod(0o700)
  known=directory/'known_hosts';known.write_text('fixture-host '+' '.join(pub)+'\n');known.chmod(0o600)
  argv=['/usr/bin/ssh','-vvv','-F','/dev/null','-T','-i',str(ROOT/'client'),'-oIdentitiesOnly=yes','-oIdentityAgent=none','-oBatchMode=yes','-oPasswordAuthentication=no','-oKbdInteractiveAuthentication=no','-oForwardAgent=no','-oConnectionAttempts=1','-oConnectTimeout=5','-oUserKnownHostsFile='+str(known),'-oStrictHostKeyChecking=yes','-oHostKeyAlias=fixture-host','-oProxyCommand='+shlex.join(['/usr/bin/nc','127.0.0.1',str(port)]),*opening_flags(directory/'m',120),'-l','fixture','fixture.invalid']
  (directory/'initial-master-intent.json').write_text(json.dumps({'argv_sha256':old.c.canonical_sha(argv)}))
  module.open_master(directory,argv)
  m=Master(directory/'m','fixture.invalid','fixture');result=m.run('before-parent-exit-'+name,timeout=10)
  assert result.returncode==0,result.stderr
  cases[name]={'directory':str(directory),'socket':str(directory/'m'),'before_parent_exit':True,'launcher_sha256':hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()}
 save('fixture-state-private.json',{'at':datetime.now(UTC).isoformat(),'cases':cases,'server_pid':p.pid,'cloud_calls':0,'host_SSH_changed':False,'transport':'loopback nc proxy only; no GCP/IAP qualification'})
 print('Two strict native OpenSSH masters authenticated once each and passed a proxy command. Leaving the actual tool-parent boundary now.',flush=True)
def check():
 state=json.loads((ROOT/'fixture-state-private.json').read_text());oldcase=state['cases']['inherited'];newcase=state['cases']['isolated'];oldsocket=Path(oldcase['socket']);newsocket=Path(newcase['socket'])
 evidence={'at':datetime.now(UTC).isoformat(),'inherited_socket_exists':oldsocket.exists(),'isolated_socket_exists':newsocket.exists(),'cloud_calls':0,'host_SSH_changed':False}
 try:
  assert not oldsocket.exists(),'Old inherited-session master unexpectedly survived; hypothesis not reproduced'
  newmaster=Master(newsocket,'fixture.invalid','fixture');res=newmaster.run('after-parent-exit-isolated',timeout=10)
  assert res.returncode==0,res.stderr
  evidence['isolated_post_boundary_command_passed']=True
  records=json.loads((ROOT/'server-records-private.json').read_text());assert records['connections']==2 and records['authenticated_connections']==2
  evidence['connections_total']=records['connections'];evidence['authenticated_connections_total']=records['authenticated_connections'];evidence['commands']=records['commands'];evidence['new_authentication_after_boundary']=False
  assert newmaster.close().returncode==0
  for _ in range(30):
   if not newsocket.exists():break
   time.sleep(.1)
  assert not newsocket.exists()
  try:newmaster.run('forbidden-fallback',timeout=5)
  except (FileNotFoundError,ValueError,RuntimeError):evidence['missing_master_fallback']='refused'
  else:raise AssertionError('Fallback unexpectedly permitted')
  evidence['result']='PASS; local transport lifecycle defect reproduced and candidate correction verified'
 finally:
  (ROOT/'stop-server').touch()
  for role in ['inherited','isolated']:
   case=state['cases'][role];directory=Path(case['directory'])
   if Path(case['socket']).exists():
    try:Master(case['socket'],'fixture.invalid','fixture').close()
    except (OSError,ValueError,RuntimeError):pass
   for _ in range(20):
    if not Path(case['socket']).exists():break
    time.sleep(.1)
   if not Path(case['socket']).exists():
    for item in directory.iterdir():item.unlink()
    directory.rmdir()
  save('LOCAL-PROXY-LIFECYCLE-PROOF.json',evidence)
 print(json.dumps(evidence),flush=True)
if __name__=='__main__':{'server':server,'setup':setup,'check':check}[sys.argv[1]]()
