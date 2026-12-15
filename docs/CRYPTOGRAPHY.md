# Cryptographic process and key management

## What is verified

For each QR, the integrity layer:

1. recomputes the canonical body (see [QR_PAYLOAD_SCHEMA.md](QR_PAYLOAD_SCHEMA.md)) from the decoded fields,
2. looks up the merchant in the registry and the key identified by `kid`,
3. checks that the key belongs to that merchant and is `active`,
4. verifies the Ed25519 signature `sig` over the canonical body with the registered public key
   (`cryptography`'s `Ed25519PublicKey.verify`).

A signature that does not verify gives `INVALID_SIGNATURE`. A boolean flag inside the payload is never used as
evidence of authenticity.

Checking the signature also detects tampering with any signed field, including the recipient, the amount, the
merchant ID and the merchant name. Recipient and name mismatches against the registry are reported as separate
checks, so the explanation is specific, and the signature check still runs.

## Algorithm and parameters

* Ed25519 (RFC 8032) via the `cryptography` package.
* Public keys: raw 32 bytes, base64url in the registry.
* Signatures: 64 bytes, base64url (86 characters).

Note on the signature encoding: 86 base64url characters carry 516 bits for 512 bits of signature. The last
character therefore has 4 unused bits. Altering only that character can leave the decoded signature unchanged.
The attack simulation alters a middle character for this reason, and a test checks that the change matters.

## Key management (prototype limits)

| Item | Prototype behaviour | Production would need |
|---|---|---|
| Key generation | Local, on first use (`merchant_registry.provision_demo_keys`) | HSM or managed KMS, documented key ceremony |
| Private key storage | Unencrypted PKCS#8 PEM in `local_keys/` | Hardware-backed storage, access control, no plaintext on disk |
| Private key exposure | Never returned by any API or page; the registry holds public keys only | Same, plus audit of signing operations |
| Key rotation | A merchant may have several keys; a revoked key is refused | Rotation policy, overlap period, revocation lists |
| Key distribution | Registry file read by the verifier | Trusted, authenticated registry with change control |
| Release package | `local_keys/` is excluded from every ZIP | Same, and secrets scanning in CI |

**Private keys are demonstration keys. They protect nothing real.** Anyone with access to `local_keys/` can
issue QR codes that this prototype will accept. That is acceptable for a classroom demonstration and is not
acceptable for any real use.

The registry records public keys after provisioning. Provisioning makes each registry public key match the
private key file that exists on that machine, so a copied registry is re-provisioned instead of failing with a
missing key.

## What the signature proves, and what it does not

It proves that the payload was signed by the private key matching a registered demonstration public key, and that
the signed fields have not changed since. It does **not** prove that the merchant is real, that the payment is
safe, that the money will arrive, or that the recipient account is controlled by the merchant.
