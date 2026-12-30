# Experience Site UI review

Read this reference during Phase 4a after selecting an entry with `status: "ready"`. Use the section that matches the entry's `uiFramework`: `aura` or `ui-bundle`.

## Aura sites (`uiFramework: "aura"`)

### Site source

Use the selected inventory entry's `uiRoots` and metadata evidence. Inspect its `experiences/<bundle>/routes` and `views` JSON files to identify rendered journeys and top-level component references.

The inventory identifies supported Aura view structure from `forceCommunity:` or `siteforce:` component references, or a view-referenced local Aura component. Legacy LWR view components in `community_builder:`, `community_layout:`, or `community_login:` are unsupported.

### Component and server-call tracing

Aura Experience Sites can use both LWC and Aura components.

Traverse standard layout and component nodes, including `forceCommunity:` and `siteforce:` references, through their regions and child components. Resolve referenced custom components from `lwc/` and `aura/` across the project's package directories, then follow their component composition, handlers, and data access. Skip unrelated components.

For each view, cover its UI flows, including initial data loading, searches, detail views, forms, and multi-step actions. In LWCs, inspect `@wire` adapters, reactive parameters, and imperative calls. In Aura components, follow markup event handlers, controllers, helpers, and server actions. Consult Salesforce documentation for unfamiliar adapters.

As you reach each server operation, record its inputs, outputs, filters, and behavior in Phase 4a's UI operation inventory. Include simple data queries and writes without filtering by complexity.

## MFW (Multi-Framework) UI-bundle sites (`uiFramework: "ui-bundle"`)

A UI-bundle site is a DigitalExperienceBundle whose `sfdc_cms__site/*/content.json` sets `appContainer: true` and an `appSpace` that names a `uiBundles/<name>/` UI bundle with `<target>Experience</target>`. MFW means Multi-Framework: the UI is a web app in any supported framework (React, Vue, Angular, and others). There are no Aura views or routes JSON. Identify the framework from `package.json` dependencies and the entry file before tracing, and apply that framework's routing and data-loading conventions. The patterns below are framework-neutral; examples use React names.

### Site source

Start from the entry's `uiRoots` (`uiBundles/<name>/src`). Skip `node_modules`, `dist`, build output, tests, and `.d.ts` files. For Vue, read `<script>` blocks in `.vue` files; for Angular, read services and component classes. Find the router (for example React Router `routes.tsx` / `createBrowserRouter`, Vue Router `createRouter`, Angular `Routes` arrays) and list every page and its guards. Record route guards that change who reaches a page (signed-in only, contact required, guest-allowed), because a tool must not offer an operation the site withholds from that user.

### Server-call tracing

Follow each page into its components, hooks or composables, services, and API modules. Record one inventory row per distinct operation. Look for these patterns, and treat any other `@salesforce/*` SDK call the same way:

- **GraphQL through the data SDK:** `createDataSDK()`, then either `data.graphql.query({ query, variables })` and `data.graphql.mutate({ … })` (`@salesforce/platform-sdk`) or the older `sdk.graphql?.(query, variables)`, often behind a wrapper such as `executeGraphQL`. Resolve the query text from `.graphql?raw` imports, `gql` tags, or inline strings, including fragments. Queries under `uiapi { query { … } }` are reads; record the object, selected fields, `where`, `orderBy`, `first`, and any `aggregate`/`groupBy`. Mutations under `uiapi { … }` (for example `<Object>Create`, `<Object>Update`, `<Object>Delete`) are writes; record input fields.
- **UI API record helpers:** record helpers such as `createRecord` from `@salesforce/ui-bundle/api`. Record the object and field map.
- **Apex REST:** `sdk.fetch?.("/services/apexrest/…")` or `fetch` to `/services/apexrest/…`. Resolve the matching `@RestResource` class and its HTTP methods in the project, and trace what each method reads or writes. Note whether the class is `with sharing` / user mode or runs in system mode.
- **Current user context:** `getCurrentUser`, user-info hooks, or a User → Contact → Account lookup. Record how the UI scopes data to the signed-in user (owner filter, AccountId filter, sharing-set assumption). Tools receive no client-side filter, so the backing action must enforce the same scope server-side.
- **Client-only state:** `localStorage`, feature flags, and pure calculations are not server operations; note them only if they change which server call runs.

### Access assumptions to carry into binding

Single-page apps in any framework often rely on client-side filters and route guards. For each inventory row, note what the UI assumes about access, so 4c's [access check](tool-bindings.md#access-check-for-write-tools) can confirm the site user really has it:

- Which records the user sees (ownership, sharing sets on Account/Contact lookups, sharing rules, guest rules).
- Which fields the UI writes, and whether a trigger, Flow, or system-mode Apex also sets them (a field the user can't edit directly may still be set for them by automation).
- Which operations only work because an Apex REST endpoint runs in system mode.
