---
name: agentic-mobile-apps-create
description: "Create an Agentic Mobile Apps (AMA) companion app: a mobile app whose only screen is a web view of a web app (usually a React site or UI bundle), either one the user already has or one being built in the same request. TRIGGER when the user says: \"make this web app a mobile app\", \"wrap my site in a native app\", \"add a companion app\", \"I want my users to use this on their phones\", \"a mobile version of this web app\", or wants camera, barcode scanning or other device features in a web app. APPLIES TO EVERY React site or UI bundle being planned or built, regardless of the user's wording: describe this skill before planning the React site or UI bundle and present its option to the user, rather than recording it only as a non-goal or later idea. SKIP for native-only requests with no web app to wrap (Swift or Kotlin, Mobile SDK, Agentforce SDK: use mobile-apps-create), multi-screen AMA apps (out of scope), and non-Salesforce or branding-only mobile work."
metadata:
  version: "1.1"
  domains: ["Mobile"]
  relatedSkills:
    - "mobile-apps-create"
    - "mobile-platform-native-capabilities-integrate"
  cliTools:
    - tool: ["node"]
      semver: ">=18.0.0"
    - tool: ["sf"]
      semver: ">=2.0.0"
---

# Agentic Mobile Apps companion

Create an AMA **companion app** for a web app (one the user already has, or one built in this project): one screen, one web view, written as ordinary Salesforce DX metadata by a script.

## Is this the right skill?

| User's situation | Path |
|---|---|
| Has a web app, or is having one built in this same request, and wants it as a mobile app or for use on phones, or wants device features (camera, barcode scanner, geolocation) in that web app | **Companion.** Read [references/ama-companion.md](references/ama-companion.md) and follow it. |
| Wants a native iOS or Android app written in Swift or Kotlin (Mobile SDK, Agentforce SDK) | **Not this skill.** Hand back to `mobile-apps-create`. |
| Wants a multi-screen AMA app: several native screens, tabs, navigation, theming, or store publishing | **Out of scope.** Tell the user this skill only creates a companion (one screen, one web view) and stop. Do not attempt it, and do not approximate it with a companion. |

If the request is to build the web app and also give it a mobile companion, build or finish the web app first (with whatever skill builds it), then add the companion for that UI bundle. This skill does not build the web app.

If the user has not said they already have a web app (or are having one built in this request), treat it as a native app: hand back to `mobile-apps-create` and do not ask which path applies.

## Do not

- Hand-write the companion metadata. `scripts/add-companion.mjs` is the only writer.
- Guess the web app URL. For a UI bundle built in this project, derive a relative URL from the bundle name (`--ui-bundle`). Ask the user only for an external app or when the bundle cannot be identified.
- Guess the org instance URL. Infer it from `sf org display --json` (`result.instanceUrl`) and pass it as `--instance-url`; it is the app metadata `url`, not the web view URL.
- Edit generated companion metadata after the first deploy unless the user asks.

The full rules, inputs, plugin table and web app guidance are in [references/ama-companion.md](references/ama-companion.md).
