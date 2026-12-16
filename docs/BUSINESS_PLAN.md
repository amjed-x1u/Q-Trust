# Q-TRUST business plan

**Status: draft for discussion.** This plan is a prototype's business case. Every number that is not a
measurement from this project or a cited public source is labelled **ASSUMPTION** and must be replaced with
figures from a real pilot bank or payment provider before anyone relies on it.

---

## 1. The problem

Instant QR payments settle in seconds. A fraudster who gets a victim to pay has the money gone before a
person can look at the transaction. The fraud patterns that matter here are:

- a **replaced QR sticker** at a real shop, so the money goes to the fraudster's account;
- a **social-engineering** payment, where the victim is told to pay a fine, a prize or a relative's emergency;
- an **account takeover** followed by a burst of payments from a new device;
- **mule accounts** that receive money from many victims and pass it on.

Public figures for context (see `MARKET_SOURCES.md`, checked against the articles):

- 939 billion DZD of electronic payments in 2025, up 46% on 2024 (TPE, internet and mobile payments, GIE Monétique).
- 69.3 million intra-bank QR transactions in 2025, up 19% (GIE Monétique).
- A single fraud network that targeted BaridiMob reportedly had 740 victims and about 410 million DZD in losses
  (a DGSN communiqué, reported by two outlets).

Growing volume plus a growing fraud network is the reason a banking team would pay attention. The figures
show the market is big and fraud is real; they do not show what Q-TRUST would save.

## 2. What exists today

Q-TRUST is a working prototype, not a product. What it does and does not do:

| Area | Status |
|---|---|
| Risk score and APPROVE / REVIEW / BLOCK recommendation | Built. Trained on **synthetic** data only (QR-Sim DZ). |
| Analyst queue, dispositions, decision log | Built. Runs on one machine; no bank system is connected. |
| QR integrity (signed merchant stickers, replay protection) | Built. Demo keys only. |
| Customer check before paying, scam warnings | Built. Text in four languages; the Darija text needs a native-speaker review. |
| Stress test, mule network, shared warning list, analyst assistant, merchant self-check | Built and measured on synthetic data. |
| Real bank data, real customers, real merchants | **Not present.** |
| Bank core integration, key management, audit, security review | **Not present.** |
| Regulatory approval | **Not obtained.** |

The main limit, stated in `README.md` section 9: good scores on synthetic data show the model finds the
generator's patterns. They do not prove real-world performance.

## 3. Who pays, and why

Q-TRUST's buyers are the institutions that carry the fraud loss or the cost of handling it.

