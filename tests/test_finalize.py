"""finalize_plan.py: the last round folded into the final plan.

Run: uv run --directory <this skill> --with pytest pytest tests/test_finalize.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from finalize_plan import fold  # noqa: E402


def test_a_card_struck_in_the_last_round_is_not_in_the_final_plan() -> None:
    """The deck leaves struck cards out of the round; Finalize must not build them."""
    plan = {"intents": [{"id": "i-keep", "title": "Keep"}, {"id": "i-struck", "title": "Struck"}],
            "steps": [{"id": "s-1", "title": "Build it"}]}
    rnd = {"action": "finalize", "cards": [{"id": "i-keep", "choice": "approve"}, {"id": "s-1"}]}
    final = fold(plan, rnd)
    assert [i["id"] for i in final["intents"]] == ["i-keep"]
    assert final["intents"][0]["final"] == {"choice": "approve"}
    assert [s["id"] for s in final["steps"]] == ["s-1"]


def test_a_round_without_cards_keeps_every_card() -> None:
    plan = {"intents": [{"id": "i-1", "title": "One"}]}
    assert fold(plan, {"action": "finalize"})["intents"] == [{"id": "i-1", "title": "One"}]


def _final_plan() -> dict:
    plan = {"title": "Dark mode",
            "intents": [{"id": "i-dark", "title": "Dark sticks", "done": "I pick Dark, reload, and it is still dark.",
                         "verify": {"method": "e2e", "command": "x", "expected": "the theme cookie is dark"}},
                        {"id": "i-sys", "title": "Follows the laptop", "verify": {"expected": "A dark laptop opens it dark."}}],
            "boundaries": [{"id": "b-files", "title": "Two files", "boundary": "Only settings and the theme file change."}],
            "decisions": [{"id": "d-save", "title": "Where is it saved?", "status": "needs-you", "options": ["Account", "Browser"]},
                          {"id": "d-old", "title": "Old browsers", "status": "needs-you"},
                          {"id": "d-open", "title": "Charts", "status": "needs-you"}]}
    rnd = {"action": "finalize", "round": 1, "cards": [
        {"id": "i-dark", "choice": "approve"}, {"id": "i-sys"}, {"id": "b-files", "choice": "approve"},
        {"id": "d-save", "choice": "Account"}, {"id": "d-old", "answer": "fall back to light"}, {"id": "d-open"}]}
    return fold(plan, rnd)


def test_summary_lists_each_intent_boundary_and_pick_in_plain_words() -> None:
    from finalize_plan import summary  # noqa: PLC0415

    text = summary(_final_plan())
    lines = text.splitlines()
    assert lines[0] == "Check your plan"
    assert "- Dark sticks. Done when: I pick Dark, reload, and it is still dark." in lines
    assert "- Follows the laptop. Done when: A dark laptop opens it dark." in lines  # no `done`: verify.expected
    assert any(ln.startswith("- Two files") and "Only settings and the theme file change." in ln for ln in lines)
    assert "- Where is it saved?: Account" in lines
    assert '- Old browsers: "fall back to light"' in lines
    assert "- Charts: not answered, the agent decides" in lines
    assert "{" not in text and "—" not in text and "–" not in text


def test_summary_is_printed_after_the_paths(tmp_path: Path, capsys) -> None:
    from finalize_plan import main  # noqa: PLC0415

    plan = _final_plan()
    for key in ("finalized", "finalRound"):
        plan.pop(key)
    for c in [*plan["intents"], *plan["boundaries"], *plan["decisions"]]:
        c.pop("final", None)
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    rnd = {"action": "finalize", "round": 1, "cards": [{"id": "i-dark", "choice": "approve"}, {"id": "i-sys"},
                                                       {"id": "b-files"}, {"id": "d-save", "choice": "Browser"},
                                                       {"id": "d-old"}, {"id": "d-open"}]}
    (tmp_path / "round.txt").write_text(json.dumps(rnd), encoding="utf-8")
    assert main(["--plan", str(tmp_path / "plan.json"), "--round", str(tmp_path / "round.txt"),
                 "--out", str(tmp_path / "out" / "plan.md")]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].endswith("plan.json") and out[1].endswith("plan.md")
    assert out[2] == "" and out[3] == "Check your plan"
    assert "- Where is it saved?: Browser" in out


def test_summary_leaves_fyi_cards_out() -> None:
    """An FYI card only tells you something: it has nothing to decide, so the summary does not list it. An agent's
    call still shows under the agent's calls."""
    from finalize_plan import summary  # noqa: PLC0415

    plan = {"intents": [{"id": "i-1", "title": "One", "done": "It shows."}],
            "decisions": [{"id": "d-fyi", "title": "Matches are logged", "status": "fyi"},
                          {"id": "d-call", "title": "Where the matcher runs", "status": "agent-call"}]}
    text = summary(fold(plan, {"action": "finalize", "cards": [{"id": "i-1"}, {"id": "d-fyi"}, {"id": "d-call"}]}))
    assert "Matches are logged" not in text
    assert "- Where the matcher runs: the agent decides" in text


