<!-- README профиля — без YAML frontmatter (GitHub-конвенция) -->

# Profile: bankruptcy

> Legal-agent-pack profile for personal bankruptcy law (Russia). Primary code — `АПК РФ`. Primary substantive act — `ФЗ-127`.

The `bankruptcy` profile equips an AI lawyer agent for representing **individual citizens** (natural persons, including former individual entrepreneurs) in bankruptcy procedures of the Russian Federation. It covers the full cycle: intake and risk assessment, choice of procedure (out-of-court via MFC, restructuring of debts, realization of property), filing in arbitration courts, monitoring across KAD Arbitr and Fedresurs, defense from creditor challenges, and post-bankruptcy rehabilitation.

## Contents

| File | Purpose |
|------|---------|
| [`PROFILE__20260509120000-01.md`](PROFILE__20260509120000-01.md) | Domain overview: specialization, portals, registries, distinguishing features |
| [`statutes-registry__20260509120100-01.md`](statutes-registry__20260509120100-01.md) | Registry of governing norms with KILLCRITIC checks |
| [`skills.yml`](skills.yml) | Recommended skill roster (6 universal core + 6 planned bankruptcy-specific) |
| [`domain-skills/`](domain-skills/) | Placeholder folder for bankruptcy-specific skills (planned for v1.2) |
| [`examples/sample-bankruptcy-flow.md`](examples/sample-bankruptcy-flow.md) | End-to-end sample workflow from intake to post-bankruptcy |

## Key portals

- `my.arbitr.ru` — electronic filing of arbitration documents with UKEP
- `kad.arbitr.ru` — Card File of Arbitration Cases (case status, hearings, rulings)
- `fedresurs.ru` (`bankrot.fedresurs.ru`) — mandatory publication of bankruptcy notices
- `gosuslugi.ru` — out-of-court bankruptcy via MFC
- `fssp.gov.ru/iss/ip` — FSSP enforcement registry (eligibility verification)

## Status of skills

This profile **uses all 14 universal skills** from `core/skills/` without overriding them. Bankruptcy-specific skills are listed in [`skills.yml`](skills.yml) with `status: planned-v1.2` markers. Adopters who need them earlier can implement them following [`profiles/_PROFILE.template/domain-skills/_README.template__20260501203100-03.md`](../_PROFILE.template/domain-skills/_README.template__20260501203100-03.md).

See [`docs/universal-vs-specific__20260501140000-01.md`](../../docs/universal-vs-specific__20260501140000-01.md) for the universal-vs-specific split.

## Quick start (after pack install)

```bash
python3 tools/install.py --output-dir ~/Documents/my_bankruptcy_lawyer --profile bankruptcy
cd ~/Documents/my_bankruptcy_lawyer
claude
```

## Related documents

- [`docs/extending-pack__20260501203100-04.md`](../../docs/extending-pack__20260501203100-04.md) — how to extend the pack with your own skills
- [`profiles/family/`](../family/) — reference filled profile (family law) for comparison
- [Pack `README.md`](../../README.md) — pack overview
