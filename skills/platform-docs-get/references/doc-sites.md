# Official doc sites: Markdown copy or browser

Which pages have a Markdown (`.md`) copy, which still need browser-rendered extraction, and where to find pages. Checked against the live sites in December 2026. Sites change, so always check the status and content type of each response.

## Per site

| Pages | Markdown copy | Find pages in |
|---|---|---|
| `developer.salesforce.com/docs/...` guides and references | Yes | the product index listed in `https://developer.salesforce.com/docs/llms.txt` |
| Legacy atlas pages that moved (`/docs/atlas.en-us.<guide>.meta/...`), such as Apex and Metadata API | Yes, after following the redirect to the new page | the product index |
| Connect REST API atlas pages (`atlas.en-us.chatterapi.meta`) | Guide pages: yes. Atlas URLs and the OpenAPI reference: no. The atlas URL redirects to a 404 page, and the index lists guide pages only. A feature guide page (for example `features_files`) has a resource table that links to the OpenAPI reference | the product index (`llms-connect-rest.txt` in December 2026) |
| Versioned atlas pages (`atlas.en-us.262.0.*`) | No. They do not redirect, and the `.md` URL returns `text/html` | links from other docs |
| Lightning component reference (`/lightning-component-reference/guide/<component>`) | Yes, except the attribute table: the copy has a placeholder (`::component-specification{...}`) where the Specifications tab is | the product index (`llms-lightning-base-components.txt` in December 2026) |
| API reference pages with `?meta=` | No | the product index |
| OpenAPI reference pages (`/references/<api>`) | No | the product index |
| `architect.salesforce.com` pages | Yes. The home page is `/index.md` | `https://architect.salesforce.com/llms.txt` |
| `www.lightningdesignsystem.com` (SLDS 2) pages | Yes, served as `text/plain`. The home page has no copy | links on the home page, which needs the browser |
| `v1.lightningdesignsystem.com` (SLDS 1) | No | links on the home page |
| `help.salesforce.com` | No, and no `llms.txt` | links from other docs; use `scripts/extract_help_salesforce.py` |
| `admin.salesforce.com` | No, and no `llms.txt` | `https://admin.salesforce.com/sitemap_index.xml` |

## Redirects to check

- Read the final URL after redirects before you build the `.md` URL. Legacy atlas URLs that moved change their path, for example `atlas.en-us.apexcode.meta/apexcode/apex_gov_limits.htm` becomes `platform/apex-dev/references/apex-dev/apex-gov-limits.html`.
- A redirect to `https://developer.salesforce.com/404` means the page moved or is gone. Search the product index for the concept, or for the old URL's last path segment with `.htm` dropped and `_` read as `-`. If nothing matches, say the page moved.
- Some old `architect.salesforce.com` URLs redirect to the home page. The home page is not the requested page; search `llms.txt` for it.

## Responses that are not a Markdown copy

- Status `404` with `text/html`: the page has no copy, or does not exist.
- Status `200` with `text/html`: a page shell, not a copy. Use the browser-rendered playbook.