def test_decide_rest_agent_pick_shows_in_summary_and_plan_md() -> None:
    """A pick the deck's Decide the rest for me made (`decidedByAgent` on the round's card) is kept on the final card
    and reads as the agent's pick in plan.md and in the printed summary; the user's own picks do not."""
    from finalize_plan import plan_md, summary  # noqa: PLC0415

    plan = {"title": "t", "intents": [],
            "decisions": [{"id": "d-save", "title": "Where is it saved?", "status": "needs-you",
                           "why": "it decides whether the choice follows you", "recommended": "Account",
                           "options": [{"label": "Account", "caption": "One new column."}, "Browser"]},
                          {"id": "d-mine", "title": "Charts", "status": "needs-you", "options": ["Dark", "Light"]}]}
    rnd = {"action": "finalize", "cards": [{"id": "d-save", "choice": "Account", "decidedByAgent": True},
                                           {"id": "d-mine", "choice": "Dark"}]}
    final = fold(plan, rnd)
    assert final["decisions"][0]["final"] == {"choice": "Account", "decidedByAgent": True}
    text = summary(final)
    assert "- Where is it saved?: Account (agent's pick)" in text.splitlines()
    assert "- Charts: Dark" in text.splitlines()
    md = plan_md(final)
    assert "**Agent's pick: Account.**" in md and "**Picked: Dark.**" in md
    assert "Needs you because it decides whether the choice follows you." in md
    assert "**Recommended: Account.**" in md
    assert "Account (One new column.)" in md


def test_summary_reads_the_dropped_fence_in_old_and_new_words() -> None:
    """The fence's "Not needed" choice reads as dropped in the summary, in its new words and in the old saved ones."""
    from finalize_plan import summary  # noqa: PLC0415

    for words in ("Not needed, drop it", "Not needed \u2014 drop it"):
        plan = {"boundaries": [{"id": "b-1", "title": "Two files", "boundary": "Only two files change."}]}
        text = summary(fold(plan, {"action": "finalize", "cards": [{"id": "b-1", "choice": words}]}))
        assert "- Two files: Only two files change. (dropped)" in text.splitlines(), words


def test_plan_md_keeps_a_dropped_fence_out_of_the_boundaries_in_old_and_new_words() -> None:
    """A fence dropped with "Not needed" (new words or the old saved ones) is not listed as a live boundary in
    plan.md: it shows apart, as dropped, and plan.md has no em dash from the old words."""
    from finalize_plan import plan_md  # noqa: PLC0415

    for words in ("Not needed, drop it", "Not needed — drop it"):
        plan = {"title": "t", "intents": [],
                "boundaries": [{"id": "b-1", "title": "Two files", "boundary": "Only two files change."},
                               {"id": "b-2", "title": "No server", "boundary": "The server stays as is."}]}
        md = plan_md(fold(plan, {"action": "finalize", "cards": [{"id": "b-1", "choice": words}, {"id": "b-2", "choice": "approve"}]}))
        live = md.split("## Boundaries", 1)[1].split("\n## ", 1)[0]
        listed = [ln for ln in live.splitlines() if ln.startswith("- **")]
        assert listed == ["- **No server**: The server stays as is."], (words, live)
        assert "Two files" in md and "dropped" in md.lower(), words
        assert "picked Not needed" not in md and "—" not in md, words
