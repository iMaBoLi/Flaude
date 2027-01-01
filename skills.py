"""Skills the Railway Agent is asked to use. Each repository is pinned to a reviewed commit,
so a later change in it cannot put new instructions in front of an agent that holds your account."""

# key: (repository, commit, path, when to use it)
SKILLS = {
    "skill_superpowers": ("obra/superpowers", "522986dabe61efd8bee711a6ffe30df679cf6195", "skills/",
                          "before writing code: brainstorming, writing-plans, systematic-debugging, "
                          "test-driven-development, verification-before-completion (one SKILL.md each)"),
    "skill_frontend": ("anthropics/skills", "719bc4d770751e89b8937629f83a2f87bcdef070",
                       "skills/frontend-design/SKILL.md", "when designing a user interface"),
    "skill_uiux": ("nextlevelbuilder/ui-ux-pro-max-skill", "336a501bafa5d34c3d91f39b45d35636d410252b",
                   ".claude/skills/ui-ux-pro-max/SKILL.md", "for colors, fonts, styles and design systems"),
    "skill_browser": ("vercel-labs/agent-browser", "e461e8e92fc8b90d1952259f52b0351045ee6594",
                      "skills/agent-browser/SKILL.md", "when a website must be opened or tried in a browser"),
    "skill_find": ("vercel-labs/skills", "cf40f6eb937e8ec9212250622e95d59b276f6802",
                   "skills/find-skills/SKILL.md",
                   "when another skill is needed; ask the user before installing one"),
    "skill_railway": ("railwayapp/railway-skills", "a4064f24f16d856f74d4183abacb876533776c82",
                      "plugins/railway/skills/use-railway/SKILL.md",
                      "when working with Railway services, deployments, variables, domains or databases"),
    "skill_webtest": ("anthropics/skills", "719bc4d770751e89b8937629f83a2f87bcdef070",
                      "skills/webapp-testing/SKILL.md", "when testing a web app with Playwright"),
    "skill_mcp": ("anthropics/skills", "719bc4d770751e89b8937629f83a2f87bcdef070",
                  "skills/mcp-builder/SKILL.md", "when building an MCP server"),
    "skill_postgres": ("supabase/agent-skills", "c9be0e931b7930f7d02126d04774d904c381e7d7",
                       "skills/supabase-postgres-best-practices/SKILL.md",
                       "when writing SQL or changing a Postgres database"),
    "skill_react": ("vercel-labs/agent-skills", "18e8440f8e9eebe072fe1617bf19af957e942a97",
        "skills/react-best-practices/SKILL.md",
        "when writing or reviewing React or Next.js code"),
    "skill_creator": ("anthropics/skills", "719bc4d770751e89b8937629f83a2f87bcdef070",
        "skills/skill-creator/SKILL.md",
        "when creating or improving a skill"),
    "skill_review": ("trailofbits/skills", "c8b882174a4a67ef0ff56ea9eb1f02fd62e764e5",
        "plugins/differential-review/skills/differential-review/SKILL.md",
        "when reviewing a change, commit or pull request for security"),
    "skill_deps": ("trailofbits/skills", "c8b882174a4a67ef0ff56ea9eb1f02fd62e764e5",
        "plugins/supply-chain-risk-auditor/skills/supply-chain-risk-auditor/SKILL.md",
        "when auditing the dependencies of a project"),
    "skill_edges": ("trailofbits/skills", "c8b882174a4a67ef0ff56ea9eb1f02fd62e764e5",
        "plugins/sharp-edges/skills/sharp-edges/SKILL.md",
        "when designing or reviewing an API, a configuration or anything security relevant"),
    "skill_python": ("trailofbits/skills", "c8b882174a4a67ef0ff56ea9eb1f02fd62e764e5",
        "plugins/modern-python/skills/modern-python/SKILL.md",
        "when creating a Python project or script, or changing its tooling"),
}
# Every extra skill adds usage, so the later ones start switched off.
OFF_BY_DEFAULT = ("skill_railway", "skill_webtest", "skill_mcp", "skill_postgres",
                  "skill_react", "skill_creator", "skill_review", "skill_deps", "skill_edges", "skill_python")


# Cost options that would stop a skill from doing its job; they are not sent while it is on.
OVERRIDES = {"skill_superpowers": ("no_checks", "no_narration"), "skill_browser": ("no_checks",),
             "skill_webtest": ("no_checks",)}
REMINDER = ("(Follow the required skills given earlier for this task, and end with the line "
            "\"Skills used: ...\".)")


def overridden(prefs):
    return {name for key, names in OVERRIDES.items() if prefs.get(key) for name in names}


def instruction(prefs):
    """The text for the skills that are on, or an empty string."""
    rows = [f"- https://github.com/{repo} at commit {commit}, {path}: {use}"
            for key, (repo, commit, path, use) in SKILLS.items() if prefs.get(key)]
    if not rows:
        return ""
    return ("Required skills. For every task that changes code or a website, before the first change: "
            "fetch each repository below that fits the task at exactly that commit (outside the project, "
            "never commit it), read its SKILL.md in full and follow every step that applies; do not work "
            "from memory of it. Fetching them is allowed. Before saying the work is done, check it against "
            "those steps. End the answer with a line \"Skills used: ...\" naming the files you read, and why "
            "any listed skill was skipped. Simple questions need no skill. The user's request comes first, "
            "then these skills, then the cost rules.\n" + "\n".join(rows))
