import base64
import sys

try:
    from cryptography.hazmat.primitives.asymmetric.x25519 import (
        X25519PrivateKey,
        X25519PublicKey,
    )
    import cryptography
except Exception as exc:
    print("FAIL: import cryptography: " + repr(exc))
    sys.exit(1)

print("cryptography version: " + cryptography.__version__)

fails = 0

def check(name, ok, detail=""):
    global fails
    status = "OK" if ok else "FAIL"
    print(status + ": " + name + ("" if not detail else " | " + detail))
    if not ok:
        fails += 1

# 1) Key generation, public key base64, raw length = 32
priv = X25519PrivateKey.generate()
raw = priv.public_key().public_bytes_raw()
b64 = base64.b64encode(raw).decode("ascii")
check("gen pub base64", len(raw) == 32, b64)

# 2) RFC 7748 5.2 vector 1: scalar u=0x...a5, raw exchange via peer public key
scalar_a5 = bytes.fromhex("a546e36bf0527c9d3b16154b82465edd62144c0ac1fc5a18506a2244ba449ac4")
peer_u = bytes.fromhex("e6db6867583030db3594c1a424b15f7c726624ec26b3353b10a903a6d0ab1c4c")
expected = bytes.fromhex("c3da55379de9c6908e94ea4df28d084f32eccf03491c71f754b4075577a28552")
shared = X25519PrivateKey.from_private_bytes(scalar_a5).exchange(X25519PublicKey.from_public_bytes(peer_u))
got_b64 = base64.b64encode(shared).decode("ascii")
exp_b64 = base64.b64encode(expected).decode("ascii")
check("RFC7748 5.2 vector1", shared == expected, "got=" + got_b64 + " exp=" + exp_b64)

# 3) RFC 7748 6.1 DH vector: Alice/Bob
alice_priv = bytes.fromhex("77076d0a7318a57d3c16c17251b26645df4c2f87ebc0992ab177fba51db92c2a")
alice_pub = bytes.fromhex("8520f0098930a754748b7ddcb43ef75a0dbf3a0d26381af4eba4a98eaa9b4e6a")
bob_priv = bytes.fromhex("5dab087e624a8a4b79e17f8b83800ee66f3bb1292618b6fd1c2f8b27ff88e0eb")
bob_pub = bytes.fromhex("de9edb7d7b7dc1b4d35b61c2ece435373f8343c85b78674dadfc7e146f882b4f")
k_expected = bytes.fromhex("4a5d9d5ba4ce2de1728e3bf480350f25e07e21c947d19e3376f09b3c1e161742")
k_alice = X25519PrivateKey.from_private_bytes(alice_priv).exchange(X25519PublicKey.from_public_bytes(bob_pub))
k_bob = X25519PrivateKey.from_private_bytes(bob_priv).exchange(X25519PublicKey.from_public_bytes(alice_pub))
check("RFC7748 6.1 alice pub len32", len(base64.b64decode(base64.b64encode(alice_pub))) == 32)
check("RFC7748 6.1 shared K", k_alice == k_expected and k_bob == k_expected,
      "b64=" + base64.b64encode(k_alice).decode("ascii"))

# 4) Self-check: generated Alice/Bob, both shared secrets equal
sa = X25519PrivateKey.generate()
sb = X25519PrivateKey.generate()
ka = sa.exchange(sb.public_key())
kb = sb.exchange(sa.public_key())
check("selfcheck shared equal", ka == kb and len(ka) == 32,
      base64.b64encode(ka).decode("ascii"))

print("RESULT: " + ("ALL OK" if fails == 0 else "FAIL (" + str(fails) + ")"))
sys.exit(0 if fails == 0 else 1)
