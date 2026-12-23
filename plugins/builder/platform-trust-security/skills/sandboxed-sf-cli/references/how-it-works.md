# How the credential flows

1. The gateway posts `grant_type=client_credentials` with the External Client App's
   consumer key and secret to `https://<my-domain>/services/oauth2/token`.
   Salesforce returns an access token with no `expires_in`; the profile's
   `max_lifetime` sets the refresh cadence.
2. The sandbox receives `SF_ACCESS_TOKEN=openshell:resolve:env:s<handle>_SF_ACCESS_TOKEN`.
3. `sf-login.sh` stores a JWT-shaped alias of that placeholder as sf's access token.
4. Each sf request carries `Authorization: Bearer <alias>`. The proxy checks the binary
   (`node` or `curl`), host, port, path and method, then replaces the alias with the real token.
5. The same alias sent to any other host returns `403 credential_endpoint_mismatch`.

sfdx-core's check (`lib/util/sfdc.js`, `matchesAccessToken`): the value matches
`/(00D\w{12,15})![.\w]*/` anywhere, or splits into exactly three dot separated
segments whose first segment decodes to JSON with `"typ": "JWT"` and whose second
decodes to JSON.
