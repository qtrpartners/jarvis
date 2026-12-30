#!/bin/bash
# One guest-only adapter: private key-only SSH forwarding to SafariDriver.
set -euo pipefail
[ "$(/usr/bin/id -u)" = 0 ] || { echo 'Run with sudo inside the task guest.'; exit 1; }
guest_user=dash006
guest_home=/Users/dash006
work="$guest_home/.dash006-20261230"
service=Ethernet
host=10.211.55.2
guest=10.211.55.5
proxy_port=__PROXY_PORT__
driver_port=45678
ssh_port=42222
deadline=__DEADLINE__
base="http://$host:$proxy_port/__NONCE__"
label=com.qtrpartners.jarvis.dash006.guest.safaridriver.20261230
[ "$(/usr/bin/stat -f %Su /dev/console)" = "$guest_user" ]
[ "$(/usr/sbin/ipconfig getifaddr en0)" = "$guest" ]
[ "$((deadline - $(/bin/date +%s)))" -ge 1200 ]
/usr/sbin/networksetup -getwebproxy "$service" | /usr/bin/grep -q '^Enabled: No'
/usr/sbin/networksetup -getsecurewebproxy "$service" | /usr/bin/grep -q '^Enabled: No'
/bin/mkdir -m 700 "$work"
/usr/sbin/chown "$guest_user":staff "$work"
ca_added=0
proxy_changed=0
driver_loaded=0
sshd_pid=''
guest_uid=$(/usr/bin/id -u "$guest_user")
cleanup() {
    status=$?
    trap - EXIT INT TERM
    set +e
    if [ "$driver_loaded" = 1 ]; then /bin/launchctl bootout "gui/$guest_uid/$label" >/dev/null 2>&1; fi
    if [ -n "$sshd_pid" ] && jobs -pr | /usr/bin/grep -qx "$sshd_pid"; then /bin/kill "$sshd_pid"; wait "$sshd_pid"; fi
    if [ "$proxy_changed" = 1 ]; then
        /usr/sbin/networksetup -setwebproxystate "$service" off
        /usr/sbin/networksetup -setsecurewebproxystate "$service" off
    fi
    if [ "$ca_added" = 1 ]; then
        /usr/bin/security remove-trusted-cert -d "$work/CA.pem"
        /usr/bin/security delete-certificate -Z "$ca_sha1" /Library/Keychains/System.keychain
    fi
    /bin/rm -f "$work/authorized_keys" "$work/sshd_host_ed25519" "$work/sshd_host_ed25519.pub" "$work/driver.plist"
    driver_gone=false
    /bin/launchctl print "gui/$guest_uid/$label" >/dev/null 2>&1
    [ "$?" = 113 ] && driver_gone=true
    proxy_off=false
    /usr/sbin/networksetup -getwebproxy "$service" | /usr/bin/grep -q '^Enabled: No' && /usr/sbin/networksetup -getsecurewebproxy "$service" | /usr/bin/grep -q '^Enabled: No' && proxy_off=true
    printf '{"driver_agent_unloaded":%s,"guest_proxy_off":%s,"bootstrap_exit":%s,"guest_only":true}' "$driver_gone" "$proxy_off" "$status" > "$work/cleanup.json"
    /usr/bin/curl --noproxy '*' --fail --silent --show-error --max-time 10 --data-binary @"$work/cleanup.json" "$base/cleanup" >/dev/null 2>&1
    echo 'Task guest adapter stopped. Host settings were not changed.'
    exit "$status"
}
trap cleanup EXIT INT TERM
/usr/bin/curl --noproxy '*' --fail --silent --show-error --max-time 20 "$base/CA.pem" -o "$work/CA.pem"
[ "$(/usr/bin/shasum -a 256 "$work/CA.pem" | /usr/bin/awk '{print $1}')" = '__CA_SHA256__' ]
ca_sha1=$(/usr/bin/openssl x509 -in "$work/CA.pem" -outform DER | /usr/bin/shasum -a 1 | /usr/bin/awk '{print $1}')
cat > "$work/authorized_keys" <<'KEY'
restrict,port-forwarding,permitopen="127.0.0.1:45678" __PUBLIC_KEY__
KEY
/bin/chmod 600 "$work/authorized_keys"
/usr/sbin/chown "$guest_user":staff "$work/authorized_keys"
/usr/bin/ssh-keygen -q -t ed25519 -N '' -C DASH006-guest-only -f "$work/sshd_host_ed25519"
cat > "$work/sshd_config" <<EOF
Port $ssh_port
ListenAddress $guest
HostKey $work/sshd_host_ed25519
PidFile $work/sshd.pid
AuthorizedKeysFile $work/authorized_keys
AuthenticationMethods publickey
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
ChallengeResponseAuthentication no
PermitRootLogin no
AllowUsers $guest_user
AllowTcpForwarding local
PermitOpen 127.0.0.1:$driver_port
GatewayPorts no
AllowAgentForwarding no
X11Forwarding no
PermitTunnel no
PermitTTY no
PermitUserRC no
MaxSessions 0
UsePAM no
LogLevel ERROR
EOF
/usr/sbin/sshd -t -f "$work/sshd_config"
/usr/bin/curl --noproxy '*' --fail --silent --show-error --max-time 10 --data-binary @"$work/sshd_host_ed25519.pub" "$base/host-key" >/dev/null
ca_added=1
/usr/bin/security add-trusted-cert -d -r trustRoot -k /Library/Keychains/System.keychain "$work/CA.pem"
proxy_changed=1
/usr/sbin/networksetup -setwebproxy "$service" "$host" "$proxy_port"
/usr/sbin/networksetup -setsecurewebproxy "$service" "$host" "$proxy_port"
/usr/sbin/networksetup -setwebproxystate "$service" on
/usr/sbin/networksetup -setsecurewebproxystate "$service" on
/usr/bin/safaridriver --enable
cat > "$work/driver.plist" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
<key>Label</key><string>$label</string>
<key>ProgramArguments</key><array><string>/usr/bin/safaridriver</string><string>--port</string><string>$driver_port</string></array>
<key>StandardOutPath</key><string>$work/driver.stdout</string>
<key>StandardErrorPath</key><string>$work/driver.stderr</string>
<key>RunAtLoad</key><true/>
</dict></plist>
EOF
/usr/sbin/chown "$guest_user":staff "$work/driver.plist"
/bin/chmod 600 "$work/driver.plist"
driver_loaded=1
/bin/launchctl bootstrap "gui/$guest_uid" "$work/driver.plist"
/usr/sbin/sshd -D -e -f "$work/sshd_config" > "$work/sshd.log" 2>&1 &
sshd_pid=$!
/bin/sleep 1
/bin/kill -0 "$sshd_pid"
/usr/bin/curl --noproxy '*' --fail --silent --show-error --max-time 10 "http://127.0.0.1:$driver_port/status" > "$work/driver-status.json"
os=$(/usr/bin/sw_vers -productVersion)
build=$(/usr/bin/sw_vers -buildVersion)
safari=$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' /Applications/Safari.app/Contents/Info.plist)
arch=$(/usr/bin/uname -m)
printf '{"OS":"%s","build":"%s","Safari":"%s","architecture":"%s","guest_user":"dash006","guest_proxy_set":true,"test_CA_added":true,"driver_port":45678,"sshd_port":42222}' "$os" "$build" "$safari" "$arch" > "$work/metadata.json"
/usr/bin/curl --noproxy '*' --fail --silent --show-error --max-time 10 --data-binary @"$work/metadata.json" "$base/metadata" >/dev/null
echo 'Task guest adapter ready. Keep this Terminal open; cleanup is automatic on stop or deadline.'
while [ "$(/bin/date +%s)" -lt "$deadline" ]; do
    /bin/sleep 2
    /usr/bin/curl --noproxy '*' --fail --silent --show-error --max-time 10 "$base/lease-state" -o "$work/lease-state.json" || break
    stop=$(/usr/bin/plutil -extract stop raw -o - "$work/lease-state.json")
    [ "$stop" = true ] && break
done
