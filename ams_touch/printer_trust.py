"""Enroll genuine Bambu printer TLS trust via a pinned public manufacturer CA bundle."""
import hashlib
import ipaddress
import os
import re
import socket
import ssl
import stat
from pathlib import Path

# Original, public CA bundle from resources/cert/printer.cer in Bambu Studio
# commit 9d78c04efd9d0bb9354c1b7ee547a291c5d9f50e; see THIRD_PARTY.md.
CA_BUNDLE=Path(__file__).parent/'certificates'/'bambu-printer-ca.pem'
CA_SHA256='36f2bcee347ec7adce719b5fd350099591a4d3d0ec4e039c7019890d78e152a0'
PRIVATE_NETWORKS=tuple(ipaddress.IPv4Network(n) for n in ('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16'))

def vendor_context():
    data=CA_BUNDLE.read_bytes()
    if hashlib.sha256(data).hexdigest()!=CA_SHA256:
        raise ValueError('Bundled printer CA integrity check failed. Update AMS-Touch from a trusted source.')
    # Do not import the system CA store or accept a remote certificate as its own CA.
    context=ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.minimum_version=ssl.TLSVersion.TLSv1_2
    pem=data.decode('ascii')
    context.load_verify_locations(cadata=pem)
    expected={ssl.PEM_cert_to_DER_cert(x) for x in re.findall(
        r'-----BEGIN CERTIFICATE-----.*?-----END CERTIFICATE-----',pem,re.S)}
    # Reject runtimes that inject unrelated CA roots even into a blank SSLContext.
    if len(expected)!=5 or set(context.get_ca_certs(binary_form=True))!=expected:
        raise ValueError('Unexpected printer trust anchors in the TLS runtime. Update AMS-Touch from a trusted source.')
    context.verify_flags |= ssl.VERIFY_X509_STRICT
    return context

def peer_certificate(context,host,serial):
    # TLS handshake only. The access code is never accepted by this function.
    with socket.create_connection((host,8883),timeout=5) as sock:
        with context.wrap_socket(sock,server_hostname=serial) as peer:
            cert=peer.getpeercert(binary_form=True)
            if not cert:
                raise ValueError('Printer did not provide a certificate.')
            return cert

def store_leaf(data_dir,cert):
    """Content-addressed pin; never overwrite an existing distinct certificate."""
    fingerprint=hashlib.sha256(cert).hexdigest()
    path=Path(data_dir)/('mqtt-printer-'+fingerprint+'.pem')
    expected=ssl.DER_cert_to_PEM_cert(cert).encode('ascii')
    try:
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o600)
    except FileExistsError:
        fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
        with os.fdopen(fd,'rb') as f:
            if not stat.S_ISREG(os.fstat(f.fileno()).st_mode) or f.read(len(expected)+1)!=expected:
                raise ValueError('Stored printer certificate does not match its verified fingerprint.')
    else:
        try:
            with os.fdopen(fd,'wb') as f:
                os.fchmod(f.fileno(),0o600)
                f.write(expected)
                f.flush()
                os.fsync(f.fileno())
        except BaseException:
            path.unlink(missing_ok=True)
            raise
    return str(path)

def enroll_printer(host,serial,data_dir):
    """Independently authenticate a new printer before pinning its public leaf."""
    try:
        address=ipaddress.IPv4Address(host)
    except ipaddress.AddressValueError:
        raise ValueError('Enter the printer private IPv4 address.') from None
    if not any(address in network for network in PRIVATE_NETWORKS) or not re.fullmatch(r'[A-Za-z0-9]{8,40}',serial):
        raise ValueError('Enter the printer private IPv4 address and exact serial number.')
    try:
        ctx=vendor_context()
        try:
            cert=peer_certificate(ctx,str(address),serial)
        except ssl.SSLCertVerificationError as exc:
            if getattr(exc,'verify_message','')!='CA cert does not include key usage extension':
                raise
            # Known legacy Bambu chain extension failure. Still validate the full
            # chain against the pinned Bambu CA, certificate time and serial.
            # Never disable CERT_REQUIRED or hostname verification.
            ctx.verify_flags &= ~ssl.VERIFY_X509_STRICT
            cert=peer_certificate(ctx,str(address),serial)
        return store_leaf(data_dir,cert)
    except ssl.SSLCertVerificationError:
        raise ValueError('Printer certificate or serial did not verify against the bundled Bambu CA. Check the IP and serial, or update AMS-Touch. Use the advanced independently verified certificate option only if needed.') from None
    except ssl.SSLError:
        raise ValueError('Printer TLS connection failed. Verify printer connectivity and firmware support; TLS verification was not disabled.') from None
    except OSError:
        raise ValueError('Could not reach the printer TLS port 8883 or save its verified certificate. Check the local network and appdata.') from None
