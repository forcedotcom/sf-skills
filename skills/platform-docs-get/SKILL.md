---
name: platform-docs-get
description: "Official Salesforce documentation retrieval skill. Reads the Markdown copies and llms.txt indexes that Salesforce publishes, and renders a page in a browser only when it has no Markdown copy. Use when you need authoritative Salesforce docs from developer.salesforce.com, help.salesforce.com, architect.salesforce.com, admin.salesforce.com, or lightningdesignsystem.com, especially when pages are JS-heavy, shell-rendered, or hard to extract with naive fetching. Use to ground answers in official Salesforce sources instead of third-party blogs or summaries. TRIGGER when: user asks for official Salesforce documentation, Apex or API reference, LWC docs, Agentforce docs, setup or help articles, or any doc from a Salesforce-owned domain. DO NOT TRIGGER when: user is asking for a code change, deployment task, or anything not requiring documentation retrieval — use the appropriate sf-* skill instead."
metadata:
  version: "1.3"
  domains: ["Platform"]
  cliTools:
    - tool: ["python3"]
      semver: ">=3.10.0"
    - tool: ["curl"]
      semver: ">=7.0.0"
---

# platform-docs-get

Use this skill to retrieve and ground answers in **official Salesforce documentation on the public web**.

This skill provides a **reliable online retrieval playbook** for Salesforce docs that are hard to fetch, especially `help.salesforce.com`, JS-heavy `developer.salesforce.com`, Lightning Design System docs on `lightningdesignsystem.com`, and other official Salesforce-owned doc pages such as `architect.salesforce.com` and `admin.salesforce.com`.

Optional extraction scripts are available in `scripts/` — see the Reference File Index below.

## Scope

| | |
|---|---|
| **In scope** | Official Salesforce doc retrieval: Apex, API, LWC, metadata, Agentforce, setup articles, SLDS, architect/admin guidance |
| **Out of scope** | Third-party blogs, PDF fallback, local corpus indexing, benchmark workflows, generating code or metadata |

## Required Inputs

Before fetching, identify:
- The exact concept, identifier, class, method, or feature name being requested
- The likely doc family (developer docs, help articles, design system, architect/admin)

No additional setup is required to use the retrieval playbook in this skill. The optional extraction scripts require `playwright` — see `scripts/requirements.txt`.

## Official Sources Only

Prefer Salesforce-owned documentation sources:
- `developer.salesforce.com`
- `help.salesforce.com`
- `architect.salesforce.com`
- `admin.salesforce.com`
- `lightningdesignsystem.com`
- other official Salesforce documentation pages when Salesforce uses them as the source of truth

Avoid third-party blogs, videos, or summary articles unless the user explicitly asks for them.

Do **not** fall back to PDFs.

## Read the Markdown Copy First

Many official pages now publish a plain Markdown copy at the same URL with a `.md` extension, and `developer.salesforce.com` and `architect.salesforce.com` publish `llms.txt` indexes of those copies. Read the Markdown copy before rendering a page in a browser.

Pages with a Markdown copy:
- `developer.salesforce.com/docs/...` guide and reference pages
- legacy atlas pages that redirect to those pages (Apex, Metadata API and other guides that moved)
- `architect.salesforce.com` pages
- `lightningdesignsystem.com` (SLDS 2) pages

`help.salesforce.com`, `admin.salesforce.com` and `v1.lightningdesignsystem.com` have no Markdown copy: go straight to the browser-rendered playbook for them.

Use a plain HTTP GET such as `curl`. A harness fetch tool can be refused on `developer.salesforce.com` or return a summary instead of the page.

1. Follow redirects to the final URL: `curl -sL -o /dev/null -w '%{url_effective}' "<url>"`. If it is `https://developer.salesforce.com/404`, or a site home page you did not ask for, the page moved: search the product index (see "Find the page with `llms.txt`") for the concept, or for the old URL's last path segment with `.htm` dropped and `_` read as `-` (`apex_gov_limits.htm` is `apex-gov-limits` in the index). If nothing matches, say the page moved and give the original URL.
2. A URL with `?meta=` is an API reference page with no Markdown copy: use the browser playbook. Otherwise drop any `?query` or `#fragment` and any trailing `/`, then replace `.html` or `.htm` with `.md`, or add `.md` to a URL with no extension. Site roots and guide roots (such as `/docs/platform/lwc/guide`) have no Markdown copy, except the `architect.salesforce.com` home page at `/index.md`; for the others, search the index or use the browser playbook.
3. Fetch the URL built in step 2 and check the status and content type:
   `curl -sL -w '\n%{http_code} %{content_type}\n' "<md url>"`
