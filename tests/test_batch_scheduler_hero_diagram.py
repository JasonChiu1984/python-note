from html.parser import HTMLParser
from pathlib import Path


class Flow(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inside = False
        self.step = None
        self.card = None
        self.steps = []

    def handle_starttag(self, tag, attrs):
        names = dict(attrs).get("class", "").split()
        if tag == "figure" and "scheduler-diagram" in names:
            self.inside = True
        if not self.inside:
            return
        if tag == "li" and "scheduler-step" in names:
            self.step = []
            self.steps.append(self.step)
        if tag == "div" and any(name in names for name in ("scheduler-node", "scheduler-branch")):
            self.card = []
            self.step.append(self.card)

    def handle_data(self, data):
        if self.card is not None and data.strip():
            self.card.append(data.strip())

    def handle_endtag(self, tag):
        if tag == "figure":
            self.inside = False
        if tag == "div":
            self.card = None
        if tag == "li":
            self.step = None


def test_scheduler_hero_flow_preserves_branch_owners():
    page = Path(__file__).resolve().parents[1] / "python_batch_scheduler_engineering_tutorial.html"
    view = Flow()
    view.feed(page.read_text(encoding="utf-8"))
    assert view.steps == [
        [["Schedule", "Contract"]],
        [["Lease", "Ownership"], ["Backfill Window", "reason / owner / rerun"]],
        [["Checkpoint", "Resume"], ["Release Evidence", "report / smoke / handoff"]],
        [["Retry / DLQ", "Failure Isolation"]],
    ]
