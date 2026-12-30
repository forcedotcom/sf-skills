# Condition Templates

Use these templates only after resolving the reference values in the target org.

## Entity Type

```xml
<conditions>
    <clause>WHEN</clause>
    <operator>IS</operator>
    <policyRuleValueSet>
        <valueText>OBJECT</valueText>
    </policyRuleValueSet>
    <resourcePath>ENTITYTYPE</resourcePath>
</conditions>
```

For a UI-renderable object-level OLS policy, the entity-type section is either the `OBJECT`/`FIELD` pair OR'd together, or a lone `OBJECT` condition (the objects-only variant); an ANY-scope field-only GOVERNANCE allow uses a lone `FIELD` condition. See the OLS section in `policy-shapes.md` and the entity-type discriminator rule in `ui-compatibility.md`. A prior observation indicates the policy can persist without an entity-type section, but that does not establish runtime enforcement; the shape is reported to crash Policy Builder on open. Do not claim UI compatibility or runtime enforcement for it. FLS/masking policies use `FIELD` only — do not add an `OBJECT` condition for those.

## Standard Tag

```xml
<conditions>
    <clause>WHEN</clause>
    <operator>CONTAINS_ANY</operator>
    <policyRuleValueSet>
        <valueReference>EXACT.STANDARD.TAG.NAME</valueReference>
        <valueReferenceType>STANDARD_TAG</valueReferenceType>
    </policyRuleValueSet>
    <resourcePath>TAG</resourcePath>
</conditions>
```

## Standard Classification

```xml
<conditions>
    <clause>WHEN</clause>
    <operator>CONTAINS_ANY</operator>
    <policyRuleValueSet>
        <valueReference>EXACT.STANDARD.CLASSIFICATION.NAME</valueReference>
        <valueReferenceType>STANDARD_CLASSIFICATION</valueReferenceType>
    </policyRuleValueSet>
    <resourcePath>CLASSIFICATION</resourcePath>
</conditions>
```

## Custom Permission

```xml
<conditions>
    <clause>WHEN</clause>
    <operator>CONTAINS_ANY</operator>
    <policyRuleValueSet>
        <valueReference>EXACT_CUSTOM_PERMISSION_DEVELOPER_NAME</valueReference>
        <valueReferenceType>CUSTOM_PERMISSION</valueReferenceType>
    </policyRuleValueSet>
    <principalPath>ASSIGNED_PERMISSIONS_PATH</principalPath>
</conditions>
```

## Principal Scalar Attribute

Use the complete `principalExpression` template in `principal-expression.md`. Its right-side comparison is normally `<valueText>...</valueText>`.

For FLS or masking, instantiate the Entity Type template once with `FIELD`. For OLS, instantiate it twice, first with `OBJECT` and then with `FIELD`, or once with `OBJECT` for the objects-only variant. An ANY-scope field-only allow uses a lone `FIELD` condition; a FIELD-scope allow also uses `FIELD` but has a distinct `resourceScopeType` and action pairing (see `policy-shapes.md`).

## Data Space

Two conditions, used together; see `policy-shapes.md` "Data space gate" for grouping. `{DATASPACE_SCOPE_ID}` is the `DataSpaceScope` Id from `reference-resolution.md`. Do not add a `<valueReferenceType>`.

```xml
<conditions>
    <clause>WHEN</clause>
    <contextPath>SESSION_DATASPACE</contextPath>
    <operator>EQUALS</operator>
    <policyRuleValueSet>
        <valueReference>{DATASPACE_SCOPE_ID}</valueReference>
    </policyRuleValueSet>
</conditions>
<conditions>
    <clause>WHEN</clause>
    <operator>CONTAINS_ANY</operator>
    <policyRuleValueSet>
        <valueReference>{DATASPACE_SCOPE_ID}</valueReference>
    </policyRuleValueSet>
    <resourcePath>OBJECT_DATASPACE</resourcePath>
</conditions>
```

## RLS Record Field Equals Principal Attribute

Use this template in normal author mode whenever the request compares a resource field to the requesting principal's own attribute (for example, "records where `OwnerDepartment` matches the user's `Department`"). `SCALAR_ATTRIBUTE` is a confirmed, deployable, Policy Builder-compatible principal path for this comparison, per DG UI source (this is how the builder itself authors the condition, not established by a per-shape round-trip).

```xml
<conditions>
    <clause>WHEN</clause>
    <operator>EQUALS</operator>
    <principalExpression>
        <soqlTarget>
            <select>EXACT_USER_FIELD</select>
        </soqlTarget>
        <type>SOQLTARGETLISTEXPR</type>
        <version>1</version>
    </principalExpression>
    <resourcePath>RECORDFIELD</resourcePath>
    <valueDomain>EXACT_DMO:EXACT_FIELD</valueDomain>
    <valuePrincipalPath>SCALAR_ATTRIBUTE</valuePrincipalPath>
</conditions>
```

This shape has a resource path, a principal expression, a value domain, and a value principal path. Resolve all three API names in the target org before generating XML.
