"""Real loopback SSH multiplex proof. No cloud, OS Login or host SSH daemon."""
import json,os,socket,subprocess,tempfile,threading,time
from pathlib import Path
import paramiko
from bounded_master import Master,opening_flags

records={'authentications':0,'connections':0,'commands':[]}
stop=threading.Event()
root=Path(tempfile.mkdtemp(prefix='jarvis-master-proof-',dir='/private/tmp'));root.chmod(0o700)
try:
 for name in ['host','client']:
  subprocess.run(['/usr/bin/ssh-keygen','-q','-t','ed25519','-f',str(root/name),'-N',''],check=True,capture_output=True)
 host=paramiko.Ed25519Key.from_private_key_file(str(root/'host'))
 client=paramiko.Ed25519Key.from_private_key_file(str(root/'client'))
 listener=socket.socket();listener.bind(('127.0.0.1',0));listener.listen(1);listener.settimeout(1)
 port=listener.getsockname()[1]
 known=root/'known_hosts';known.write_text(f'[127.0.0.1]:{port} {host.get_name()} {host.get_base64()}\n');known.chmod(0o600)
 transports=[]
 class Server(paramiko.ServerInterface):
  def get_allowed_auths(self,user):return 'publickey'
  def check_auth_publickey(self,user,key):
   if user=='fixture' and key.asbytes()==client.asbytes():records['authentications']+=1;return paramiko.AUTH_SUCCESSFUL
   return paramiko.AUTH_FAILED
  def check_channel_request(self,kind,channelid):return paramiko.OPEN_SUCCEEDED if kind=='session' else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
  def check_channel_exec_request(self,channel,command):
   text=command.decode();records['commands'].append(text)
   def answer():
    channel.sendall(json.dumps({'command':text,'fixture':True}).encode()+b'\n');channel.send_exit_status(0);channel.close()
   threading.Thread(target=answer,daemon=True).start();return True
 def serve():
  while not stop.is_set():
   try:conn,_=listener.accept()
   except socket.timeout:continue
   except OSError:return
   records['connections']+=1
   transport=paramiko.Transport(conn);transports.append(transport);transport.add_server_key(host)
   transport.start_server(server=Server())
   while transport.is_active() and not stop.is_set():
    channel=transport.accept(1)
    if channel is None:continue
 thread=threading.Thread(target=serve,daemon=True);thread.start()
 control=root/'m'
 args=['/usr/bin/ssh','-F','/dev/null','-p',str(port),'-i',str(root/'client'),'-oUserKnownHostsFile='+str(known),'-oStrictHostKeyChecking=yes','-oIdentitiesOnly=yes','-oBatchMode=yes',*opening_flags(control,60),'fixture@127.0.0.1']
 with (root/'master.stdout').open('w') as out,(root/'master.stderr').open('w') as err:
  process=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=out,stderr=err)
  assert process.wait(timeout=15)==0,(root/'master.stderr').read_text()
 master=Master(control,'127.0.0.1','fixture')
 for command in ['probe','inventory-control','inventory-feed','inventory-notebook','rehearse-control','rehearse-feed','rehearse-notebook']:
  result=master.run(command,timeout=15)
  assert result.returncode==0,result.stderr
  assert json.loads(result.stdout)['command']==command
 authenticated_connections=sum(t.is_authenticated() for t in transports)
 assert records['connections']==1 and authenticated_connections==1
 assert master.close().returncode==0
 for _ in range(20):
  if not control.exists():break
  time.sleep(.05)
 try:master.run('forbidden-fallback',timeout=5)
 except (FileNotFoundError,ValueError,RuntimeError):pass
 else:raise AssertionError('Missing master allowed fallback')
 assert records['connections']==1 and 'forbidden-fallback' not in records['commands']
 print(json.dumps({'result':'pass','kind':'real-loopback-OpenSSH/Paramiko fixture','authenticated_connections':records['connections'],'authenticated_sessions':authenticated_connections,'public_key_offer_and_signature_callbacks':records['authentications'],'reused_commands':len(records['commands']),'missing_master_fallback':'refused','GCP_calls':0,'host_SSH_settings_changed':False}))
finally:
 if 'master' in locals() and 'control' in locals() and control.exists():
  try:master.close()
  except (FileNotFoundError,ValueError,RuntimeError):pass
 for _ in range(40):
  if 'control' not in locals() or not control.exists():break
  time.sleep(.05)
 stop.set()
 for transport in locals().get('transports',[]):transport.close()
 if 'listener' in locals():listener.close()
 # Only this positively-created temporary fixture directory is removed.
 import shutil
 shutil.rmtree(root, onexc=lambda function,path,error: None if isinstance(error,FileNotFoundError) else (_ for _ in ()).throw(error))
