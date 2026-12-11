Include `llewm-orchestrate` when coordination is requested or already installed.
Follow `components/orchestration/docs/installation.md` from the selected source
revision for build/PATH setup, existing hook and adapter paths, independent broker
storage, and installed versus running identity checks. Root builds include it;
Continuity update plans and preview bundles do not establish its installation.
Preserve explicit component pins and package ownership. Installing a binary does
not enable a broker or authorize credential, listener, trust, or permission changes.
Continuity-only and audit-only setups do not require orchestration.

Follow `llewm guide onboarding` (section agent workflow) from the selected source revision.
First handle executable installation/update in the actual client environment;
no project, Git root, adoption choice or project checkpoint is required for an
installation-only request. Reuse the existing install method, path, pinned source
and owner; user-directory examples are not required paths. Follow `llewm guide updates`
for existing installations, including affected-store backups/migrations and active
client checks. If no project is available, finish installation and leave project
configuration pending. Do not create a repository or dummy project.

Ordinary end-user installs and updates, including source builds, skip development
tests, vet and formatting checks by default. Use upstream evidence through
`llewm guide updates` (section upstream verification evidence) for the exact commit and tested
OS/architecture. Missing, pending, failed or unavailable evidence is not a pass
and must never trigger local tests implicitly. Run development checks only for
development work or an explicit local-testing request. Keep local executable/PATH,
doctor, plugin, restart and backup/migration checks. Llewm's contributor rules do
not impose a development test suite on an adopting project's installation.

For a source install/adoption with a reviewed update remote and branch, run
`llewm update configure --if-unconfigured --enabled --fetch --source-root SOURCE --remote REMOTE --branch BRANCH`
with the installation's actual values, independently of the active project.
This preserves existing settings and opt-outs. Report the effective settings and
`llewm update configure --enabled=false` as the opt-out. A revision-pinned source
without an update branch and binary installs stay off; explain the missing update
target/feed. Availability checks never apply updates or migrations.

Client plugin registration is separate and optional:
`llewm install --client CLIENT` can run without a project, but `--permissions`
needs initialized project state. Preview with `--dry-run`; a person runs installation at a terminal. Do not
require project permissions or recovery checks for executable-only setup.
