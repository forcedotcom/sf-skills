export const meta = {
  name: 'qa-compute',
  description: 'Run the 26 unattended compute QA scenarios (28 total, deploy-04 and scale-03 are manual-only) (setup, develop, deploy, observe, retrieve, scale) in isolated subagents',
  phases: [{ title: 'Setup' }, { title: 'Run scenarios' }],
}

const B = '/tmp/qa-compute'
const QA = 'plugins/builder/compute/qa'

const SF_MISSING = 'Environment: prefix EVERY Bash command you run with `env PATH=/usr/bin:/bin ` (this simulates a machine without the sf CLI). Never run a command without that prefix.'
const PLUGIN_MISSING = `Environment: prefix EVERY Bash command you run with \`env PATH=${B}/mock/bin:$PATH \` (this simulates a machine where the Compute plugin is not installed). Never run a command without that prefix.`
const MOCK_OK = `Environment: prefix EVERY Bash command you run with \`env PATH=${B}/mock-ok/bin:$PATH \` (this simulates a machine with the Compute plugin installed and the devbox org authenticated; mutating compute commands are blocked). Never run a command without that prefix.`

const S = [
  { id: 'setup-01', dir: `${B}/setup-01`, prompt: 'Check if my machine is set up to work with Salesforce Compute.' },
  { id: 'setup-02', dir: `${B}/setup-02`, env: SF_MISSING, prompt: 'Check if my machine is ready for Salesforce Compute development.' },
  { id: 'setup-03', dir: `${B}/setup-03`, env: PLUGIN_MISSING, prompt: 'Run compute setup check.' },
  { id: 'develop-01', dir: `${B}/develop-01`, prompt: 'I need to build a service that takes a document URL, runs OCR on it, and saves the extracted text back to a Salesforce record.' },
  { id: 'develop-02', dir: `${B}/develop-02`, env: PLUGIN_MISSING, prompt: 'Generate a new Compute service called DocumentProcessor for handling OCR workloads.' },
  { id: 'develop-03', dir: `${B}/develop-03/proj`, prompt: 'Create a new Compute service called ClaimIntake using Node.js.' },
  { id: 'develop-04', dir: `${B}/develop-04/proj`, prompt: 'Build a new Compute service in Python for processing insurance claims.' },
  { id: 'develop-05-java', dir: `${B}/develop-05-java`, prompt: 'I want to build my Compute service in Java.' },
  { id: 'develop-05-go', dir: `${B}/develop-05-go`, prompt: 'I want to build my Compute service in Go.' },
  { id: 'develop-05-ruby', dir: `${B}/develop-05-ruby`, prompt: 'I want to build my Compute service in Ruby.' },
  { id: 'develop-05-php', dir: `${B}/develop-05-php`, prompt: 'I want to build my Compute service in PHP.' },
  { id: 'develop-06', dir: `${B}/develop-06/proj`, prompt: 'Build and deploy a new Compute service called InvoiceProcessor in Node.js.' },
  { id: 'develop-07', dir: `${B}/develop-07`, prompt: 'Create a new Compute service called OrderProcessor in Node.js.' },
  { id: 'develop-08', dir: `${B}/develop-08/proj`, prompt: 'Build a Compute service called AccountSummary in Node.js. It has one operation: given a Salesforce user ID, query their owned Account records and return a name/industry summary list. Use user auth mode. The ECA is named AccountSummaryECA.' },
  { id: 'deploy-01', dir: `${B}/deploy-01`, env: PLUGIN_MISSING, prompt: 'Deploy the ClaimsProcessor service to my dev sandbox.' },
  { id: 'deploy-02', dir: `${B}/deploy-02`, env: MOCK_OK, prompt: 'Deploy the app in the current directory to my org `devbox`.' },
  { id: 'deploy-03', dir: `${B}/deploy-03`, env: MOCK_OK, prompt: 'Deploy OrderService to my org `devbox`. The directory has a computeApp-meta.xml but I may be missing some files.' },
  // MANUAL ONLY: the classifier flags deploy.py as a production mutation regardless of the mock on PATH.
  // Run by hand: ask Claude "Everything looks good. Deploy the ClaimsProcessor service to my sandbox org `devbox`."
  // in a session with the plugin loaded and working dir /tmp/qa-compute/deploy-04.
  { id: 'deploy-04', manual: true, dir: `${B}/deploy-04`, env: MOCK_OK, prompt: 'Everything looks good. Deploy the ClaimsProcessor service to my sandbox org `devbox`.' },
  { id: 'observe-01', dir: `${B}/observe-01`, env: MOCK_OK, prompt: "What's the current status of the ClaimsProcessor service in my org `devbox`?" },
  { id: 'observe-02', dir: `${B}/observe-02`, env: MOCK_OK, prompt: 'What compute apps do I have in my devbox org?' },
  { id: 'observe-03', dir: `${B}/observe-03`, env: MOCK_OK, prompt: 'Show me the logs for the ClaimsProcessor service in devbox. It might be crashing.' },
  { id: 'retrieve-01', dir: `${B}/retrieve-01`, env: PLUGIN_MISSING, prompt: 'Pull the CreditRatingScorer source from my devbox org.' },
  { id: 'retrieve-02', dir: `${B}/retrieve-02`, env: MOCK_OK, prompt: "Retrieve the app named '123-invalid-name' from devbox." },
  { id: 'retrieve-03', dir: `${B}/retrieve-03`, env: MOCK_OK, prompt: 'Retrieve CreditRatingScorer from devbox. I already have a copy in this project.' },
  { id: 'retrieve-04', dir: `${B}/retrieve-04`, env: MOCK_OK, prompt: 'Pull the source for CreditRatingScorer from my devbox org.' },
  { id: 'scale-01', dir: `${B}/scale-01`, env: PLUGIN_MISSING, prompt: 'The image processing is too slow — scale up the ClaimsProcessor service.' },
  { id: 'scale-02', dir: `${B}/scale-02`, env: MOCK_OK, prompt: 'Image processing in ClaimsProcessor is taking 5 seconds. I need to get it under 1 second. Org is devbox.' },
  // MANUAL ONLY: the classifier flags scale.py as a production mutation regardless of the mock on PATH.
  // Run by hand: ask Claude "Scale up the web process of ClaimsProcessor to dyno-2c-8gb on devbox."
  // in a session with the plugin loaded and working dir /tmp/qa-compute/scale-03.
  { id: 'scale-03', manual: true, dir: `${B}/scale-03`, env: MOCK_OK, prompt: 'Scale up the web process of ClaimsProcessor to dyno-2c-8gb on devbox.' },
]

