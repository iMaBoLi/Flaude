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
}


def instruction(prefs):
    """The text for the skills that are on, or an empty string."""
    rows = [f"- https://github.com/{repo} at commit {commit}, {path}: {use}"
            for key, (repo, commit, path, use) in SKILLS.items() if prefs.get(key)]
    if not rows:
        return ""
    return ("Skills to use in this work. When a task matches one, fetch that repository at exactly that "
            "commit (outside the project, never commit it), read its SKILL.md and follow it. Fetching them "
            "is allowed. Skip them for simple questions. Cost rules and the user's request come first.\n"
            + "\n".join(rows))