| Customer | Pain | What they would buy |
|---|---|---|
| **Banks** (the paying customer's bank) | Fraud losses, analyst time, complaints | The score, the review queue, the mule watch list, the shared list |
| **Payment service providers and fintechs** that run QR payments | Losses that damage merchant trust; a fast decision is needed | An API or SDK decision in milliseconds |
| **Merchants** (shops) | A replaced sticker costs them the sale and the customer's trust | The self-check and a signed, fresh sticker |
| **Consumers** | Lost money, stress | Free checks in the payment flow, with plain warnings |

Consumers are users, not the buyer. They are the reason the product must feel simple.

**Beachhead:** one mid-sized bank or one payment provider with a real QR volume, piloting in shadow mode
(Q-TRUST scores live payments but does not hold any) for three months, then a small number of live holds.

## 4. Product and value

- **Decision for each payment:** APPROVE, VERIFY (the payee is checked again), REVIEW (a human or the customer
  confirms) or BLOCK (held for an analyst). BLOCK never moves money by itself.
- **Explanation for analysts:** the three strongest signals in plain words, plus similar past cases and a
  suggested reason (`docs/` and the analyst assistant).
- **Shared intelligence:** a consortium list of keyed account tokens, so a mule seen by one bank is visible to
  the others without sharing names or account numbers (prototype measured in the **Shared warning list** page).

Measured on synthetic data, not on real data:

| Measure | Value | Source |
|---|---|---|
| Frauds flagged (REVIEW + BLOCK), test window | 97.1% | `README.md` section 4 |
| Precision of BLOCK at 8% fraud | 96.3% | `README.md` section 4 |
| Precision of BLOCK at 0.5% fraud (a realistic rate) | 60.7% | `README.md` section 4 |
| Mule accounts found by the crowd watch list | 86% | Mule network page |
| Mule payments held with shared counts, vs. each bank alone | 89% vs. 75.5% | Shared warning list page |

The realistic-rate line is the one a bank will test first. At 0.5% fraud, about 4 of every 10 BLOCKs would be
false alarms, so a pilot must measure the real fraud rate before setting thresholds.

## 5. Business model

Three ways to charge, in order of how soon they could start:

1. **Pilot fee (first 3 to 6 months):** a fixed fee for the shadow-mode pilot and a report on what the model would
   have held. **ASSUMPTION:** a fee in the low hundreds of thousands of DZD per pilot, to be set with the bank.
2. **Per-decision fee (live):** a small charge per scored payment, billed monthly. **ASSUMPTION:** priced below
   the cost of one analyst check, so the bank saves money on every decision it does not send to an analyst.
3. **Consortium membership (later):** an annual fee for the shared list and its governance.

**Value a bank would weigh** (uses the project's own cost model in `qtrust/costs.py`, example values only):

- An analyst check costs **300 DZD** (example value in the cost page).
- A legitimate payment held costs **100 DZD** in friction (example value).
- A "was this you?" message costs **5 DZD** (example value).

These are the project's example inputs, not measured costs. A bank must replace them with its own. The cost
page already lets it do that and compares the options on its own numbers.

## 6. Costs

| Item | Basis |
|---|---|
| Team (engineering, data, a product lead, a compliance lead) | **ASSUMPTION:** size depends on the pilot; to be set in the first budget |
| Cloud hosting and model serving | **ASSUMPTION:** scales with payment volume; to be measured in the pilot |
| Security review, penetration test, key management | Required before any live data; cost to be quoted |
| Legal and regulatory work | Required before any live data; cost to be quoted |
| Data labelling and a real fraud-case feed from the bank | Needed to retrain; the bank provides the data under agreement |

No total is given here, because each line depends on the pilot's scope and the bank's terms.

## 7. Go-to-market

1. **Talk to 5 to 10 banks and payment providers** (in Algeria) about their QR fraud losses and what they measure
   today. Record their numbers. These become the first real inputs to this plan.
2. **Shadow pilot** with one partner: Q-TRUST scores live payments, holds nothing, and reports what it would have
   held, measured against the partner's confirmed fraud cases.
3. **Live holds for a small share of payments** only after the shadow results match the agreed targets and the
   partner's compliance team signs off.
4. **Merchant self-check** rolled out through the partner's merchant onboarding, since merchants are the
   people who can notice a swapped sticker first.

## 8. Milestones and go/no-go gates

| Gate | What must be true | Stop if |
|---|---|---|
| G1: Interest | 3 or more institutions confirm a QR fraud problem and share a real loss figure | None will share any figure |
| G2: Shadow pilot | The model's shadow results on the partner's data meet the agreed precision and fraud-caught targets | Precision at the partner's real fraud rate is too low to be worth an analyst's time |
| G3: Security and compliance | Security review passed; compliance sign-off for live holds | A critical finding is open |
| G4: Live | Holds reviewed weekly; false-alarm rate and customer complaints inside agreed limits | Complaints or false alarms exceed the agreed limit |

Targets for G2 are set with the partner, not in this document, because they depend on the partner's loss and
review costs.

## 9. Risks

| Risk | Mitigation |
|---|---|
| The model learned the generator's rules, not real fraud | Shadow pilot first; measure on the partner's own confirmed cases |
| False alarms at a low real fraud rate | Thresholds set on the partner's data; REVIEW is a queue, not a block |
| Fraudsters adapt once they know the signals | Retrain on new cases; the stress test lists patterns the model misses |
| Customer data or privacy harm | Shared list uses keyed tokens only; no names or amounts; a legal basis first |
| Misuse of the consortium key | The key stays inside member banks; a deployment loads a secret key, never the demo key |
| Regulatory requirements in Algeria not yet confirmed | **Open.** A legal review with the central bank's rules is the first task before any live pilot |
| A bank or a regulator sees BLOCK as an automatic decision | BLOCK is a hold for review; the design never moves money |

## 10. What the team needs next

1. Confirm the regulatory path with counsel (open question 1).
2. Get real loss and fraud figures from 1 partner under an NDA (open question 2).
3. Replace the example costs in the cost page with the partner's own (open question 3).
4. Security review and key management plan (open question 4).
5. Decide who owns the BLOCK decision and the REVIEW queue's staffing (`README.md` section 10).

## 11. Open questions for the team

1. Which regulator and which rules govern QR holds and the shared list in Algeria?
2. What is the real QR fraud rate and loss at the first partner?
3. What do analysts cost per case, and how many cases per day can one analyst handle?
4. Who hosts the service, and where does data stay?
5. Does the first partner accept a shadow pilot with no holds?

---

*This plan uses only synthetic data and public figures. It is not financial advice and contains no investment
figures. Replace every ASSUMPTION before presenting it outside the team.*
