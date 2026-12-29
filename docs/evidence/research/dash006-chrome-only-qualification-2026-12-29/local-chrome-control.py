"""Native Chrome: task-profile CA trust with real positive/negative TLS controls."""

import asyncio
import hashlib
import http.server
import json
import os
import ssl
import tempfile
import importlib.util
import base64
import sys
import shutil
import threading
from datetime import datetime, timedelta, timezone
from pathlib import Path

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID
from playwright.async_api import Error as BrowserError
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent
BINARY = (
    ROOT.parent
    / "macos-package-preflight/expanded/GoogleChrome.pkg/Payload/Google Chrome.app/Contents/MacOS/Google Chrome"
)


def certificates(directory):
    now = datetime.now(timezone.utc)
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    subject = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "DASH006 local Chrome control CA")]
    )
    ca = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(subject)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=True, path_length=0), critical=True)
        .add_extension(
            x509.KeyUsage(
                digital_signature=True,
                content_commitment=False,
                key_encipherment=False,
                data_encipherment=False,
                key_agreement=False,
                key_cert_sign=True,
                crl_sign=True,
                encipher_only=False,
                decipher_only=False,
            ),
            critical=True,
        )
        .sign(key, hashes.SHA256())
    )
    leaf_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    leaf = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]))
        .issuer_name(subject)
        .public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False, path_length=None), critical=True)
        .add_extension(
            x509.SubjectAlternativeName([x509.DNSName(host) for host in HOSTS[:3]]), critical=False
        )
        .add_extension(
            x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False
        )
        .sign(key, hashes.SHA256())
    )
    outside_leaf = (
        x509.CertificateBuilder()
        .subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, HOSTS[3])]))
        .issuer_name(subject).public_key(leaf_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now-timedelta(minutes=5)).not_valid_after(now+timedelta(days=1))
        .add_extension(x509.BasicConstraints(ca=False,path_length=None),critical=True)
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(HOSTS[3])]),critical=False)
        .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),critical=False)
        .sign(key,hashes.SHA256())
    )
    (directory / "outside.pem").write_bytes(outside_leaf.public_bytes(serialization.Encoding.PEM)+ca.public_bytes(serialization.Encoding.PEM))
    for name, data in [
        (
            "leaf.pem",
            leaf.public_bytes(serialization.Encoding.PEM)
            + ca.public_bytes(serialization.Encoding.PEM),
        ),
        (
            "key.pem",
            leaf_key.private_bytes(
                serialization.Encoding.PEM,
                serialization.PrivateFormat.PKCS8,
                serialization.NoEncryption(),
            ),
        ),
    ]:
        p = directory / name
        p.write_bytes(data)
        p.chmod(0o600)
    return ca.public_bytes(serialization.Encoding.DER)


async def rejected(page, url, symbol):
    try:
        await page.goto(url, timeout=10000)
    except BrowserError as error:
        if symbol in str(error):
            return True
        raise AssertionError("UnexpectedTLSFailure") from None
    raise AssertionError("InvalidTLSWasAccepted")


HOSTS = ["dash005.jarvis.internal", "alice.dash005.jarvis.internal", "bob.dash005.jarvis.internal", "outside.invalid"]
PLAN = ROOT.parent / "chrome-only-qualification-plan"
sys.path.insert(0, str(PLAN))
import browser_probe
import connect_proxy


