| Previous chapter | Next chapter |
|:---|---:|
| [Semantic layer](070-semantic-layer.md) | [Production release](090-production-release.md) |

---

**Table of contents**

- [What is a snapshot?](#what-is-a-snapshot%3F)
- [Build snapshots on sources (not models)](#build-snapshots-on-sources-(not-models))
  - [Recommended pattern](#recommended-pattern)
  - [Use ephemeral model to clean or transform data before snapshotting](#use-ephemeral-model-to-clean-or-transform-data-before-snapshotting)
  - [Allowed exceptions (use sparingly)](#allowed-exceptions-(use-sparingly))
- [Prioritize timestamp strategy](#prioritize-timestamp-strategy)
  - [strategy: timestamp (preffered)](#strategy%3A-timestamp-(preffered))
  - [strategy: check (only when needed)](#strategy%3A-check-(only-when-needed))
- [Uniqueness of the snapshot key is critical](#uniqueness-of-the-snapshot-key-is-critical)
- [Materialize snapshots in a dedicated schema](#materialize-snapshots-in-a-dedicated-schema)
- [Understand change frequency (business + ingestion + dbt schedule)](#understand-change-frequency-(business-%2B-ingestion-%2B-dbt-schedule))
  - [Required actions](#required-actions)
- [Naming convention](#naming-convention)
- [Quick review checklist](#quick-review-checklist)

---

This page describes how we design, name, schedule, and validate **dbt snapshots** so they are reliable, auditable, and easy to maintain.

# What is a snapshot?

A **snapshot** captures and preserves historical versions of rows over time (Slowly Changing Dimension style), so you can answer questions like:

- “What did this record look like last week?”
- “When did attribute X change?”
- “Which values were effective on a given date?”

Snapshots produce a table with dbt-managed metadata columns (e.g., `dbt_valid_from`, `dbt_valid_to`, etc.) that represent the record’s validity window.

# Build snapshots on sources (not models)

**Snapshots should be created on top of `source()` relations**, not on top of transformed models.

**Why this matters**
- Snapshots are about **capturing raw change events** as close to the origin as possible.
- Transformations can:
  - hide changes (e.g., coalescing, trimming, standardization)
  - introduce instability (joins/filters can cause record churn)
  - change keys or values over time in a way that is unrelated to the source system

## Recommended pattern
- Snapshot from `source('system', 'table')`
- Then build downstream models from the snapshot result (e.g., dimensions, facts)

## Use ephemeral model to clean or transform data before snapshotting

If you need to clean or transform your data before snapshotting, create an ephemeral model that applies the necessary transformations. Then, reference this model in your snapshot configuration. This approach keeps your snapshot definitions clean and allows you to test and run transformations separately.

## Allowed exceptions (use sparingly)
Snapshot a model **only when it makes sense**, for example:
- You need to snapshot a *business-ready entity* that only exists after a stable transformation (e.g., a “golden record” entity).
- You want to snapshot a curated set of columns that are intentionally standardized, **and the transformation is stable and deterministic**.
- You have a complex source pattern (multiple input tables) and the model represents a stable, contract-like entity.

**If you snapshot a model:**
- Document why the model is stable enough to snapshot
- Ensure upstream transformations do not cause unnecessary row churn

# Prioritize timestamp strategy

## strategy: timestamp (preffered)
Use this when the source contains a reliable “last updated” column (e.g., `updated_at`, `last_modified_ts`).

**Benefits**
- More efficient than hashing many columns
- Clear semantics: change detection is driven by source change timestamp
- Less false positives (when implemented correctly)

**Requirements**
- `updated_at` must change whenever tracked attributes change
- `updated_at` must be stable and correctly populated by the upstream system

## strategy: check (only when needed)
Use check strategy when:
- There is no reliable `updated_at`
- or the timestamp is not updated consistently

If you use `check`:
- Keep `check_cols` minimal (only columns that matter)
- Avoid volatile columns (ingestion timestamps, load IDs, etc.)

# Uniqueness of the snapshot key is critical

The `unique_key` defined in the snapshot **must be truly unique** in the underlying relation being snapshotted.

If it’s not unique, snapshots may:
- produce incorrect history
- overwrite validity windows
- create unexpected duplicates
- become non-deterministic

> Add a **`unique` and `not_null` tests on the key at the source level**, *before* snapshotting.

# Materialize snapshots in a dedicated schema

All snapshot output tables go into a separate schema named `snapshots`:
- keeps history tables separated from marts
- simplifies grants, retention policies, and discovery
- makes lineage and governance clearer

# Understand change frequency (business + ingestion + dbt schedule)

You must understand how frequently the data can change to avoid losing historical values. Snapshots only capture changes that are visible when the snapshot runs. If changes happen multiple times between snapshot runs, you may miss intermediate values.

## Required actions

Consult business/system owners:
- How often can key attributes change?
- Are multiple changes per day possible?
- Is “effective time” important for analytics or audit?

Align three schedules:
- Source extraction cadence (e.g., Fivetran sync frequency)
- Snapshot run cadence (dbt schedule)
- Expected data change cadence (business reality)

# Naming convention

Snapshot must be defined in YML configuration file and the file must follow:
- File name: `<entity>_snapshot.yml`
- Snapshot name (inside file): `<entity>_snapshot` (match file for clarity)
    - Examples (`customer_snapshot.yml`, `product_snapshot.yml`)

# Quick review checklist

- [ ] Snapshot built on `source()` (or exception documented)
- [ ] Strategy is `timestamp` unless justified otherwise
- [ ] `unique_key` is correct and proven unique
- [ ] Source has `unique` + `not_null` tests on the key
- [ ] Snapshot target schema is `snapshots`
- [ ] Snapshot is defined in a YML configuration file (not in legacy SQL file)
- [ ] Snapshot schedule aligns with ingestion + business change frequency
- [ ] File is named `<entity>_snapshot.yml`
- [ ] Snapshot query is deterministic and avoids joins/volatile cols
- [ ] Documentation added (grain, strategy reasoning, change frequency)

---

| Previous chapter | Next chapter |
|:---|---:|
| [Semantic layer](070-semantic-layer.md) | [Production release](090-production-release.md) |
