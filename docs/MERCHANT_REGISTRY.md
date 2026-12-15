# Merchant registry (local demonstration)

File: `registry/merchants.json`. Implemented in `merchant_registry.py`, separate from QR decoding and from the
risk model.

**Every merchant in the registry is fictional.** Names carry "(fictive)" and recipient accounts use the
`DEMO-ACC-` prefix. They are not registered businesses and do not correspond to real bank accounts.

## Demonstration merchants

| ID | Name | Status | Keys | Purpose |
|---|---|---|---|---|
| MER-DZ-0001 | Épicerie Démo Alger (fictive) | active | demo-k1 active | Normal case |
| MER-DZ-0002 | Café Démo Oran (fictif) | active | demo-k1 active | Second normal merchant |
| MER-DZ-0003 | Pharmacie Démo Constantine (fictive) | inactive | demo-k1 active | Inactive merchant |
| MER-DZ-0004 | Librairie Démo Annaba (fictive) | revoked | demo-k1 active | Revoked merchant |
| MER-DZ-0005 | Boutique Démo Tlemcen (fictive) | active | demo-k1 **revoked**, demo-k2 active | Revoked signing key |

## Record format

```json
{
  "merchant_id": "MER-DZ-0001",
  "display_name": "Épicerie Démo Alger (fictive)",
  "recipient_account": "DEMO-ACC-0001",
  "status": "active",            // active | inactive | revoked
  "metadata": {...},
  "keys": [{"kid": "demo-k1", "alg": "Ed25519", "public_key": "...", "status": "active"}]
}
```

* `status` decides whether a merchant's QRs are accepted. Inactive gives `MERCHANT_INACTIVE`; revoked gives
  `MERCHANT_REVOKED`.
* Each key has its own `status`. A revoked key gives `REVOKED_KEY`.
* The file never contains private keys. `public_key` is filled in by local provisioning.

## Provisioning

On first use, `provision_demo_keys` creates a private key file `local_keys/<merchant>__<kid>.pem` and writes its
public half to the registry. If the private file is present, the registry is updated to match it. Provisioning
is idempotent.

## Limits

* Registry changes are made by editing the JSON file. There is no administration interface and no audit log of
  changes.
* A real registry would be maintained by the payment operator under its own governance. This file is a demonstration.
