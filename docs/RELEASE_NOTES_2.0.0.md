# TQ2 2.0.0

The project's new name is **TQ2** (it was Q-Trust). This is the final version of the prototype.

## What changed

- **Name and logo.** Every page, message, document and test now says TQ2. The new logo, a red and black T
  with a white swoosh, is in the sidebar (`ui/assets/tq2_logo.png`) and in the browser tab
  (`ui/assets/tq2_icon.png`). The version, 2.0.0, shows under the name in the sidebar.
- **Admin view.** Soft neumorphic surfaces on one grey ground, with red kept for what matters now.
- **Dashboard.** Its own address, `/dashboard`, so a bookmark or a refresh keeps the admin view. It has an
  "AI decision agent" panel with the active engine and its latest verdict.
- **Streamlit Cloud.** `requirements.txt` pins `streamlit==1.68.0`, the version the styles are written for.

## What did not change

- The Python package is still `qtrust`, and the settings are still `QTRUST_*` (for example `QTRUST_AUDIT_KEY`),
  so existing deployments and their secrets keep working.
- The signed QR format is still `QTRUST1` and `QTRUST1-S`, so stickers printed before the rename still verify.
- The model files in `model/` are unchanged; their old name is shown as TQ2 when they are read.
- The Flask API keeps the same endpoints and fields.

## Limits

The model is trained on synthetic data (QR-Sim DZ), not on real Algerian transactions. APPROVE, REVIEW and
BLOCK are recommendations for a human analyst.
