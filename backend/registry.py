from pathlib import Path

from db import Session, Setting


class MindBridgeSkillRegistry:
    root = Path(__file__).parent / "skills"

    def scan(self):
        skills = []
        with Session() as s:
            for path in sorted(self.root.glob("*/SKILL.md")):
                if not path.resolve().is_relative_to(self.root.resolve()):
                    continue
                key = path.parent.name
                try:
                    prefix, head, body = path.read_text(encoding="utf8").split("---", 2)
                    if prefix.strip() or not body.strip():
                        continue
                    meta = dict(
                        line.split(": ", 1) for line in head.strip().splitlines()
                    )
                    keywords = [k.strip() for k in meta["keywords"].split(",") if k.strip()]
                    if not keywords or not meta["name"].strip():
                        continue
                    flag = s.get(Setting, "skill." + key)
                    skills.append(
                        dict(
                            id=key,
                            name=meta["name"],
                            keywords=keywords,
                            body=body.strip(),
                            enabled=not flag or flag.value == "on",
                        )
                    )
                except (ValueError, KeyError, OSError):
                    continue
        return skills

    def toggle(self, key, enabled):
        if key not in [x["id"] for x in self.scan()]:
            raise LookupError
        with Session.begin() as s:
            s.merge(Setting(name="skill." + key, value="on" if enabled else "off"))

    def match(self, text):
        return next(
            (
                x
                for x in self.scan()
                if x["enabled"] and any(k in text for k in x["keywords"])
            ),
            None,
        )


registry = MindBridgeSkillRegistry()
