# Conjunction Expressions

Conditions are numbered in document order, starting at `1`. The `<conjunctionExpression>` uses those numbers in prefix notation.

For six conditions grouped as two entity-type checks, two principal checks, and two tag checks:

```xml
<conjunctionExpression>(AND (OR 1 2) (AND 3 4) (AND 5 6))</conjunctionExpression>
```

**Normal builder-compatible `DATACLOUD` mode:** the top-level operator must be `AND`. Never emit a bare top-level `(OR 1 2)` — the UI treats it as `// ERROR: Unsupported rule!` and silently drops the rule — and never emit a bare top-level condition index for a tag/classification, permission, record-field or dataspace condition (e.g. `3` instead of `(AND 3)`), which crashes the builder — a lone permission or tag condition is still wrapped. **The one exception** is a solitary entity-type condition: `ENTITYTYPE IS FIELD` in an FLS or Transform rule (see `examples/FieldReadDeny` and `examples/LastCharactersFieldMasking`), or `ENTITYTYPE IS OBJECT` in the objects-only OLS variant (`(AND 1 (AND 2))`, see `policy-shapes.md`). The builder persists both bare, and the server normalizes an authored `(AND 1)` around a lone entity-type condition to bare `1`. The `OBJECT`/`FIELD` pair in OLS is still an `(OR 1 2)` group. `OR` is allowed only inside a single section's local group, never as (or at) the top level. Wrap every local group under a top-level `AND`: `(AND (OR 1 2))`, `(AND 3)`. See `ui-compatibility.md` for the full non-round-trip checklist.

**Confirmed API-only or `ALL` mode:** validate prefix syntax and complete, one-time index coverage, but preserve the requested conjunction semantics. Do not rewrite a valid API-only expression solely to meet the Policy Builder grouping contract.

FLS deny (field-only) with three alternative tags and a permission exemption — bare `ENTITYTYPE` (1), tag group (2-4), permission group (5):

```xml
<conjunctionExpression>(AND 1 (OR 2 3 4) (AND 5))</conjunctionExpression>
```

The permission exemption is a `CONTAINS_NONE` `ASSIGNED_PERMISSIONS_PATH` condition inside `when`, never an `UNLESS`. Leaving it as a bare `5` saves and deploys but the builder cannot open the policy.

A data-space gate is a two-condition group nested once more, as the builder saves it: FLS deny with a data-space gate (2-3) and alternative tag/classification (4-5):

```xml
<conjunctionExpression>(AND 1 (OR (AND 2 3)) (OR 4 5))</conjunctionExpression>
```

Construction:

1. Number every `<conditions>` element from top to bottom.
2. Build each local group using those numbers.
3. In normal builder-compatible `DATACLOUD` mode, combine the groups with the top-level `AND` operator — never a bare top-level `OR` or a bare index. In confirmed API-only or `ALL` mode, preserve the requested valid expression.
4. Check that every referenced number exists exactly once in the intended expression.

Do not renumber conditions after changing their order without updating the expression.

An `EXISTS` resource expression can contain nested `policyRuleDefinitionCondition` elements. Its `whereClauseConjunction` has a separate one-indexed namespace. For one nested condition, use `<whereClauseConjunction>1</whereClauseConjunction>` exactly as preserved by the semantic `ExistsJoinRLS` example.
