For requested project configuration, establish topology before initializing:
read `llewm guide onboarding` (section choose the project topology) for repository and workspace selection. Support a single repository/monorepo, owner-resolved worktree/submodule,
unified workspace or federated member projects. A workspace folder need not be a
Git repository. Preview membership with `workspace init --mode MODE`; establish
shared versus independent store ownership before `--write`. Immediate-child
proposal discovery does not scan recursively or import editor-workspace membership.
Preserve existing stores; initialization does not merge their history. A plain
non-Git folder without member repositories is not a supported standalone project.

Explain applicable settings: topology/membership, existing-history join, usage-audit
baseline/full local trial/adoption, client(s), Git exclusion scope and separate
optional capabilities. Infer choices already given; ask only for missing choices.
Do not turn audit-only setup into a trial/adoption or full plugin installation.
Apply the remaining steps only to the selected project path, not installation-only.

Before creating project state inside a Git working tree for ANY starting path,
follow the canonical Git exclusion policy in `llewm guide project-layout` (section keep local state out of git). From
the confirmed Git root, check `git check-ignore --no-index -q -- .llewm/` and
`git ls-files -- .llewm`. Require successful whole-directory exclusion and no
tracked state. If protection is missing, default to adding `/.llewm/` to the root
`.gitignore` under the user's onboarding authorization; use the Git local exclude
file for personal-only use in a shared repository. Resolve that file with
`git rev-parse --git-path info/exclude`, including in worktrees. Preserve existing
rules and line endings, show the resulting diff or local change, and verify again.
Reuse effective existing exclusions. Explain already-tracked state and obtain a
separate reviewed resolution before proceeding; never automatically untrack,
delete state, or rewrite history. `init` and `doctor` warnings do not replace this
onboarding prerequisite.

For a workspace root outside Git, exclusion/index checks are inapplicable; do not
create Git metadata or claim they passed. Keep state private and out of provider
replication. `trial start` currently blocks such a unified workspace because it
requires Git protection; explain this limit and use a selected Git member/demo
for a trial or deliberately chosen full adoption. `init`/`doctor` may report
unavailable Git-protection checks. Federated members require the normal checks.
