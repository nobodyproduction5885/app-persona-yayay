# YAYAY Character Studio · Current scope

Develop fictional characters, dialogue and portrayals with a character engine and studio.

The character engine, studio and Python application have separate setup steps. Run the engine compiler from the engine directory. Start with invented characters.

## Validation boundaries

Start with the [source instructions](../README.md) and the [example or implementation](../engine/tests/ai-video.test.mjs). Compare the observed result with the expected behavior before relying on it.

Python dependencies and the studio build use separate environments. Run `pnpm --dir studio run build` for the frontend after checking the engine.

Run `python scripts/check-public-source.py` with Python 3.10 or later for an offline link and inventory check. It does not install dependencies, start a service or validate application behavior.

## Roadmap and limits

The status labels below come from source or project notes. A TODO records an idea without a delivery date or commitment.

- **Source TODO** · Surface read-only indicators for system-managed roles once automated onboarding assigns moderators based on persona achievements. [Source](../src/collectives/forms.py)
- **Source TODO** · Introduce bulk role updates via async tasks so large collectives do not need to execute dozens of synchronous requests when onboarding a cohort. [Source](../src/collectives/views.py)
- **Source TODO** · Add PersonaFeedAdmin customizations (e.g., readonly_fields, inlines) if needed. [Source](../src/home/admin.py)
- **Source TODO** · Add ChatFeedAdmin customizations (e.g., moderation actions) if needed. [Source](../src/home/admin.py)
- **Source TODO** · Add ImageFeedAdmin customizations (e.g., image preview) to improve admin UX. [Source](../src/home/admin.py)
- **Source TODO** · Add PromptsFeedAdmin customizations (e.g., filtering by persona or prompt type). [Source](../src/home/admin.py)
- **Source TODO** · Implement merge logic: combine Attribute instances, update related Skills/Levels, and handle conflicts. [Source](../src/leveling/admin.py)
- **Source TODO** · Support configurable experience thresholds per skill so live events can temporarily accelerate progression without code changes. [Source](../src/leveling/models.py)
- **Source TODO** · Capture per-source attribution (web, mobile, API) for metrics updates so anomaly detection can flag suspicious spikes by channel. [Source](../src/metrics/models.py)
- **Source TODO** · Expand the leaderboard with time-window filtering once rolling analytics snapshots become available from the pipeline. [Source](../src/metrics/views.py)
- **Source TODO** · Capture additional localisation preferences (e.g., language, working hours) when the onboarding questionnaire is expanded further. [Source](../src/personas/models.py)
- **Source TODO** · Surface live quests and streak bonuses once the rewards service exposes its public API. [Source](../src/transactions/views.py)
- **Unverified** · The pnpm wrapper is unverified. [Source](../engine/tests/ai-video.test.mjs)

## Reporting results

Record the commit, operating system, tool versions, exact command and observed output. Distinguish source checks from interactive use, installation and release qualification. Mark checks that require unavailable inputs as unverified.
