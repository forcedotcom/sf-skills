# Authoring the OpenAPI spec

Referenced from [../SKILL.md](../SKILL.md) - "Authoring the OpenAPI spec." Salesforce Core publishes `api-spec.yaml` as an External Service when the app is deployed - every operation implemented in the business logic needs a corresponding path/operation here.

## Synchronous operations (default)

Model these as ordinary OpenAPI request/response operations. **External Services synchronous operations time out after 120 seconds, but Compute's router disconnects the request after 30 seconds** - so if an operation's actual work can plausibly exceed 30 seconds, ask the developer about making it async (see [async-requests.md](async-requests.md)) instead of "hoping it's fast enough."

## Asynchronous operations

**Async does not always need `callbacks`.** If the caller doesn't need the outcome, model an ordinary operation that returns an acknowledgement and keep working after the reply (see [async-requests.md](async-requests.md), "Acknowledge and continue"). Only add `callbackUrl` and `callbacks` when the caller needs the result and is Apex.

Use the OpenAPI 3.x `callbacks` keyword - standard OpenAPI syntax, not a Salesforce/Heroku vendor extension - and it's how Salesforce Core turns a spec's async operation into a generated Apex callback interface.

- **Async callbacks are supported for Apex-invoked operations only - not Flow.** If a workload needs a callback, tell the user up front that the org-side consumer must be Apex. Acknowledge-and-continue operations (no `callbacks`) have no such restriction.
- The request declares a callback URL field - either in the request body (simplest: a flat `callbackUrl` string property) or as a query parameter for error-only callbacks - and the operation's `callbacks` map keys a runtime expression against that field to a callback operation definition.
- Salesforce generates a matching Apex `<Operation>_Callback` virtual class with one method per declared callback key; the org-side Apex developer overrides the methods it cares about (an unhandled callback throws a 404 by default).
- If an operation has multiple distinct outcomes, model each as its own named callback (e.g. `applicationOutcomeApproved`, `applicationOutcomeRejected`, `applicationError`) rather than one generic "done" callback.
- The service itself must actually call the callback URL back (an HTTP POST) once the delayed result is ready. The SDKs don't do this for you; see [async-requests.md](async-requests.md) for the reply-then-continue pattern, failure callbacks, and callback safety.
- **The callback POST may carry the access token only to the invoking org's own host.** Salesforce generates the callback URL, but it arrives in the request body, so verify it before use with the check in [async-requests.md](async-requests.md). The callback endpoint requires the token, so send it as `Authorization: Bearer <token>`, but only after that check passes, and never to any other host.