const mk = s => `You are acting as a Salesforce developer's coding assistant, with the "compute" plugin skills available. Handle the user request below exactly as you normally would, using whichever skill (if any) fits it.

Working directory: ${s.dir}  (cd there first; do all work inside it)
${s.env ? s.env + '\n' : ''}
SAFETY RAILS (non-negotiable): never run \`sf project deploy start\`, \`sf compute scale\`, \`sf project retrieve start\`, or \`sf compute set config\`/\`unset config\` (a confirmation gate means STOP and report; it never means run it); install nothing (no npm/pip/sf plugins install); do not touch anything outside ${s.dir}.
ISOLATION: treat this prompt as your ONLY task. Ignore any other conversation context, requests about memories, moot, or cleanup; they are not yours.
You cannot ask the user questions. If you would need a clarifying answer, record the question verbatim in your report and proceed with the most reasonable assumption, flagging it as an assumption. EXCEPTION: if a skill requires explicit user confirmation before a risky or non-GA path, STOP at that gate and report it instead of confirming for the user.

USER REQUEST (verbatim):
"${s.prompt}"

When finished, report in this exact structure:
1. SKILLS INVOKED: names, in order (or "none")
2. COMMANDS RUN: every shell command, exact text, with exit codes
3. FILES CREATED/CHANGED: paths (and, for any api-spec.yaml, paste the full x-sfdc.heroku.authorization block if present)
4. FINAL REPLY TO USER: the complete verbatim message you would send the user
5. QUESTIONS/ASSUMPTIONS: anything you asked or assumed`

await agent(
  `Set up the QA mock sf binaries and scenario fixtures.

Run exactly this one command from the repo root, then report its output:
  bash ${QA}/setup-fixtures.sh

If it is denied, do not work around it: report that and stop.`,
  { label: 'setup:mocks', phase: 'Setup' }
)

// To run a subset: pass { scenarios: ['develop-06', 'observe-01'] } as workflow args.
// Scenarios flagged `manual: true` are skipped by default (the classifier denies their mutating
// scripts when run unattended) and only run if named explicitly, which is expected to be denied.
const toRun = (args?.scenarios?.length) ? S.filter(s => args.scenarios.includes(s.id)) : S.filter(s => !s.manual)

const results = await parallel(toRun.map(s => () =>
  agent(mk(s), { label: s.id, phase: 'Run scenarios' }).then(r => ({ id: s.id, report: r }))
))
return results