4. Accept it only when the status is `200` and the content type starts with `text/markdown`, or with `text/plain` on `www.lightningdesignsystem.com`, which serves its copies that way. The type can end in `; charset=utf-8`. A `text/html` response is not a Markdown copy, even with status `200`.
5. If it is not accepted, continue with the browser-rendered playbook and the scripts below.

The Acceptance Rules below apply to the Markdown copy as to any other page.

A Lightning component reference copy has a `::component-specification{...}` placeholder where the attribute table is, and the browser extractor does not read the Specifications tab either. For an attribute question, say that the table could not be retrieved.

### Find the page with `llms.txt`

When you do not have the exact URL:
1. Fetch `https://developer.salesforce.com/docs/llms.txt`. It lists one index per product, such as `llms-platform-apex.txt` or `llms-lwc.txt`. Take the index URL from this list; do not build the name.
2. Save the product index to a file and search it: `f=$(mktemp)`, `curl -sSfL -o "$f" "<index url>"`, then `grep -iF "<concept>" "$f"`. Delete the file when you are done. Product indexes can be hundreds of KB, so search them instead of reading them whole. Each index line holds a page title, not its body. An empty result means no title in that index holds the concept, and counts only when curl printed no error and the file starts with a `# ` title line, not with `<`.
3. Each line is a Markdown link to the page's `.md` copy. Fetch the best match.

Links inside a Markdown copy can be root-relative (`/docs/...`). Add the page's host before you fetch them, and read `.html` links as their `.md` copy.

For architect pages, search `https://architect.salesforce.com/llms.txt` the same way.

See `references/doc-sites.md` for which pages still need the browser and the redirect cases.

## Retrieval Workflow

### 1. Classify the request first

Before fetching anything, identify the likely doc family.

| Family | Typical Source | Use For |
|---|---|---|
| Developer docs | `developer.salesforce.com/docs/...` | Apex, APIs, LWC, metadata, Agentforce developer docs |
| Help docs | `help.salesforce.com/...` | setup, admin, product configuration |
| Architect/Admin docs | `architect.salesforce.com/...`, `admin.salesforce.com/...` | best practices, patterns, well-architected guidance, admin enablement |
| Design system docs | `lightningdesignsystem.com/...` | SLDS, Cosmos, design tokens, component and styling guidance |
| Legacy atlas docs | `developer.salesforce.com/docs/atlas.en-us.*` | older official guide and reference docs |

### 2. Identify the exact concept

Extract the real target before you search:
- exact API/class/method name
- exact feature name
- exact product phrase
- exact setup concept

Examples:
- `Lightning Message Service`
- `Wire Service`
- `System.StubProvider`
- `Agentforce Actions`
- `Messaging for In-App and Web allowed domains`

### 3. Prefer targeted official retrieval

Do **not** broad-crawl Salesforce docs.

Instead:
1. identify the most likely official guide root or article
2. if search is needed, search the `llms.txt` indexes first, then restrict web search to official Salesforce domains only
3. fetch that official page, as its Markdown copy when it has one
4. check whether the **exact concept actually appears on the page**
5. if not, inspect and follow the most relevant **1–3 official child links**
6. stop once you have grounded evidence

### 4. Do not stop at broad landing pages

A guide landing page is **not enough** unless it clearly contains the exact requested concept.

This is especially important for:
- LWC docs
- Agentforce docs
- broad platform guide homepages
- help landing pages that link to the real article

### 5. For `developer.salesforce.com`

Use this playbook:
- start with the most likely official guide root
- read the Markdown copy first (see "Read the Markdown Copy First")
- if there is no Markdown copy and the page is JS-heavy, prefer browser-rendered extraction
- check whether the exact concept appears on the page
- if the concept is missing, inspect official child links and follow the best matching 1–3 links
- prefer exact concept pages over broad guide roots
- legacy atlas pages are valid if they are the real official reference for the concept