async def run(report, work):
    der = certificates(work)
    ca_sha = hashlib.sha256(der).hexdigest()
    helper = work / "mac_profile_trust.py"
    shutil.copyfile(PLAN / "mac_profile_trust.py", helper)
    spec = importlib.util.spec_from_file_location("local_control_trust", helper)
    trust = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(trust)
    # A local fixture CA only, never a production pin change or cloud proof.
    trust.CA_SHA = browser_probe.CA_HASH = ca_sha
    directory = work / "runs" / ("candidate-qualification-macos-" + "a"*32) / "macos-arm64-chrome"
    directory.mkdir(parents=True, mode=0o700)
    (directory / "home").mkdir(mode=0o700)
    ca_pem = ssl.DER_cert_to_PEM_cert(der)
    (directory / "task-ca.pem").write_text(ca_pem)
    config = {
        "base_url": "https://"+HOSTS[0], "image": browser_probe.IMAGE,
        "source_revision": browser_probe.SOURCE,
        "actors": {"alice":"local-alice", "bob":"local-bob", "third":"local-third"},
        "origins": {"alice":"https://"+HOSTS[1], "bob":"https://"+HOSTS[2]},
        "reviews": {k: ch*32 for k,ch in [("initial","b"),("update","c"),("rollback","d")]},
        "operation_id":"a"*32, "release_id":"e"*32, "update_release_id":"f"*32,
        "case":"macos-arm64-chrome", "mean_close":1.0,
        "ca_pem_base64":base64.b64encode(ca_pem.encode()).decode(),
    }
    (directory / "client-config.json").write_text(json.dumps(config))

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body=b"<title>DASH006 local bootstrap control</title>"
            self.send_response(200)
            self.send_header("Content-Length",str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self,*args):
            pass

    server=http.server.ThreadingHTTPServer(("127.0.0.1",0), Handler)
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(work/"leaf.pem", work/"key.pem")
    outside_context=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    outside_context.load_cert_chain(work/"outside.pem",work/"key.pem")
    def choose_certificate(sock,hostname,initial_context):
        if hostname == HOSTS[3]:
            sock.context=outside_context
    context.set_servername_callback(choose_certificate)
    server.socket=context.wrap_socket(server.socket,server_side=True)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    relay,relay_thread=connect_proxy.create("127.0.0.1",0,("127.0.0.1",server.server_port),HOSTS)
    proxy="http://127.0.0.1:"+str(relay.server_port)
    options={"executable_path":str(BINARY),"headless":True,"chromium_sandbox":True,
             "ignore_https_errors":False,"proxy":{"server":proxy},
             "env":{**os.environ,"HOME":str(directory/"home")}}
    report.update(scope="local actual-Chrome production-helper integration and TLS controls; no GCP qualification",
                  copied_helper_sha256=hashlib.sha256(helper.read_bytes()).hexdigest(),
                  fixture_CA_substituted_in_memory_only=True, production_CA_pin_unchanged=True,
                  HOME_created_by_coordinator=True, global_trust_DNS_proxy_changed=False,
                  ignore_https_errors=False, chromium_sandbox=True)
    try:
        async with async_playwright() as runtime:
            fresh=await runtime.chromium.launch_persistent_context(str(work/"untrusted-profile"),**options)
            try:
                await rejected(await fresh.new_page(),"https://"+HOSTS[0]+"/","ERR_CERT_AUTHORITY_INVALID")
                report["fresh_profile_untrusted_CA_rejected"]=True
            finally:
                await fresh.close()
        report["prepare_result"]=await trust.prepare(directory,BINARY,proxy)
        async with async_playwright() as runtime:
            browser=await runtime.chromium.launch_persistent_context(str(directory/"chrome-profile"),**options)
            contexts=[]
            try:
                report["browser_version"]=browser.browser.version
                for _ in range(2):
                    ctx=await browser.browser.new_context(ignore_https_errors=False)
                    contexts.append(ctx)
                    page=await ctx.new_page()
                    for host in HOSTS[:3]:
                        reply=await page.goto("https://"+host+"/",timeout=10000)
                        assert reply.status==200 and await page.title()=="DASH006 local bootstrap control"
                report["three_approved_origins_normal_TLS_200_in_two_contexts"]=True
                await contexts[0].add_cookies([{"name":"scope","value":"alice","url":"https://"+HOSTS[0]+"/"}])
                assert not await contexts[1].cookies()
                report["independent_cookie_stores"]=True
                await rejected(await contexts[1].new_page(),"https://"+HOSTS[3]+"/","ERR_CERT_INVALID")
                report["outside_DNS_suffix_with_valid_leaf_SAN_rejected_by_CA_constraint"]=True
                report["passed"]=True
            finally:
                for ctx in contexts:
                    await ctx.close()
                await browser.close()
                report["browser_closed"]=True
    finally:
        connect_proxy.close(relay,relay_thread)
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
        report["local_listeners_stopped"]=not thread.is_alive() and not relay_thread.is_alive()


def main():
    os.umask(0o077)
    report={"passed":False}
    work=Path(tempfile.mkdtemp(prefix="dash006-chrome-bootstrap-control-",dir="/private/tmp"))
    try:
        asyncio.run(run(report,work))
    except Exception as error:
        report["error_type"]=type(error).__name__
        raise
    finally:
        shutil.rmtree(work)
        report["ephemeral_HOME_profile_CA_key_config_removed"]=not work.exists()
        (ROOT/"result.json").write_text(json.dumps(report,indent=2)+"\n")


if __name__=="__main__":
    main()
