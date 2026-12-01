# Architecture Decisions

## ADR-001: Separate domain from adapters

- context: Industrial gateway and general service logic need stable domain rules without leaking protocol details.
- decision: `domain` does not import `adapters`; `application` orchestrates both.
- tradeoff: More files and explicit translation layers, but lower coupling.
- replacement_trigger: If the project becomes a plugin platform, introduce a dedicated interface layer instead of direct adapter references.

## ADR-002: Deprecate legacy gateway facade

- context: `legacy_gateway.run()` hides timeout, alarm, and retry semantics.
- decision: Move callers to `gateway_service.start()` with explicit configuration and health reporting.
- tradeoff: Short-term migration cost for clearer runtime behavior.
- replacement_trigger: Remove the legacy facade after the sunset date once all callers migrate.

## ADR-003: Extend legacy gateway sunset to 2027-03-31

- supersedes: ADR-002 sunset date 2026-08-31
- context: The original sunset date passed while `legacy_gateway` was still in the module graph; the governance check did not compare the date with today, so the report kept saying passed.
- decision: Keep `legacy_gateway.run()` until 2027-03-31, record the date in `deprecations.json`, and fail governance once that date passes while the module still exists.
- tradeoff: Three more months of the old facade, in exchange for an expiry the gate actually enforces.
- replacement_trigger: Remove `legacy_gateway` from the module graph, or write a new ADR before extending again.