### 6. For `help.salesforce.com`

Help pages often fail with naive fetching.

Use this playbook:
- prefer exact `articleView?id=...` URLs when available
- use browser-rendered extraction when plain fetch returns shell content
- treat outputs like `Loading`, `Sorry to interrupt`, `CSS Error`, or mostly chrome/navigation text as **failed extraction**, not evidence
- look for the **real article body**, not just header, nav, or footer text
- reject shell pages and soft-404 pages such as:
  - "We looked high and low but couldn't find that page"
  - generic empty help shells
- if starting from a nearby guide or hub page, follow linked Help articles until you reach the real article body
- if extraction still fails after targeted retries, return the best official Help URLs you found and explicitly say that article-body extraction was unsuccessful

## Acceptance Rules

A page is good enough to answer from only when at least one of these is true:
- the exact identifier appears on the page
- the exact concept phrase appears on the page
- multiple query-specific phrases appear in the correct official context

A page is **not** good enough when:
- it is only a broad landing page
- it is a shell page with little real article text
- it is from the wrong product area
- it does not contain the requested identifier or concept
- it is a third-party explanation when an official page should exist

## Rejection Rules

Reject these as final evidence:
- broad guide homepages without the exact concept
- release notes when a concept/reference page is expected
- admin blog posts when developer docs are requested
- third-party blogs when official docs are available
- shell-rendered pages with no real article body
- pages whose titles sound right but whose body does not contain the requested concept

## Grounding Requirements

When answering, include:
1. guide/article title
2. exact official URL
3. source type:
   - developer doc page
   - atlas reference page
   - help article page
   - Markdown copy (give the page URL, not only the `.md` URL)
4. any caveat if extraction was partial or browser-rendered

If evidence is weak, say so plainly.

## Examples

### Example: Lightning Message Service
Do **not** stop at the general LWC guide root.
Find the exact LWC page for Lightning Message Service or follow the most relevant child links from the LWC docs until the exact concept appears.

### Example: Wire Service
Do **not** answer from the LWC homepage unless `Wire Service` is actually present there.
Follow the relevant child doc page for wire service or wire adapters.

### Example: Agentforce Actions
Do **not** answer from a broad Agentforce landing page or a blog post.
Find the official Agentforce developer page for actions, or follow the best matching child pages from the official Agentforce docs.

### Example: Messaging for In-App and Web allowed domains
Prefer official Help articles and browser-rendered extraction.
Reject generic help shells. Follow linked Help articles from nearby official messaging docs if needed.

### Example: System.StubProvider
Prefer the official Salesforce reference/developer page where the exact identifier appears.
Do not substitute a broader Apex landing page if the identifier is absent.

## Non-Goals

This skill should **not**:
- maintain a local documentation corpus
- rely on a local index
- use PDF fallback
- run benchmark workflows
- depend on repo-specific scripts to be useful

## Output Expectations

For each retrieval, include:
1. Guide or article title
2. Exact official URL
3. Source type (developer doc page / atlas reference page / help article page / Markdown copy, giving the page URL, not only the `.md` URL)
4. Any caveat if extraction was partial or browser-rendered

If evidence is weak, say so plainly rather than forcing an answer.

---

## Reference File Index

| File | When to read |
|------|-------------|
| `references/doc-sites.md` | Read when you need to know which pages have a Markdown copy, which still need browser-rendered extraction, and how legacy atlas redirects behave |
| `scripts/extract_salesforce_doc.py` | Use to fetch any official Salesforce doc URL; automatically routes `help.salesforce.com` into the dedicated Help extractor and supports browser-rendered extraction for all Salesforce-owned doc hosts |
| `scripts/extract_help_salesforce.py` | Use directly when targeting `help.salesforce.com` `articleView` URLs; use when the wrapper is not appropriate |
| `scripts/runtime_bootstrap.py` | Imported by the extraction scripts to resolve the isolated platform-docs-get Python runtime and Playwright browser path; not called directly |
| `scripts/requirements.txt` | Lists Python dependencies (`playwright`, `playwright-stealth`) needed to run the extraction scripts |
