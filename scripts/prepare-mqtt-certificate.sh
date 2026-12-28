#!/usr/bin/env bash
# Prepare a dedicated, independently verified printer MQTT leaf certificate.
# Run on the Docker host; this does not use the printer access code, change
# settings, publish MQTT messages, restart a container, or trust on first use.
set -euo pipefail
umask 077

usage() {
  cat <<'HELP'
Usage: prepare-mqtt-certificate.sh STUDIO_CONTAINER PRINTER_IP PRINTER_SERIAL APPDATA_DIR [STUDIO_CA_PATH]

Example (replace printer IP and serial with values from the printer itself):
  bash prepare-mqtt-certificate.sh bambustudio 192.168.1.100 YOURPRINTERSERIAL /mnt/user/appdata/ams-touch-unraid

The script copies the installed public printer CA from the trusted local
Bambu Studio container, verifies the printer certificate and serial on
MQTT's TLS port 8883, then saves APPDATA_DIR/printer-leaf.pem. No credentials
are required. An existing different certificate will NOT be overwritten.
The optional STUDIO_CA_PATH defaults to /opt/bambustudio/resources/cert/printer.cer.
HELP
}

die() { printf 'Error: %s\n' "$*" >&2; exit 1; }
if [[ ${1:-} == '--help' || ${1:-} == '-h' ]]; then usage; exit 0; fi
[[ $# -ge 4 && $# -le 5 ]] || { usage >&2; exit 2; }

studio=$1
ip=$2
serial=$3
appdata=$4
ca_path=${5:-/opt/bambustudio/resources/cert/printer.cer}

[[ "$studio" =~ ^[A-Za-z0-9][A-Za-z0-9_.-]*$ ]] || die "Specify the existing Bambu Studio container name."
[[ "$serial" =~ ^[A-Za-z0-9]{8,40}$ ]] || die "Enter the exact printer serial from its device settings (8–40 letters/digits)."
[[ "$ip" =~ ^([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})\.([0-9]{1,3})$ ]] || die "Enter the printer's private IPv4 address."
parts=("${BASH_REMATCH[1]}" "${BASH_REMATCH[2]}" "${BASH_REMATCH[3]}" "${BASH_REMATCH[4]}")
for part in "${parts[@]}"; do
  [[ "$part" == 0 || "$part" != 0* ]] || die "IPv4 octets must not have leading zeros."
  (( 10#$part <= 255 )) || die "Invalid IPv4 address."
done
a=$((10#${parts[0]}))
b=$((10#${parts[1]}))
(( a == 10 || (a == 172 && b >= 16 && b <= 31) || (a == 192 && b == 168) ))   || die "Only RFC1918 private IPv4 printer addresses are supported."
[[ "$appdata" == /* && -d "$appdata" ]] || die "Pass the existing absolute AMS-Touch appdata directory."
appdata=$(cd "$appdata" && pwd -P)
[[ "$appdata" != / ]] || die "Choose a dedicated appdata directory, not the root filesystem."
[[ "$ca_path" == /* && "$ca_path" != *$'\n'* ]] || die "The Bambu Studio CA path must be absolute."
for cmd in docker openssl timeout mktemp cmp mv chmod; do
  command -v "$cmd" >/dev/null || die "Required host command not found: $cmd"
done

dest="$appdata/printer-leaf.pem"
[[ ! -L "$dest" && ( ! -e "$dest" || -f "$dest" ) ]] || die "Refusing to replace a non-regular file or symbolic link at $dest."
tmp=$(mktemp -d)
staged=''
cleanup() {
  [[ -z "$staged" ]] || rm -f -- "$staged"
  rm -rf -- "$tmp"
}
trap cleanup EXIT
ca="$tmp/printer-ca.pem"
leaf="$tmp/printer-leaf.pem"

printf 'Copying the installed printer CA from the trusted local Bambu Studio container...\n'
docker cp "$studio:$ca_path" "$ca" >/dev/null || die "Could not copy printer.cer. Verify the Studio container name and installed CA path."
[[ -f "$ca" && ! -L "$ca" && -s "$ca" ]] || die "The installed printer CA was not a regular nonempty file."

# Only the CA obtained from the local Studio installation is trusted; never
# use the system trust store or the printer's unverified presented leaf.
trust=(-CAfile "$ca" -no-CApath -no-CAstore)
printf 'Verifying the printer TLS connection and supplied serial...\n'
if ! timeout 15 openssl s_client -connect "$ip:8883" "${trust[@]}"       -verify_hostname "$serial" -verify_return_error -showcerts       </dev/null >"$tmp/handshake.txt" 2>"$tmp/handshake.err"; then
  die "Printer TLS handshake or serial verification failed. Check its private IP, serial, network and trusted Studio CA. No certificate was saved."
fi
openssl x509 -in "$tmp/handshake.txt" -out "$leaf" || die "Unable to extract the verified peer certificate."
openssl verify "${trust[@]}" -purpose sslserver -verify_hostname "$serial" "$leaf" >/dev/null   || die "The extracted leaf failed independent CA/serial verification. No certificate was saved."

# Match the application's dedicated certificate trust setup. Detect whether
# this certificate actually needs the documented compatibility options.
pin=(-CAfile "$leaf" -no-CApath -no-CAstore -partial_chain -purpose sslserver)
openssl verify "${pin[@]}" -verify_hostname "$serial" "$leaf" >/dev/null   || die "The independently verified leaf cannot be used as a dedicated trust anchor."
hostname=true
if ! openssl verify "${pin[@]}" -verify_ip "$ip" "$leaf" >/dev/null 2>&1; then
  hostname=false
fi
legacy=false
if ! openssl verify "${pin[@]}" -x509_strict -verify_hostname "$serial" "$leaf" >/dev/null 2>&1; then
  legacy=true
fi

# Write only after all mandatory verification checks succeed. Never
# overwrite an existing, different trust anchor without operator review.
if [[ -e "$dest" || -L "$dest" ]]; then
  [[ -f "$dest" && ! -L "$dest" ]] || die "Refusing to replace a non-regular file at $dest."
  cmp -s -- "$dest" "$leaf" || die "Existing certificate differs. Review the printer/firmware change, back up the old file, and rerun."
  chmod 0644 "$dest"
  printf 'The existing verified certificate is identical; leaving its contents in place.\n'
else
  staged=$(mktemp "$appdata/.ams-touch-certificate.XXXXXX")
  cat "$leaf" >"$staged"
  chmod 0644 "$staged"
  mv -T --no-clobber -- "$staged" "$dest"
  [[ ! -e "$staged" ]] || die "Destination appeared during setup. Not replacing it."
  staged=''
fi
openssl x509 -in "$dest" -noout -fingerprint -sha256
printf '\nCertificate verified and ready: %s\n' "$dest"
printf 'In Unraid, add a read-only Path mapping:\n  Host path: %s\n  Container path: /certs/printer-ca.pem\n' "$dest"
printf '\nMQTT settings for this verified certificate:\n  AMS_MQTT_CA_FILE=/certs/printer-ca.pem\n  AMS_MQTT_TLS_VERIFY=true\n  AMS_MQTT_TLS_CHECK_HOSTNAME=%s\n  AMS_MQTT_TLS_LEGACY_CERT=auto\n' "$hostname"
printf 'Host OpenSSL strict compatibility result: legacy=%s (informational only).\n' "$legacy"
printf '\nAMS-Touch 0.2.0 tests strict TLS in its own Python/OpenSSL runtime and selects the known legacy exception only for the exact verified leaf. Verify live MQTT after Apply. No container configuration was changed.\n'