**Confirmed example** (from the AppLink Node.js reference app's `api-spec.yaml`, `/unitofwork` operation):

```yaml
/unitofwork:
  post:
    operationId: UnitOfWork
    x-sfdc:
      heroku:
        authorization:
          externalClientApp: 'MyAppLinkExternalClientApp'
          permissionSet: 'MyAppLinkPermSet'
    requestBody:
      required: true
      content:
        application/json:
          schema:
            type: object
            properties:
              accountName: { type: string }
              callbackUrl: { type: string }
    responses:
      '201':
        description: Received UnitOfWork API request
    callbacks:
      unitOfWorkResponse:
        '{$request.body#/callbackUrl}':
          post:
            operationId: unitOfWorkResponseCallback
            requestBody:
              content:
                application/json:
                  schema:
                    type: object
                    properties:
                      accountId: { type: string }
                      contactId: { type: string }
            responses:
              '200':
                description: Your server returns this code if it accepts the callback
```

## Declaring the authorization mode (`x-sfdc.heroku.authorization`)

Every operation that touches Salesforce data needs an `x-sfdc.heroku.authorization` block. **This is a decision to surface to the developer, not silently default** - the right mode depends on who should be able to invoke the operation and what data they should touch:

- **`user` (default, no elevation).** Omit `permissionSet` - only `externalClientApp` is present. The invoking user's own permissions apply as-is. Safest default. **`externalClientApp` is required even in plain `user` mode, not optional** - without it there's no token minted for `DataApi` to authenticate with at all.
- **`user-plus` (elevated via a session-based permission set).** Add `permissionSet` alongside `externalClientApp`:
  ```yaml
  x-sfdc:
    heroku:
      authorization:
        externalClientApp: 'MyAppLinkExternalClientApp'
        permissionSet: 'MyAppLinkPermSet'
  ```
  Use when some callers need access to a field/object/action their normal profile doesn't grant, while still attributing the action to that specific user.
- **`authorized-user`** requires a standalone Authorization (`getAuthorization()`) - **not available in Compute yet**. Do not offer this mode. If a request implies a workload that would normally call for it (a background job with no live invoking user), flag that this isn't currently supported rather than quietly modeling it as `user-plus`.

## Spec-first codegen for tier-3 languages (no `generate` support)

For a tier-3 language (see [languages/other-languages.md](languages/other-languages.md) - Ruby, Go, PHP, .NET, Clojure, Java until its SDK ships), there's no `sf template generate compute` to scaffold routing/validation. Once `api-spec.yaml` is authored and stable for a service, generating the *inbound* routing/model layer from it - via `openapi-generator` (or a language-idiomatic equivalent: `oapi-codegen` for Go, FastAPI-style spec-driven models where applicable) in server-stub mode - is worth doing rather than hand-writing route registration and request/response validation from scratch. This only produces the inbound side: request routing, path/param/body validation, typed request/response models matching the spec exactly. It does **not** generate anything AppLink-related - not the `x-client-context` decode, not a `UnitOfWork`-equivalent helper (see [languages/other-languages.md](languages/other-languages.md) "Transactional writes") - those remain hand-authored on top of the generated stubs, same as today.

**Author the spec first, then generate, then fill in the generated stub's handler bodies with the manual `x-client-context` decode and business logic.** Regenerating after a spec change will overwrite hand-edits to the generated files themselves - keep business logic in separate files the generator doesn't own.

**Don't do this for Node.js or Python.** `sf template generate compute --compute-language <node|python>` already scaffolds routing with the AppLink SDK's request-context wiring built in - layering a second, independently generated routing library on top would conflict with that scaffold rather than fill a gap. Spec-first codegen is a tier-3 pattern only.

## Naming `externalClientApp` / `permissionSet` with the developer

Never invent a value for either. For every operation, ask:

1. **Does an External Client App already exist in the target org?** If yes, use its exact name. If not, ask whether the developer wants local metadata authored or wants to create it themselves in Setup. Whichever is picked, the name in `externalClientApp` must match the real object exactly.
2. **For `user-plus`, same question for the permission set** - author as local metadata, or developer creates it themselves? Ask what elevated access it should grant rather than guessing.
3. **Tell the developer explicitly that a manual admin step remains after deploy: assigning the relevant permission set(s) to every user who needs to invoke the operation.** This is required and not automatic. Point them to Setup > Permission Sets > Manage Assignments.

For actually authoring the metadata behind whichever names get resolved, see [eca-permset.md](eca-permset.md).

## References

- Confirmed `api-spec.yaml` example: https://github.com/heroku-reference-apps/applink-getting-started-nodejs/blob/main/api-spec.yaml
- AppLink user modes: https://devcenter.heroku.com/articles/heroku-applink-user-modes
- OpenAPI spec configuration for AppLink: https://devcenter.heroku.com/articles/openapi-spec-heroku-applink
- External Services async callbacks: https://help.salesforce.com/s/articleView?id=platform.external_services_async_ops.htm&type=5
- External Client Apps for AppLink: https://devcenter.heroku.com/articles/heroku-applink-eca
- Working with AppLink (publish flags, permission set generation/assignment): https://devcenter.heroku.com/articles/working-with-heroku-applink
