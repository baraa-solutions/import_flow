---
name: ai-config-layout
description: Where to verify current assistant rules, skill mirrors and historical audit decisions
metadata:
  type: project
---

- Read [AGENTS.md](../../../AGENTS.md) for the current rule owners and skill locations.
  Refer to sections in the dedicated rule files. The index has no numbered policy sections.
- Check [CLAUDE.md](../../../CLAUDE.md) for imports and `.claude/settings.json` for the lead and hooks.
  Use `python .agents/scripts/check_ai_config.py` to verify links and shared skills.
- For customs calculations verify [domain rules](../../../.agents/rules/DOMAIN_RULES.md) against
  `modules/customs_tariff/service.py`. Historical audit findings can already be fixed.
- [The 2026-10-05 audit](../../../docs/plans/ai-config-audit.md) records earlier decisions.
  A reviewer recommendation alone does not authorize editing protected configuration.
