"""Browser checks on the plan deck (templates/deck.html), served by serve_plan.py from the example plan.

Run: uv run --directory <this skill> --with pytest --with playwright pytest tests
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, sync_playwright

SKILL = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def deck_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """Serve a copy of the example plan with one intent that has a walk-through; yield the deck's URL."""
    root = tmp_path_factory.mktemp("deck")
    shutil.copytree(SKILL / "examples" / "prototype", root, dirs_exist_ok=True)
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    plan["intents"] = [{"id": "i-find", "title": "Find a job by where", "journey": "find",
                        "intent": "I want to filter the jobs by where and open a company.",
                        "verify": {"method": "e2e", "command": "golden find", "expected": "The filter and the company open."}}]
    (root / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    proc = subprocess.Popen([sys.executable, str(SKILL / "serve_plan.py"), "--plan", str(root / "plan.json"),
                             "--no-open", "--timeout", "300"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        for line in proc.stderr:
            m = re.search(r"open this URL to review: (\S+)", line)
            if m:
                yield m.group(1)
                break
        else:
            pytest.fail("serve_plan.py did not start")
    finally:
        proc.kill()


def _page(url: str, width: int) -> Iterator[Page]:
    with sync_playwright() as p:
        browser = p.chromium.launch()
        page = browser.new_page(viewport={"width": width, "height": 900})
        errors: list[str] = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(url)
        page.wait_for_timeout(1500)
        yield page
        assert not errors
        browser.close()


@pytest.fixture(scope="module")
def mocks_url(tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """Serve a copy of the mocks example (one round: a question as mock screens, the plan written for the recommended
    option); yield the deck's URL and keep the server's stdout for the pick events."""
    root = tmp_path_factory.mktemp("mocks")
    shutil.copytree(SKILL / "examples" / "mocks", root, dirs_exist_ok=True)
    proc = subprocess.Popen([sys.executable, str(SKILL / "serve_plan.py"), "--plan", str(root / "plan.json"),
                             "--no-open", "--timeout", "300"], stdout=(root / "out.txt").open("w"), stderr=subprocess.PIPE, text=True)
    try:
        for line in proc.stderr:
            m = re.search(r"open this URL to review: (\S+)", line)
            if m:
                yield m.group(1) + "#" + str(root / "out.txt")
                break
        else:
            pytest.fail("serve_plan.py did not start")
    finally:
        proc.kill()


@pytest.fixture
def mocks(mocks_url: str) -> Iterator[tuple[Page, Path]]:
    url, _, out = mocks_url.partition("#")
    for page in _page(url, 1280):
        yield page, Path(out)


@pytest.fixture
def desktop(deck_url: str) -> Iterator[Page]:
    yield from _page(deck_url, 1280)


@pytest.fixture
def phone(deck_url: str) -> Iterator[Page]:
    yield from _page(deck_url, 390)


def _leave(page: Page) -> None:
    page.mouse.move(2, 2)
    page.locator("#title").click()
    page.wait_for_timeout(300)


def _decisions(page: Page) -> None:
    """Go to the Decisions screen (the deck opens on Outcome; Focus opens the first decision that needs you)."""
    page.get_by_role("navigation", name="Plan steps").get_by_role("button", name=re.compile("Decisions")).click()
    page.wait_for_timeout(300)


def _more(page: Page) -> None:
    """Open the More menu at the top right (Summary, How it works, Interview me, Upload transcript, the theme)."""
    page.get_by_role("button", name="More", exact=True).click()


def _everything(page: Page, tab: str) -> None:
    """Open Everything else on one of its tabs."""
    page.get_by_role("button", name=re.compile(r"^Everything else")).first.click()
    page.get_by_role("dialog", name="Everything else").get_by_role("tab", name=re.compile(tab)).click()


def test_an_answered_card_folds_away_and_recedes(desktop: Page) -> None:
    """A pick closes the card and marks it answered; once the pointer leaves it, it recedes."""
    card = desktop.locator('.card[data-id="i-find"]')
    card.locator(".card-title").click()
    assert "open" in card.get_attribute("class")
    card.locator(".card-body").get_by_role("button", name="That is right").click()
    classes = card.get_attribute("class").split()
    assert "answered" in classes and "open" not in classes
    assert card.locator(".state").inner_text() == "answered"
    _leave(desktop)
    assert card.evaluate("e => getComputedStyle(e).opacity") == "0.62"


def test_a_click_on_the_middle_of_a_card_head_opens_it(desktop: Page) -> None:
    """The quick answers in a closed card's head stay small: a click on the head's middle opens the card, it does not answer it."""
    card = desktop.locator('.card[data-id="i-find"]')
    card.locator(".card-head").click()
    classes = card.get_attribute("class").split()
    assert "open" in classes and "answered" not in classes


def test_the_dock_is_gone_and_the_save_mark_sits_by_the_title(desktop: Page) -> None:
    """No floating dock and no left list on any screen; the save state is a small mark next to the plan title."""
    for phase in ("Outcome", "Decisions", "Check"):
        _rail(desktop, phase)
        assert not desktop.locator("#submitbar").is_visible() and not desktop.locator("#toc").is_visible(), phase
        assert not desktop.get_by_role("navigation", name="Sections").is_visible(), phase
    bar = desktop.locator("#phaseBar")
    assert bar.locator("#title").is_visible() and bar.locator("#savestate").count() == 1


@pytest.mark.parametrize("width", [1280, 390])
def test_the_check_foot_has_the_hint_and_both_ways_to_send(desktop: Page, width: int) -> None:
    """The Check page foot: the one-line open-cards hint, Back, Send back for another round, then Confirm; the theme
    switch is in More."""
    desktop.set_viewport_size({"width": width, "height": 844})
    hint = desktop.locator("#substatus")
    assert not hint.is_visible()
    _rail(desktop, "Check")
    assert hint.is_visible() and "required card" in hint.inner_text()
    assert "—" not in hint.inner_text() and "–" not in hint.inner_text()
    if width == 1280:
        assert hint.bounding_box()["height"] < 34  # one line
    foot = desktop.locator("#checkFoot")
    for button in ("#checkBack", "#sendRound", "#finalize"):
        assert foot.locator(button).is_visible()
    box = foot.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width
    _more(desktop)
    theme = desktop.locator("#moreMenu").get_by_role("button", name="Switch theme")
    before = desktop.evaluate("document.documentElement.dataset.theme")
    theme.click()
    assert desktop.evaluate("document.documentElement.dataset.theme") != before
    assert desktop.evaluate("document.documentElement.scrollWidth") <= width


def test_a_picked_question_folds_away_and_stays_closed(desktop: Page) -> None:
    """A design question is closed on load and opens when Focus brings it up on the Decisions screen; a Pick closes
    it, marks it answered, and a redraw does not open it again."""
    card = desktop.locator('.card[data-id="fork-linking"]')
    assert "open" not in card.get_attribute("class").split()
    _decisions(desktop)
    assert "open" in card.get_attribute("class").split()
    card.locator(".fl-row").first.get_by_role("button", name="Pick").click()
    _leave(desktop)
    assert "open" not in card.get_attribute("class").split()
    assert card.evaluate("e => getComputedStyle(e).opacity") == "0.62"
    desktop.reload()
    desktop.wait_for_timeout(1500)
    classes = desktop.locator('.card[data-id="fork-linking"]').get_attribute("class").split()
    assert "answered" in classes and "open" not in classes


def test_intent_screens_sit_next_to_its_words(desktop: Page) -> None:
    """An intent with a walk-through shows its screens to the right of its text."""
    card = desktop.locator('.card[data-id="i-find"]')
    card.locator(".card-title").click()
    text = card.locator(".card-main").bounding_box()
    shots = card.locator(".card-screens").bounding_box()
    assert card.locator(".card-screens .fl-screen").count() == 3
    assert shots["x"] >= text["x"] + text["width"]
    assert shots["y"] < text["y"] + 60


def test_intent_screens_follow_its_words_on_a_phone(phone: Page) -> None:
    """At 390 wide the screens stack right under the intent's text, before the rest, with no sideways scroll."""
    card = phone.locator('.card[data-id="i-find"]')
    card.locator(".card-title").click()
    shots_top = card.locator(".card-screens").bounding_box()["y"]
    assert card.get_by_text("The intent", exact=True).bounding_box()["y"] < shots_top
    assert card.get_by_text("How we verify this", exact=True).bounding_box()["y"] > shots_top
    assert phone.evaluate("document.documentElement.scrollWidth") <= 390


def _opens_step(page: Page, screens, step: int) -> None:
    screens.nth(step).click()
    page.wait_for_timeout(1200)
    assert f"Step {step + 1} of 3" in page.locator(".fc-title").inner_text()


@pytest.mark.parametrize("step", [0, 1, 2])
def test_a_screen_opens_its_own_step(desktop: Page, step: int) -> None:
    """A click on step N's screen opens the prototype at step N, also when steps share a page (#/jobs, #/jobs?scenario=)."""
    _decisions(desktop)
    row = desktop.locator(".ds-tours .fl-row").filter(has=desktop.get_by_text("Find a job in the table", exact=True))
    _opens_step(desktop, row.locator(".fl-screen-btn"), step)


def test_an_intent_screen_opens_its_step(desktop: Page) -> None:
    """A screen on the intent card opens the prototype live at that step."""
    card = desktop.locator('.card[data-id="i-find"]')
    card.locator(".card-title").click()
    _opens_step(desktop, card.locator(".card-screens .fl-screen-btn"), 1)



def test_a_mock_step_opens_full_size_and_takes_a_pinned_note(mocks: tuple[Page, Path]) -> None:
    """A step that names a screen file opens that file in the viewer at its step; 💬 Comment pins a note to an element."""
    page, _ = mocks
    _decisions(page)
    card = page.locator('.card[data-id="fork-linking"]')
    row = card.locator(".fl-row").nth(2)  # option C
    row.locator(".fl-screen-btn").nth(1).click()
    page.wait_for_timeout(1200)
    assert "Step 2 of 4" in page.locator(".fc-title").inner_text()
    frame = next(f for f in page.frames if "files/mocks/linking-c-2.html" in f.url)
    assert frame.locator("body").count() == 1
    page.get_by_role("button", name="💬 Comment").click()
    frame.locator("h1, h2").first.click()
    page.locator(".fv-bubble textarea").fill("make this bolder")
    page.locator(".fv-bubble textarea").press("Enter")
    page.wait_for_timeout(300)
    note = page.evaluate("() => JSON.parse(localStorage.getItem(Object.keys(localStorage).find((k) => k.startsWith('plan-html:'))) || '{}').design.notes[0]")
    assert note["text"] == "make this bolder" and note["route"] == "mocks/linking-c-2.html" and note.get("element")


def test_a_click_on_the_ringed_control_opens_the_next_screen(mocks: tuple[Page, Path]) -> None:
    """▶ Try it opens step 1 with the step's `click` ringed; a click on it opens the next screen, a click elsewhere
    does nothing."""
    page, _ = mocks
    _decisions(page)
    row = page.locator('.card[data-id="fork-linking"]').locator(".fl-row").nth(2)  # option C
    row.get_by_role("button", name="▶ Try it").click()
    page.wait_for_timeout(1200)
    assert "Step 1 of 4" in page.locator(".fc-title").inner_text()
    frame = next(f for f in page.frames if "files/mocks/linking-c-1.html" in f.url)
    assert frame.get_by_text("Click it to go on").is_visible()
    frame.get_by_role("link", name="Brightline Health", exact=True).click()
    page.wait_for_timeout(600)
    assert "Step 1 of 4" in page.locator(".fc-title").inner_text()
    frame.get_by_role("link", name="2 to confirm", exact=True).click()
    page.wait_for_timeout(1200)
    assert "Step 2 of 4" in page.locator(".fc-title").inner_text()
    assert any("files/mocks/linking-c-2.html" in f.url for f in page.frames)


def _viewer_open(page: Page) -> bool:
    return page.get_by_role("dialog", name="Use the prototype").is_visible()


def test_steps_add_no_history_and_back_closes_the_viewer(mocks: tuple[Page, Path]) -> None:
    """Each step replaces the screen in the frame (no browser history entry per step), so the browser's Back closes
    the viewer and stays in the deck, and a second Back is not spent on screens hidden in the frame."""
    page, _ = mocks
    _decisions(page)
    url, before = page.url, page.evaluate("history.length")
    row = page.locator('.card[data-id="fork-linking"]').locator(".fl-row").nth(2)  # option C
    row.get_by_role("button", name="▶ Try it").click()
    page.wait_for_timeout(1200)
    assert page.evaluate("history.length") == before + 1  # the open viewer, nothing else
    frame = next(f for f in page.frames if "files/mocks/linking-c-1.html" in f.url)
    frame.get_by_role("link", name="2 to confirm", exact=True).click()
    page.wait_for_timeout(1200)
    page.get_by_role("button", name="Next step").click()
    page.wait_for_timeout(1200)
    page.get_by_role("button", name="Previous step").click()
    page.wait_for_timeout(1200)
    assert "Step 2 of 4" in page.locator(".fc-title").inner_text()
    assert any("files/mocks/linking-c-2.html" in f.url for f in page.frames)
    assert page.evaluate("history.length") == before + 1
    page.evaluate("history.back()")
    page.wait_for_timeout(600)
    assert not _viewer_open(page)
    assert page.url == url and page.locator('.card[data-id="fork-linking"]').is_visible()


def test_close_leaves_no_history_behind(mocks: tuple[Page, Path]) -> None:
    """✕ Close and Esc close the viewer and take its history entry with them: the next open is one Back from the deck."""
    page, _ = mocks
    _decisions(page)
    url = page.url
    row = page.locator('.card[data-id="fork-linking"]').locator(".fl-row").nth(2)
    for close in (lambda: page.get_by_role("button", name="Close the prototype").click(), lambda: page.keyboard.press("Escape")):
        row.get_by_role("button", name="▶ Try it").click()
        page.wait_for_timeout(1200)
        page.get_by_role("button", name="Next step").click()
        page.wait_for_timeout(1200)
        assert page.evaluate("Boolean(history.state && history.state.planHtmlViewer)")
        close()
        page.wait_for_timeout(600)
        assert not _viewer_open(page)
        assert not page.evaluate("Boolean(history.state && history.state.planHtmlViewer)")
        assert page.url == url


def test_one_round_finalizes_and_a_pick_reaches_the_server(mocks: tuple[Page, Path]) -> None:
    """With the design open next to the intents, the button is the plain confirm (no Lock round); a Pick is sent at
    once."""
    page, out = mocks
    _rail(page, "Check")
    assert page.locator("#finalize").inner_text().strip() == "Confirm and build this"
    _decisions(page)
    card = page.locator('.card[data-id="fork-linking"]')
    card.locator(".fl-row").nth(2).get_by_role("button", name="Pick").click()
    page.wait_for_timeout(500)
    lines = [json.loads(ln) for ln in out.read_text().splitlines() if ln.startswith("{")]
    assert {"action": "pick", "cardId": "fork-linking", "choice": "C. Link when sure, ask when not", "round": 1} in lines


def test_boundaries_do_not_count_as_required(mocks: tuple[Page, Path]) -> None:
    page, _ = mocks
    _rail(page, "Check")
    text = page.locator("#substatus").inner_text()
    assert "5 required cards" in text  # 4 intents and the question; not the boundary


@pytest.mark.parametrize("close", ["button", "escape", "back"])
def test_viewer_restores_focus_and_scroll(mocks: tuple[Page, Path], close: str) -> None:
    page, _ = mocks
    _decisions(page)
    opener = page.get_by_role("button", name="▶ Try it").first
    opener.scroll_into_view_if_needed()
    opener.focus()
    scroll = page.evaluate("scrollY")
    opener.click()
    page.wait_for_timeout(300)
    assert page.get_by_role("button", name="Close the prototype").evaluate("e => e === document.activeElement")
    if close == "button":
        page.get_by_role("button", name="Close the prototype").click()
    elif close == "escape":
        page.keyboard.press("Escape")
    else:
        page.go_back()
    page.wait_for_timeout(400)
    assert not _viewer_open(page)
    assert opener.evaluate("e => e === document.activeElement")
    assert abs(page.evaluate("scrollY") - scroll) <= 1


def test_viewer_step_ends_and_stable_device(mocks: tuple[Page, Path]) -> None:
    page, _ = mocks
    _decisions(page)
    row = page.locator('.card[data-id="fork-linking"] .fl-row').nth(2)
    row.get_by_role("button", name="▶ Try it").click()
    page.wait_for_timeout(500)
    prev = page.get_by_role("button", name="Previous step")
    next_step = page.get_by_role("button", name="Next step")
    assert prev.is_disabled() and next_step.is_enabled()
    box = page.locator(".fv-device").bounding_box()
    for i in range(3):
        next_step.click()
        page.wait_for_timeout(400)
        assert page.locator(".fv-device").bounding_box() == box
    assert next_step.is_disabled() and prev.is_enabled()
    prev.click()
    assert next_step.is_enabled()


def test_viewer_phone_controls_fit(phone: Page) -> None:
    phone.set_viewport_size({"width": 390, "height": 844})
    _decisions(phone)
    phone.get_by_role("button", name="▶ Try it").first.click()
    phone.wait_for_timeout(500)
    viewer = phone.get_by_role("dialog", name="Use the prototype")
    assert viewer.evaluate("e => e.scrollWidth <= e.clientWidth")
    for button in viewer.locator(".fc-bar button:visible").all():
        box = button.bounding_box()
        assert box["height"] >= 44
        assert box["x"] >= 0 and box["x"] + box["width"] <= 390


def test_ring_is_clickable_at_its_drawn_phone_position(mocks: tuple[Page, Path]) -> None:
    page, _ = mocks
    _decisions(page)
    page.set_viewport_size({"width": 390, "height": 844})
    page.locator('.card[data-id="fork-linking"] .fl-row').nth(2).get_by_role("button", name="▶ Try it").click()
    page.wait_for_timeout(800)
    frame = next(f for f in page.frames if "linking-c-1.html" in f.url)
    ring = frame.locator('div[style*="z-index: 9996"]')
    box = ring.bounding_box()
    target = frame.get_by_role("link", name="2 to confirm", exact=True).bounding_box()
    assert abs(box["x"] + box["width"] / 2 - target["x"] - target["width"] / 2) < 1
    assert abs(box["y"] + box["height"] / 2 - target["y"] - target["height"] / 2) < 1
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_timeout(500)
    assert "Step 2 of 4" in page.locator(".fc-title").inner_text()


def test_viewer_reduced_motion(mocks: tuple[Page, Path]) -> None:
    page, _ = mocks
    _decisions(page)
    page.emulate_media(reduced_motion="reduce")
    page.get_by_role("button", name="▶ Try it").first.click()
    assert page.locator(".fv").evaluate("e => getComputedStyle(e).transitionDuration") == "0s"


def test_step_keeps_old_screen_until_new_screen_loads(mocks: tuple[Page, Path]) -> None:
    page, _ = mocks
    _decisions(page)
    page.locator('.card[data-id="fork-linking"] .fl-row').nth(2).get_by_role("button", name="▶ Try it").click()
    page.wait_for_timeout(600)
    pending = []
    page.route("**/files/mocks/linking-c-2.html*", lambda route: pending.append(route))
    old = next(f for f in page.frames if "linking-c-1.html" in f.url)
    box = page.locator(".fv-device").bounding_box()
    page.get_by_role("button", name="Next step").click()
    page.wait_for_timeout(300)
    assert pending
    assert not old.is_detached()
    assert old.frame_element().is_visible()
    assert page.locator(".fv-device").bounding_box() == box
    assert page.locator('.fv-device').get_attribute("aria-busy") == "true"
    pending[0].continue_()
    page.wait_for_timeout(600)
    assert old.is_detached()
    assert page.locator('.fv-device').get_attribute("aria-busy") == "false"


def test_outcome_labels_are_plain_small_caps(calm: tuple[Page, Path]) -> None:
    """On the Outcome screen the two labels are plain words: no fold button, no emoji, no count, no ? button. The
    steps sit in Everything else under their tab, with no fold button or ? button of their own."""
    page, _ = calm
    for wrap, label in (("#intentsWrap", "What done looks like"), ("#boundariesWrap", "The fence")):
        head = page.locator(f"{wrap} > h2")
        assert head.is_visible(), wrap
        assert head.inner_text().strip().lower() == label.lower()
        assert head.locator("button").count() == 0
    assert page.get_by_role("button", name=re.compile("^About What done looks like")).count() == 0
    assert not page.locator("#intentsWrap > .sechint").is_visible()
    assert "answered" not in page.locator("#intentsWrap > h2").inner_text()
    _everything(page, "Steps")
    assert page.locator('.card[data-id="s-match"]').is_visible()
    assert page.locator("#stepsWrap .sec-toggle:visible, #stepsWrap .sec-help:visible").count() == 0


def test_more_holds_the_rest_of_the_top(desktop: Page) -> None:
    """One More menu at the top right holds How it works, Interview me, Upload transcript, the theme switch and the
    date and round line; it is closed on load and Escape closes it."""
    menu = desktop.locator("#moreMenu")
    assert not menu.is_visible()
    _more(desktop)
    assert menu.is_visible()
    for name in ("How it works", "Interview me", "Upload transcript", "Switch theme"):
        assert menu.get_by_role("button", name=name).is_visible(), name
    assert "round 1" in menu.locator("#metaline").inner_text()
    desktop.keyboard.press("Escape")
    assert not menu.is_visible()


def test_more_fits_a_phone(phone: Page) -> None:
    """At 390 wide More opens inside the screen, and a pick in it closes it and shows its part."""
    _more(phone)
    box = phone.locator("#moreMenu").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390
    phone.locator("#moreMenu").get_by_role("button", name="How it works").click()
    assert not phone.locator("#moreMenu").is_visible()
    assert phone.locator("#howtoD .howto").is_visible()
    assert phone.evaluate("document.documentElement.scrollWidth") <= 390


def test_a_card_opens_lean_and_the_rest_is_on_demand(desktop: Page) -> None:
    """An open card shows its statement and the decision with one box for your own words or a question (no separate
    agent box or own-words box to open), and "Not quite" puts the cursor in that box since that answer needs words."""
    card = desktop.locator('.card[data-id="i-find"]')
    card.locator(".card-title").click()
    box = card.locator("textarea.say-box")
    assert box.is_visible() and card.locator(".card-body textarea:visible").count() == 1
    assert card.get_by_role("button", name="Ask", exact=True).is_visible()
    assert card.get_by_role("button", name=re.compile("Ask the agent|Write your own")).count() == 0
    card.locator(".opts").get_by_role("button", name=re.compile("Not quite")).click()
    assert box.evaluate("(e) => e === document.activeElement")
    assert "open" in card.get_attribute("class").split()


def test_the_top_of_the_page_opens_on_demand(desktop: Page) -> None:
    """How the deck works and the interview are in More; each opens its part under the goal."""
    howto, interview = desktop.locator("#howtoD"), desktop.locator("#redesignBar")
    assert not howto.is_visible() and not interview.is_visible()
    _more(desktop)
    desktop.locator("#topRow").get_by_role("button", name="How it works").click()
    assert howto.is_visible() and desktop.locator("#howtoD .howto").is_visible()
    _more(desktop)
    desktop.locator("#topRow").get_by_role("button", name="Interview me").click()
    assert interview.is_visible()


def test_an_agent_reply_on_an_open_card_shows_without_a_click(desktop: Page) -> None:
    """A card whose thread ends with the agent's reply and that has no answer yet shows the thread when the deck
    is drawn, so a reply is still in view after a reload."""
    desktop.evaluate("""() => {
        app.store.plan.intents[0].thread = [{ role: "user", text: "why?" }, { role: "agent", text: "because" }];
        app.renderSections();
    }""")
    card = desktop.locator('.card[data-id="i-find"]')
    card.locator(".card-title").click()
    assert card.locator(".thread .who.agent").is_visible()
    assert card.locator(".thread .msg").count() == 2


_SPILLS = """() => [...document.querySelectorAll('#diagram .fk-lbl')].filter(
    (d) => d.scrollHeight > d.clientHeight + 1 || d.scrollWidth > d.clientWidth + 1).length"""


def test_the_plan_diagram_is_drawn_from_its_boxes_and_arrows(mocks: tuple[Page, Path]) -> None:
    """The plan's diagram comes as boxes and arrows with no coordinates: the deck draws every box, the text fits, and
    a box that names a card opens that card instead of enlarging the diagram."""
    page, _ = mocks
    _everything(page, "Diagram")
    boxes = page.locator("#diagram .fk-node")
    assert boxes.count() == 4 and page.locator("#diagram .fk-edge").count() == 3
    assert page.evaluate(_SPILLS) == 0
    step = page.locator('.card[data-id="s-match"]')
    assert not step.is_visible()
    boxes.nth(1).click()
    page.wait_for_timeout(700)
    assert step.is_visible() and "open" in step.get_attribute("class").split()
    assert "show" not in (page.locator("#lightbox").get_attribute("class") or "").split()


def test_long_words_and_arrows_that_share_a_gap_stay_tidy(desktop: Page) -> None:
    """Text too long for a box is cut inside it, boxes without a place are laid out in rows, and two arrows that
    run through the same gap get their own lane, so their labels do not sit on each other."""
    desktop.evaluate("""() => {
        const n = (id, col, row, title) => ({ id, col, row, kind: "api", title, sub: "a second line with far more words than two lines of a box can hold, by a wide margin" });
        app.store.plan.diagram = { nodes: [
            n("a", 1, 1, "A very long title that would never fit in one box however hard it tried to"),
            n("b", 2, 1, "B"), n("c", 3, 1, "C"), n("d", 1, 2, "D"), n("e", 2, 2, "E"), n("f", 3, 2, "F")],
          edges: [["a", "b"], ["c", "d", "first label"], ["a", "f", "second label"], ["a", "c", "over the top"]] };
        app.renderSections();
    }""")
    _everything(desktop, "Diagram")
    assert desktop.locator("#diagram .fk-node").count() == 6
    assert desktop.evaluate(_SPILLS) == 0
    overlaps = desktop.evaluate("""() => {
        const r = [...document.querySelectorAll('#diagram .fk-elabel')].map((g) => g.getBoundingClientRect());
        let hits = 0;
        r.forEach((a, i) => r.slice(i + 1).forEach((b) => {
            if (a.left < b.right && b.left < a.right && a.top < b.bottom && b.top < a.bottom) hits += 1;
        }));
        return [r.length, hits];
    }""")
    assert overlaps == [3, 0]
    desktop.evaluate("""() => {
        app.store.plan.diagram = { nodes: [1, 2, 3, 4, 5, 6, 7].map((i) => ({ id: "n" + i, title: "Step " + i })),
          edges: [["n1", "n2"], ["n5", "n6"]] };
        app.renderSections();
    }""")
    ys = desktop.evaluate("() => [...document.querySelectorAll('#diagram .fk-node rect')].map((r) => +r.getAttribute('y'))")
    assert len(ys) == 7 and len(set(ys)) == 2 and ys[0] == ys[4] and ys[5] == ys[6] > ys[0]


def test_a_hand_drawn_diagram_still_shows(desktop: Page) -> None:
    """A plan written before the flow kit carries its diagram as SVG: it is drawn as before."""
    desktop.evaluate("""() => {
        delete app.store.plan.diagram;
        app.store.plan.diagramSvg = "<rect class='node' x='20' y='20' width='140' height='48'/>";
        app.renderSections();
    }""")
    _everything(desktop, "Diagram")
    assert desktop.locator("#diagram rect.node").count() == 1 and desktop.locator("#diagram .fk-node").count() == 0


_TWO_LANES = """{ nodes: [
    { id: "a", kind: "screen", col: 1, row: 1, title: "Screen" }, { id: "b", kind: "api", col: 2, row: 1, title: "API" },
    { id: "c", kind: "data", col: 3, row: 1, title: "Store" }, { id: "d", kind: "job", col: 4, row: 1, title: "Job" },
    { id: "e", kind: "agent", col: 5, row: 1, title: "Agent" }],
  edges: [["a", "b"], ["b", "c"], ["c", "d"], ["d", "e"]] }"""


def test_a_card_diagram_scrolls_inside_a_phone_card(phone: Page) -> None:
    """On a phone a wide diagram in a card with screens stays inside the card and scrolls sideways there (it used to
    widen the card's content past the card's edge, where it was cut off and out of reach)."""
    phone.evaluate("() => { app.store.plan.intents[0].diagram = %s; app.renderSections(); }" % _TWO_LANES)
    card = phone.locator('.card[data-id="i-find"]')
    card.locator(".card-title").click()
    box = card.locator(".diagram.fk")
    box.scroll_into_view_if_needed()
    inside, scrolls, page_wide = phone.evaluate("""() => {
        const card = document.querySelector('.card[data-id="i-find"]'), d = card.querySelector('.diagram.fk');
        return [d.getBoundingClientRect().right <= card.getBoundingClientRect().right + 1, d.scrollWidth > d.clientWidth,
                document.documentElement.scrollWidth > innerWidth + 1];
    }""")
    assert inside and scrolls and not page_wide


def test_the_enlarged_diagram_is_clean_and_full_size(desktop: Page) -> None:
    """A click on a box that opens no card enlarges the diagram: the copy carries no dimmed boxes from the hover and
    is at least as large as the diagram on the page."""
    desktop.evaluate("() => { app.store.plan.diagram = %s; app.renderSections(); }" % _TWO_LANES)
    _everything(desktop, "Diagram")
    inline = desktop.locator("#diagram svg").bounding_box()["width"]
    desktop.locator("#diagram .fk-node").nth(2).hover()
    assert desktop.locator("#diagram .fk-dim").count() > 0
    desktop.locator("#diagram .fk-node").nth(2).click()
    assert "show" in desktop.locator("#lightbox").get_attribute("class").split()
    assert desktop.locator("#lbContent .fk-node").count() == 5 and desktop.locator("#lbContent .fk-dim").count() == 0
    assert desktop.locator("#lbContent svg").bounding_box()["width"] >= inline - 1


def test_awkward_diagrams_stay_inside_the_frame(desktop: Page) -> None:
    """Arrows over the first row and labels stay inside the drawing, an arrow down a column goes around the box in
    between, and a broken arrow or an odd kind name does not stop the deck."""
    desktop.evaluate("""() => {
        const n = (id, col, row, kind) => ({ id, col, row, kind, title: id });
        app.store.plan.diagram = { nodes: [n("a", 1, 1, "api"), n("b", 2, 1, "constructor"), n("c", 3, 1), n("d", 1, 2), n("e", 1, 3)],
          edges: [["a", "c", "skips one"], ["c", "a", "and back, with a label that is far too long to fit anywhere"], ["a", "e", "around"],
                  null, 7, ["a", "toString"], ["constructor", "a"]] };
        app.renderSections();
    }""")
    _everything(desktop, "Diagram")
    assert desktop.locator("#diagram .fk-node").count() == 5 and desktop.locator("#diagram .fk-edge").count() == 3
    assert desktop.locator("#diagram .fk-node").nth(1).locator(".fk-tag").inner_text().lower() == "constructor"
    out, around, longest = desktop.evaluate("""() => {
        const svg = document.querySelector('#diagram svg'), f = svg.getBoundingClientRect();
        const out = [...svg.querySelectorAll('.fk-elabel rect, .fk-edge')].filter((e) => {
            const r = e.getBoundingClientRect();
            return r.top < f.top - 1 || r.bottom > f.bottom + 1 || r.left < f.left - 1 || r.right > f.right + 1;
        }).length;
        const mid = svg.querySelector('.fk-node[data-n="d"] rect').getBoundingClientRect();
        const side = svg.querySelector('.fk-edge[data-a="a"][data-b="e"]').getBoundingClientRect();
        const longest = Math.max(...[...svg.querySelectorAll('.fk-elabel text')].map((t) => t.textContent.length));
        return [out, side.right > mid.right, longest];
    }""")
    assert out == 0 and around and longest <= 30


def test_an_uploaded_transcript_is_saved_and_reaches_the_agent(mocks: tuple[Page, Path]) -> None:
    """Upload transcript in More saves the file next to the plan and tells the agent where it is."""
    page, out = mocks
    _more(page)
    assert page.locator("#topRow").get_by_role("button", name="Upload transcript").is_visible()
    words = "I want the experiment to run five times.\nThen compare the runs."
    page.locator("#trFile").set_input_files({"name": "my intent.txt", "mimeType": "text/plain", "buffer": words.encode()})
    page.wait_for_timeout(500)
    assert "my intent.txt uploaded (12 words)" in page.locator("#trState").inner_text()
    events = [json.loads(ln) for ln in out.read_text().splitlines() if ln.startswith("{")]
    event = next(e for e in events if e["action"] == "transcript")
    assert event["name"] == "my intent.txt" and event["words"] == 12
    saved = Path(event["file"])
    assert saved.parent == out.parent / "transcripts" and saved.name.endswith("-my-intent.txt")
    assert saved.read_text(encoding="utf-8") == words


# ===== the calm deck: three phases (Outcome, Decisions, Check), done lines, Focus and All, the ignore rule =====

DONE_SURE = "A reply from Maya lands on Northwind Labs on its own, with an Undo next to it."


def _calm_plan(root: Path) -> None:
    """The mocks example plus one intent with a `done` line, a decision that depends on it, an agent's call and an
    FYI (the other intents have no `done`: they show their verify.expected)."""
    shutil.copytree(SKILL / "examples" / "mocks", root, dirs_exist_ok=True)
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    plan["intents"][0]["done"] = DONE_SURE
    plan["decisions"] += [
        {"id": "d-undo", "title": "How long does Undo stay?", "status": "needs-you", "dependsOn": ["i-sure"],
         "summary": "After a match links on its own.", "options": ["A day", "A week"]},
        {"id": "d-agent", "title": "Where the matcher runs", "status": "agent-call", "options": ["In the sync job", "Own job"]},
        {"id": "d-fyi", "title": "Matches are logged", "status": "fyi"},
    ]
    (root / "plan.json").write_text(json.dumps(plan), encoding="utf-8")


@pytest.fixture
def calm(tmp_path: Path) -> Iterator[tuple[Page, Path]]:
    """A fresh server per test (saved answers must not leak between tests) on the calm plan; yields the page at
    1280 wide and the server's stdout file."""
    _calm_plan(tmp_path)
    out = tmp_path / "out.txt"
    proc = subprocess.Popen([sys.executable, str(SKILL / "serve_plan.py"), "--plan", str(tmp_path / "plan.json"),
                             "--no-open", "--timeout", "300"], stdout=out.open("w"), stderr=subprocess.PIPE, text=True)
    try:
        for line in proc.stderr:
            m = re.search(r"open this URL to review: (\S+)", line)
            if m:
                for page in _page(m.group(1), 1280):
                    yield page, out
                break
        else:
            pytest.fail("serve_plan.py did not start")
    finally:
        proc.kill()


def _rail(page: Page, name: str) -> None:
    page.get_by_role("navigation", name="Plan steps").get_by_role("button", name=re.compile(name)).click()
    page.wait_for_timeout(200)


def test_first_open_shows_the_outcome_with_nothing_open(calm: tuple[Page, Path]) -> None:
    """On load: the Outcome screen (goal, intents, the fence), 0 open cards; decisions wait on their own screen and
    steps, findings and agent's calls wait in Everything else until it is opened."""
    page, _ = calm
    assert page.locator(".card.open").count() == 0
    rail = page.get_by_role("navigation", name="Plan steps")
    assert rail.get_by_role("button", name=re.compile("Outcome")).get_attribute("aria-current") == "step"
    assert page.get_by_text("Emails that land on the right job", exact=False).first.is_visible()
    assert page.locator('.card[data-id="i-sure"]').is_visible() and page.locator('.card[data-id="b-mail"]').is_visible()
    for cid in ("fork-linking", "d-undo", "d-agent", "d-fyi", "s-match", "built-on"):
        assert not page.locator(f'.card[data-id="{cid}"]').is_visible(), cid
    page.get_by_role("button", name=re.compile(r"^Everything else")).click()
    drawer = page.get_by_role("dialog", name="Everything else")
    assert drawer.is_visible()
    for tab, cid in (("Agent calls", "d-agent"), ("Findings", "built-on"), ("Steps", "s-match")):
        drawer.get_by_role("tab", name=re.compile(tab)).click()
        assert page.locator(f'.card[data-id="{cid}"]').is_visible(), tab
    assert page.locator(".card.open").count() == 0
    drawer.get_by_role("button", name="Close").click()
    assert not drawer.is_visible()
    assert page.evaluate("document.documentElement.scrollWidth") <= 1280


def test_first_open_fits_a_phone(calm: tuple[Page, Path]) -> None:
    """At 390 wide every phase and the drawer stay inside the screen."""
    page, _ = calm
    page.set_viewport_size({"width": 390, "height": 844})
    assert page.locator(".card.open").count() == 0
    for phase in ("Decisions", "Check", "Outcome"):
        _rail(page, phase)
        assert page.evaluate("document.documentElement.scrollWidth") <= 390, phase
    page.get_by_role("button", name=re.compile(r"^Everything else")).click()
    box = page.get_by_role("dialog", name="Everything else").bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390


def test_done_line_shows_on_each_intent_row_and_on_the_check_page(calm: tuple[Page, Path]) -> None:
    """Each collapsed intent row shows its done line (`done`, else verify.expected), a "That is right" button and a
    visible way to rewrite it or ask the agent; the Check page lists every intent with its done line."""
    page, _ = calm
    page.mouse.move(2, 2)
    plan = json.loads((SKILL / "examples" / "mocks" / "plan.json").read_text(encoding="utf-8"))
    lines = {i["id"]: i.get("done") or i["verify"]["expected"] for i in plan["intents"]}
    lines["i-sure"] = DONE_SURE
    for cid, line in lines.items():
        row = page.locator(f'.card[data-id="{cid}"]')
        assert "open" not in row.get_attribute("class").split()
        done = row.locator(".card-head .done-line")
        assert done.is_visible() and line in done.inner_text() and "done when" in done.inner_text().lower()
        assert row.locator(".card-head").get_by_role("button", name="That is right").is_visible()
        assert row.locator(".card-head").get_by_role("button", name=re.compile("Rewrite or ask")).is_visible()
    row = page.locator('.card[data-id="i-sure"]')
    row.locator(".card-head").get_by_role("button", name=re.compile("Rewrite or ask")).click()
    assert "open" in row.get_attribute("class").split()
    assert row.locator("textarea.say-box").is_visible()
    assert row.locator(".card-body").get_by_role("button", name="Ask", exact=True).is_visible()
    _rail(page, "Check")
    check = page.locator("#checkPage")
    assert check.get_by_role("heading", name="Check your plan").is_visible()
    for cid, line in lines.items():
        title = next(i["title"] for i in plan["intents"] if i["id"] == cid)
        item = check.locator(f'[data-check="{cid}"]')
        assert title in item.inner_text() and line in item.inner_text()
        assert item.get_by_role("button", name="Change").is_visible()
    assert "Read-only mail" in check.locator('[data-check="b-mail"]').inner_text()
    assert check.locator('[data-check="d-undo"]').is_visible() and check.locator('[data-check="fork-linking"]').is_visible()


def test_done_line_strip_sits_above_a_decision_that_depends_on_an_intent(calm: tuple[Page, Path]) -> None:
    """A decision with dependsOn on an intent shows that intent's done line as a strip; one without shows none."""
    page, _ = calm
    _rail(page, "Decisions")
    page.get_by_role("button", name="All", exact=True).click()
    undo, fork = page.locator('.card[data-id="d-undo"]'), page.locator('.card[data-id="fork-linking"]')
    undo.locator(".card-head").click()
    fork.locator(".card-head").click()
    strip = undo.locator(".done-strip")
    assert strip.is_visible() and DONE_SURE in strip.inner_text()
    assert fork.locator(".done-strip").count() == 0


def test_done_line_confirm_lives_only_on_the_check_page(calm: tuple[Page, Path]) -> None:
    """Moving on is never blocked; the confirm button is only on the Check page, labelled "Confirm and build this",
    and it sends the finalize round."""
    page, out = calm
    confirm = page.get_by_role("button", name="Confirm and build this")
    assert not confirm.is_visible() and not page.locator("#finalize").is_visible()
    page.get_by_role("button", name=re.compile(r"^Next: 2 decisions")).click()  # nothing agreed yet: still goes on
    assert page.get_by_role("navigation", name="Plan steps").get_by_role(
        "button", name=re.compile("Decisions")).get_attribute("aria-current") == "step"
    assert not confirm.is_visible() and not page.locator("#finalize").is_visible()
    _rail(page, "Check")
    assert confirm.is_visible() and page.locator("#finalize").is_visible()
    page.on("dialog", lambda d: d.accept())
    confirm.click()
    page.wait_for_timeout(800)
    rounds = [json.loads(ln) for ln in out.read_text().splitlines() if ln.startswith("{")]
    final = [r for r in rounds if r.get("action") == "finalize"]
    assert final and {"d-undo", "i-sure", "b-mail"} <= {c["id"] for c in final[0]["cards"]}


def test_done_line_change_opens_the_card_and_returns_to_check(calm: tuple[Page, Path]) -> None:
    """Change on a Check line opens that card; a pick there returns to the Check page, which shows the new pick."""
    page, _ = calm
    _rail(page, "Check")
    page.locator('#checkPage [data-check="d-undo"]').get_by_role("button", name="Change").click()
    page.wait_for_timeout(300)
    card = page.locator('.card[data-id="d-undo"]')
    assert card.is_visible() and "open" in card.get_attribute("class").split()
    card.locator(".card-body .opts").get_by_role("button", name="A week").click()
    page.wait_for_timeout(300)
    assert page.locator("#checkPage").is_visible()
    assert "A week" in page.locator('#checkPage [data-check="d-undo"]').inner_text()
    page.locator('#checkPage [data-check="i-unsure"]').get_by_role("button", name="Change").click()
    intent = page.locator('.card[data-id="i-unsure"]')
    assert intent.is_visible() and "open" in intent.get_attribute("class").split()
    page.get_by_role("button", name="Back to check your plan").click()
    assert page.locator("#checkPage").is_visible()


def test_focus_all_one_card_at_a_time_or_the_whole_list(calm: tuple[Page, Path]) -> None:
    """Focus (the default) shows one card with "n of m" and Back/Next named for where they go; All shows every
    decision collapsed; the choice survives a reload."""
    page, _ = calm
    _rail(page, "Decisions")
    focus, every = page.get_by_role("button", name="Focus", exact=True), page.get_by_role("button", name="All", exact=True)
    assert focus.get_attribute("aria-pressed") == "true"
    cards = page.locator("#phaseDecisions .card")
    visible = lambda: [c.get_attribute("data-id") for c in cards.all() if c.is_visible()]  # noqa: E731
    count = page.locator("#focusCount")
    assert visible() == ["fork-linking"] and count.inner_text() == "1 of 2"
    assert page.get_by_role("button", name=re.compile("^Back: ")).inner_text().lower() == "back: outcome"
    page.get_by_role("button", name="Next: How long does Undo stay?").click()
    assert visible() == ["d-undo"] and count.inner_text() == "2 of 2"
    page.get_by_role("button", name=re.compile("^Back: ")).click()
    assert visible() == ["fork-linking"] and count.inner_text() == "1 of 2"
    page.get_by_role("button", name="Next: How long does Undo stay?").click()
    page.get_by_role("button", name="Next: check your plan").click()
    assert page.locator("#checkPage").is_visible()
    page.get_by_role("button", name="Back: decisions").click()
    assert visible() == ["d-undo"]
    every.click()
    assert sorted(visible()) == ["d-undo", "fork-linking"]
    assert page.locator("#phaseDecisions .card.open").count() == 0
    assert every.get_attribute("aria-pressed") == "true"
    page.reload()
    page.wait_for_timeout(1500)
    _rail(page, "Decisions")
    assert page.get_by_role("button", name="All", exact=True).get_attribute("aria-pressed") == "true"
    assert sorted(visible()) == ["d-undo", "fork-linking"]
    page.get_by_role("button", name="Focus", exact=True).click()
    page.reload()
    page.wait_for_timeout(1500)
    _rail(page, "Decisions")
    assert page.get_by_role("button", name="Focus", exact=True).get_attribute("aria-pressed") == "true"
    assert len(visible()) == 1


def test_only_what_is_left_sits_by_expand_all_in_all_view(calm: tuple[Page, Path]) -> None:
    """"Only what is left" is a quiet toggle in the Decisions foot next to Expand all, shown in All view only, with
    the count of decisions still open; on, it hides an answered decision and the count drops."""
    page, _ = calm
    _rail(page, "Decisions")
    foot = page.locator("#decFoot")
    toggle = foot.get_by_role("button", name=re.compile("^Only what is left"))
    assert not toggle.is_visible()  # Focus
    page.get_by_role("button", name="All", exact=True).click()
    assert toggle.is_visible() and foot.get_by_role("button", name="Expand all").is_visible()
    assert toggle.inner_text().strip() == "Only what is left (2)"
    assert toggle.get_attribute("aria-pressed") == "false"
    toggle.click()
    assert toggle.get_attribute("aria-pressed") == "true"
    undo, fork = page.locator('.card[data-id="d-undo"]'), page.locator('.card[data-id="fork-linking"]')
    assert undo.is_visible() and fork.is_visible()
    undo.locator(".card-head").click()
    undo.locator(".card-body .opts").get_by_role("button", name="A week").click()
    _leave(page)
    assert not undo.is_visible() and fork.is_visible()
    assert toggle.inner_text().strip() == "Only what is left (1)"
    toggle.click()
    assert undo.is_visible() and toggle.get_attribute("aria-pressed") == "false"
    toggle.click()
    _rail(page, "Outcome")  # the filter is for decisions only
    page.locator('.card[data-id="i-sure"] .card-head').get_by_role("button", name="That is right").click()
    _leave(page)
    assert page.locator('.card[data-id="i-sure"]').is_visible()
    _rail(page, "Decisions")
    page.get_by_role("button", name="Focus", exact=True).click()
    assert not toggle.is_visible()


def test_only_what_is_left_drops_the_heading_of_a_section_it_empties(calm: tuple[Page, Path]) -> None:
    """With "Only what is left" on, a section whose every decision is answered drops its heading and hint too, so
    the filter does not leave empty headers behind; the design section, with its fork still open, keeps its heading; turning the
    filter off brings the heading back."""
    page, _ = calm
    _rail(page, "Decisions")
    page.get_by_role("button", name="All", exact=True).click()
    page.locator("#decFoot").get_by_role("button", name=re.compile("^Only what is left")).click()
    undo = page.locator('.card[data-id="d-undo"]')
    undo.locator(".card-head").click()
    undo.locator(".card-body .opts").get_by_role("button", name="A week").click()
    _leave(page)
    assert not undo.is_visible()
    assert not page.locator("#decisionsWrap > h2").is_visible()
    assert page.locator("#designWrap > h2").is_visible() and page.locator('.card[data-id="fork-linking"]').is_visible()
    page.locator("#decFoot").get_by_role("button", name=re.compile("^Only what is left")).click()
    assert page.locator("#decisionsWrap > h2").is_visible() and undo.is_visible()


def test_expand_all_opens_every_decision_and_nothing_else(calm: tuple[Page, Path]) -> None:
    """Expand all shows in All view only; it opens every decision card and nothing outside the Decisions screen."""
    page, _ = calm
    _rail(page, "Decisions")
    expand = page.locator("#decFoot").get_by_role("button", name="Expand all")
    assert not expand.is_visible()
    page.get_by_role("button", name="All", exact=True).click()
    expand.click()
    for cid in ("fork-linking", "d-undo"):
        assert "open" in page.locator(f'.card[data-id="{cid}"]').get_attribute("class").split(), cid
    assert page.locator("#decFoot").get_by_role("button", name="Collapse all").is_visible()
    outside = page.evaluate("[...document.querySelectorAll('.card.open')].filter((c) => !c.closest('#phaseDecisions')).length")
    assert outside == 0


def test_tab_reaches_every_tool_on_a_row(calm: tuple[Page, Path]) -> None:
    """Keyboard only, pointer away: Tab from "That is right" on row 1 reaches Rewrite or ask the agent, Show me and ✕
    before row 2, and each is visible when it has focus."""
    page, _ = calm
    page.mouse.move(2, 2)
    row = page.locator("#intents .card").first
    assert row.get_attribute("data-id") == "i-sure"
    row.locator(".card-head").get_by_role("button", name="That is right").focus()
    seen = []
    for _ in range(8):
        page.keyboard.press("Tab")
        page.wait_for_timeout(250)
        info = page.evaluate("""() => { const e = document.activeElement, c = e.closest('.card');
            return { text: e.textContent.trim(), row: c ? c.dataset.id : null,
                     shown: e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) && Number(getComputedStyle(e).opacity) > 0.5 }; }""")
        if info["row"] != "i-sure":
            break
        assert info["shown"], info
        seen.append(info["text"])
    for tool in ("Rewrite or ask the agent", "Show me", "✕"):
        assert any(tool in t for t in seen), (tool, seen)


def test_a_phone_shows_the_drag_handle_inside_an_opened_row(calm: tuple[Page, Path]) -> None:
    """At 390 wide a closed row hides the drag handle; an opened row shows it, inside the screen."""
    page, _ = calm
    page.set_viewport_size({"width": 390, "height": 844})
    row = page.locator('.card[data-id="i-sure"]')
    grip = row.locator(".grip")
    assert not grip.is_visible()
    row.locator(".card-title").click()
    assert "open" in row.get_attribute("class").split()
    assert grip.is_visible()
    box = grip.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= 390


def test_the_save_mark_reads_saved_after_a_pick(calm: tuple[Page, Path]) -> None:
    """After a pick the mark by the title reads as saved."""
    page, _ = calm
    page.locator('.card[data-id="i-sure"] .card-head').get_by_role("button", name="That is right").click()
    mark = page.locator("#phaseBar #savestate")
    page.wait_for_function("document.getElementById('savestate').textContent.startsWith('Saved')", timeout=5000)
    assert mark.is_visible() and mark.inner_text().strip() == "Saved ✓"
    assert "ok" in mark.get_attribute("class").split()


def test_old_copy_has_no_long_dashes(calm: tuple[Page, Path]) -> None:
    """The how-it-works line and the done message read with a colon or comma, no em or en dash."""
    page, _ = calm
    howto = page.locator("#howtoD > summary").text_content()
    assert "How this deck works" in howto and "—" not in howto and "–" not in howto
    _rail(page, "Check")
    page.on("dialog", lambda d: d.accept())
    page.get_by_role("button", name="Confirm and build this").click()
    page.wait_for_timeout(800)
    done = page.locator("#done").inner_text()
    assert "Plan finalized" in done and "—" not in done and "–" not in done


# the controls a person sees: buttons, links, inputs and summaries drawn on screen and inside the viewport
VISIBLE_CONTROLS = """() => [...document.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, summary')]
  .filter((e) => {
    if (!e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) return false;
    const r = e.getBoundingClientRect();
    return r.width > 0 && r.height > 0 && r.bottom > 0 && r.top < innerHeight && r.right > 0 && r.left < innerWidth;
  }).map((e) => (e.getAttribute('aria-label') || e.textContent).trim().slice(0, 40))"""


def test_first_open_is_quiet(mocks: tuple[Page, Path]) -> None:
    """The first screen is the calm one that was picked: at 1280 (the mock's 1280x800) at most 14 controls in view
    with the pointer away from the rows, no left list and no dock; at 390 the first done line is fully on screen
    without scrolling and nothing fixed covers the rows."""
    page, _ = mocks
    page.set_viewport_size({"width": 1280, "height": 800})
    page.mouse.move(2, 2)
    page.wait_for_timeout(300)
    controls = page.evaluate(VISIBLE_CONTROLS)
    assert len(controls) <= 14, controls
    assert not page.locator("#toc").is_visible() and not page.locator("#submitbar").is_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    page.reload()
    page.wait_for_timeout(1500)
    first = page.locator("#intents .card").first.locator(".done-line")
    box = first.bounding_box()
    assert box and box["y"] >= 0 and box["y"] + box["height"] <= 844, box
    covered = page.evaluate("""() => [...document.querySelectorAll('body *')].filter((e) => {
        const s = getComputedStyle(e);
        return (s.position === 'fixed' || s.position === 'sticky') && e.checkVisibility() && e.getBoundingClientRect().height > 0;
      }).map((e) => e.id || e.className)""")
    assert covered == [], covered


def test_send_round_lives_on_check(mocks: tuple[Page, Path]) -> None:
    """"Send back for another round" is only on the Check page, left of the confirm button, and sends a send-round."""
    page, out = mocks
    send = page.get_by_role("button", name="Send back for another round")
    page.locator('.card[data-id="i-sure"] .card-head').get_by_role("button", name="That is right").click()
    assert not send.is_visible()
    _decisions(page)
    assert not send.is_visible()
    _rail(page, "Check")
    assert send.is_visible() and send.is_enabled()
    assert send.bounding_box()["x"] < page.locator("#finalize").bounding_box()["x"]
    send.click()
    page.wait_for_timeout(800)
    rounds = [json.loads(ln) for ln in out.read_text().splitlines() if ln.startswith("{")]
    assert any(r.get("action") == "send-round" for r in rounds)


def _serve_once(plan: Path) -> None:
    """Start serve_plan.py on a plan until it prints its URL, then stop it."""
    proc = subprocess.Popen([sys.executable, str(SKILL / "serve_plan.py"), "--plan", str(plan), "--no-open",
                             "--timeout", "30"], stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    try:
        for line in proc.stderr:
            if "open this URL to review" in line:
                return
        pytest.fail("serve_plan.py did not start")
    finally:
        proc.kill()
        proc.wait()


def _plan_in(folder: Path) -> Path:
    folder.mkdir(parents=True)
    (folder / "plan.json").write_text(json.dumps({"title": "t", "intents": []}), encoding="utf-8")
    return folder / "plan.json"


def test_gitignore_rule_is_added_once_for_a_plan_in_a_repo(tmp_path: Path) -> None:
    """A deck in a cycle's .work/ gets `cycles/*/.work/`, a deck anywhere else gets the files the deck writes
    ignored (its finished plan files kept), each once however often it is served."""
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    work = _plan_in(repo / "cycles" / "2026-11-29-01-x" / ".work")
    other = _plan_in(repo / "design" / "plans" / "dark")
    for plan in (work, work, other, other):
        _serve_once(plan)
    lines = (repo / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert lines.count("cycles/*/.work/") == 1
    assert lines.count("/design/plans/dark/plan.answers.json") == 1
    assert "/design/plans/dark/plan.questions.json" in lines and "/design/plans/dark/transcripts/" in lines
    (repo / "design" / "plans" / "dark" / "2026-11-29-dark-plan.md").write_text("x", encoding="utf-8")
    (repo / "design" / "plans" / "dark" / "plan.answers.json").write_text("{}", encoding="utf-8")
    status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=all"],
                            capture_output=True, text=True, check=True).stdout
    assert "2026-11-29-dark-plan.md" in status and "plan.answers.json" not in status and ".work" not in status


def test_gitignore_nothing_is_written_outside_a_repo(tmp_path: Path) -> None:
    plan = _plan_in(tmp_path / "loose")
    _serve_once(plan)
    assert not (tmp_path / ".gitignore").exists() and not (tmp_path / "loose" / ".gitignore").exists()


def test_gitignore_rule_leaves_your_own_files_in_git(tmp_path: Path) -> None:
    """A deck served from a new folder that also holds your own files hides only the files the deck writes (the
    answers, the questions, uploaded transcripts): your files, the plan and its screens stay in `git status`."""
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    folder = repo / "docs" / "dark-mode"
    plan = _plan_in(folder)
    for name in ("intent.md", "spec.md", "plan.answers.json", "plan.questions.json"):
        (folder / name).write_text("x", encoding="utf-8")
    for sub, name in (("transcripts", "talk.txt"), ("files", "a.html")):
        (folder / sub).mkdir()
        (folder / sub / name).write_text("x", encoding="utf-8")
    _serve_once(plan)
    status = subprocess.run(["git", "-C", str(repo), "status", "--porcelain", "--untracked-files=all"],
                            capture_output=True, text=True, check=True).stdout
    for seen in ("intent.md", "spec.md", "docs/dark-mode/plan.json", "files/a.html"):
        assert seen in status, seen
    for hidden in ("plan.answers.json", "plan.questions.json", "transcripts/talk.txt"):
        assert hidden not in status, hidden


def test_gitignore_that_is_not_utf8_does_not_stop_the_deck(tmp_path: Path) -> None:
    """A repo whose .gitignore cannot be read as UTF-8 is left as it is, and the deck still opens."""
    repo = tmp_path / "repo"
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    (repo / ".gitignore").write_bytes(b"caf\xe9/\n")
    _serve_once(_plan_in(repo / "docs" / "dark"))
    assert (repo / ".gitignore").read_bytes() == b"caf\xe9/\n"


# ===== the second build: the open decision card, quiet rows, one accent, Decide the rest for me =====

WHY_SAVE = "it decides whether the choice follows people across devices"


def _card_plan(root: Path) -> None:
    """The calm plan plus the card from the picked mock (a `why`, a `recommended`, options with a line of cost, a
    thread, building and tradeoffs) and a decision that recommends Approve. d-undo has neither field (an old card)."""
    _calm_plan(root)
    plan = json.loads((root / "plan.json").read_text(encoding="utf-8"))
    plan["decisions"] += [
        {"id": "d-save", "title": "Where is the theme choice saved?", "status": "needs-you", "why": WHY_SAVE,
         "recommended": "On the account", "summary": "On the account, in this browser, or both.",
         "building": "Where the app remembers Light, Dark or Follow system.",
         "tradeoffs": ["**Account**: one new column", "**Browser**: no server change"],
         "options": [{"label": "On the account", "caption": "Follows you to every device. Needs one new column."},
                     {"label": "In this browser", "caption": "No server change. Each device asks again."}, "Both"],
         "thread": [{"role": "user", "text": "Does the account option work when I am signed out?"},
                    {"role": "agent", "text": "No. Signed out, the app follows the system theme."}]},
        {"id": "d-ship", "title": "Ship behind a flag?", "status": "needs-you", "recommended": "approve",
         "why": "Needs you because a flag means one more release step.", "summary": "A flag for one week."},
    ]
    (root / "plan.json").write_text(json.dumps(plan), encoding="utf-8")


def _serve(root: Path, *extra: str) -> Iterator[tuple[Page, Path]]:
    """Serve root/plan.json on a fresh server; yield the page at 1280 wide and the server's stdout file."""
    out = root / "out.txt"
    proc = subprocess.Popen([sys.executable, str(SKILL / "serve_plan.py"), "--plan", str(root / "plan.json"),
                             "--no-open", "--timeout", "300", *extra], stdout=out.open("w"), stderr=subprocess.PIPE, text=True)
    try:
        for line in proc.stderr:
            m = re.search(r"open this URL to review: (\S+)", line)
            if m:
                for page in _page(m.group(1), 1280):
                    yield page, out
                break
        else:
            pytest.fail("serve_plan.py did not start")
    finally:
        proc.kill()


@pytest.fixture
def card(tmp_path: Path) -> Iterator[tuple[Page, Path]]:
    _card_plan(tmp_path)
    yield from _serve(tmp_path)


@pytest.fixture
def live_card(tmp_path: Path) -> Iterator[tuple[Page, Path]]:
    """The card plan on a --live server: an edit to plan.json redraws the open deck."""
    _card_plan(tmp_path)
    yield from _serve(tmp_path, "--live")


def _open_decision(page: Page, cid: str) -> Locator:
    """Decisions screen, All view, that card opened."""
    _rail(page, "Decisions")
    page.get_by_role("button", name="All", exact=True).click()
    el = page.locator(f'.card[data-id="{cid}"]')
    if "open" not in el.get_attribute("class").split():
        el.locator(".card-title").click()
    return el


def _rounds(out: Path) -> list[dict]:
    return [json.loads(ln) for ln in out.read_text().splitlines() if ln.startswith("{")]


def test_card_layout_reads_top_to_bottom(card: tuple[Page, Path]) -> None:
    """An open decision card, as the picked mock: the question as the heading, one quiet "Needs you because" line,
    the options as rows (label and one line of cost, the recommended one marked), the thread, one text box under
    it with "This is my answer" and "Ask", and building and tradeoffs in one closed Why fold with no fold inside."""
    page, _ = card
    el = _open_decision(page, "d-save")
    heading = el.get_by_role("heading", name="Where is the theme choice saved?")
    assert heading.is_visible()
    why = el.locator(".why")
    assert why.is_visible() and why.inner_text().strip() == f"Needs you because {WHY_SAVE}."
    rows = el.locator(".opts .opt")
    assert rows.count() == 3
    assert "Follows you to every device" in rows.nth(0).inner_text()
    assert el.locator(".rec").count() == 1 and rows.nth(0).locator(".rec").inner_text().lower() == "recommended"
    assert rows.nth(2).locator(".oc").count() == 0  # a plain string option: a label only
    boxes = el.locator("textarea:visible")
    assert boxes.count() == 1
    assert el.get_by_role("button", name="This is my answer").is_visible()
    assert el.get_by_role("button", name="Ask", exact=True).is_visible()
    for gone in ("Ask the agent", "Write your own"):
        assert el.get_by_role("button", name=re.compile(gone)).count() == 0, gone
    thread = el.locator(".thread")
    assert thread.is_visible() and thread.locator(".msg").count() == 2
    fold = el.locator("details.why-fold")
    assert fold.count() == 1 and fold.get_attribute("open") is None
    assert not el.get_by_text("Where the app remembers").is_visible()
    fold.locator("summary").click()
    assert el.get_by_text("Where the app remembers").is_visible() and el.locator(".tradeoffs").is_visible()
    assert fold.locator("details, .sec-toggle, [aria-expanded]").count() == 0
    ys = [x.bounding_box()["y"] for x in (heading, why, rows.nth(0), thread, boxes.first, fold)]
    assert ys == sorted(ys), ys


def test_card_layout_box_stays_under_the_conversation(card: tuple[Page, Path]) -> None:
    """The box sits right under the options until you ask; then it stays below the newest message, also while the
    agent is replying and after the reply, and it keeps the focus and what you are typing."""
    page, _ = card
    el = _open_decision(page, "d-undo")
    box = el.locator("textarea.say-box")

    def top(loc: Locator) -> float:
        return loc.bounding_box()["y"]

    last_row = el.locator(".opts .opt").last.bounding_box()
    assert 0 < top(box) - (last_row["y"] + last_row["height"]) < 30
    assert el.locator(".chat-blk").evaluate("e => getComputedStyle(e).borderTopWidth") == "0px"
    for n, question in enumerate(("Why a day?", "And a week?"), start=1):
        box.fill(question)
        el.get_by_role("button", name="Ask", exact=True).click()
        page.wait_for_timeout(300)
        waiting = el.locator(".chat-await")
        assert waiting.is_visible()
        assert top(el.locator(".thread .msg").last) < top(waiting) < top(box)
        box.press_sequentially("half typed")
        page.evaluate("""([cardId, text]) => fetch("/answer", { method: "POST",
            headers: { "Content-Type": "application/json" }, body: JSON.stringify({ cardId, text }) })""",
                      ["d-undo", f"Reply {n}"])
        el.locator(".thread .msg", has_text=f"Reply {n}").wait_for()
        assert el.locator(".thread .msg").count() == 2 * n
        assert top(el.locator(".thread .msg").last) < top(box)
        assert box.input_value() == "half typed"
        assert box.evaluate("e => e === document.activeElement")


@pytest.mark.parametrize("path", ["answer", "plan"])
@pytest.mark.parametrize(("typed", "scrolled_away"), [("half typed", False), ("half typed", True), ("", False)])
def test_card_layout_a_long_reply_does_not_move_the_box_you_type_in(live_card: tuple[Page, Path], path: str,
                                                                    typed: str, scrolled_away: bool) -> None:
    """A long reply lands above the box, by either way the agent answers. While you are typing, the box stays where it
    is on the screen, with its words and the cursor. With an empty box, or once you scrolled away from the box to read
    something else, the page stays put."""
    page, out = live_card
    el = _open_decision(page, "d-undo")
    box = el.locator("textarea.say-box")
    box.fill("Why a day?")
    el.get_by_role("button", name="Ask", exact=True).click()
    page.wait_for_timeout(500)
    box.press_sequentially(typed)
    if typed:
        box.evaluate("e => e.setSelectionRange(4, 4)")
    if scrolled_away:
        page.set_viewport_size({"width": 1280, "height": 400})
        page.evaluate("scrollTo(0, 0)")
        page.wait_for_timeout(300)
        assert box.bounding_box()["y"] > 400
    box_y, scroll_y = box.bounding_box()["y"], page.evaluate("scrollY")
    reply = "\n\n".join(f"Reply line {n}." for n in range(40))
    if path == "answer":
        page.evaluate("""text => fetch("/answer", { method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ cardId: "d-undo", text }) })""", reply)
    else:
        file = out.parent / "plan.json"
        plan = json.loads(file.read_text(encoding="utf-8"))
        undo = next(d for d in plan["decisions"] if d["id"] == "d-undo")
        undo["thread"] = [{"role": "user", "text": "Why a day?"}, {"role": "agent", "text": reply}]
        plan["rev"] = plan.get("rev", 0) + 1
        file.write_text(json.dumps(plan), encoding="utf-8")
    el.locator(".thread .msg", has_text="Reply line 39.").wait_for()
    page.wait_for_timeout(500)
    assert box.input_value() == typed
    assert box.evaluate("e => e === document.activeElement")
    if typed:
        assert box.evaluate("e => e.selectionStart") == 4
    if typed and not scrolled_away:
        assert abs(box.bounding_box()["y"] - box_y) < 3
    else:
        assert abs(page.evaluate("scrollY") - scroll_y) < 3


def test_card_layout_old_cards_and_approve_cards(card: tuple[Page, Path]) -> None:
    """A decision with no `why` and no `recommended` shows no line and no mark; Approve / Reject / Your call show as
    the same rows; `recommended` may name one of them."""
    page, _ = card
    old = _open_decision(page, "d-undo")
    assert old.locator(".why").count() == 0 and old.locator(".rec").count() == 0
    assert [r.inner_text().split("\n")[0].strip() for r in old.locator(".opts .opt").all()] == ["A day", "A week"]
    ship = _open_decision(page, "d-ship")
    rows = ship.locator(".opts .opt-row")
    assert rows.count() == 3
    assert rows.nth(0).locator(".ot").text_content().replace("Recommended", "").strip() == "Approve"
    assert rows.nth(0).locator(".rec").count() == 1
    assert ship.locator(".why").inner_text().strip() == "Needs you because a flag means one more release step."


def test_card_layout_one_box_answers_or_asks(card: tuple[Page, Path]) -> None:
    """"This is my answer" stores the words as the card's answer (it was the own-words box); "Ask" sends them to the
    agent (it was the ask box) and the question shows in the thread above the box."""
    page, out = card
    el = _open_decision(page, "d-save")
    box = el.locator("textarea:visible")
    box.fill("Keep it on the account, and fall back to the browser.")
    el.get_by_role("button", name="This is my answer").click()
    page.wait_for_timeout(300)
    assert "answered" in el.get_attribute("class").split()
    if "open" not in el.get_attribute("class").split():
        el.locator(".card-title").click()
    box = el.locator("textarea:visible")
    box.fill("Does Both cost a second column?")
    el.get_by_role("button", name="Ask", exact=True).click()
    page.wait_for_timeout(500)
    assert box.input_value() == ""
    assert "Does Both cost a second column?" in el.locator(".thread").inner_text()
    asks = json.loads((out.parent / "plan.questions.json").read_text(encoding="utf-8"))
    assert any(q["cardId"] == "d-save" and q["text"] == "Does Both cost a second column?" for q in asks)
    _rail(page, "Check")
    page.get_by_role("button", name="Send back for another round").click()
    page.wait_for_timeout(800)
    sent = next(r for r in _rounds(out) if r.get("action") == "send-round")
    save = next(c for c in sent["cards"] if c["id"] == "d-save")
    assert save["answer"] == "Keep it on the account, and fall back to the browser."


def test_card_layout_quiet_row(card: tuple[Page, Path]) -> None:
    """A collapsed decision row shows the title, the summary and one action, Accept with the recommended pick; the
    drag handle, the arrow and ✕ show on hover or keyboard focus and stay in the Tab order. After Accept the row
    says what was picked."""
    page, _ = card
    _rail(page, "Decisions")
    page.get_by_role("button", name="All", exact=True).click()
    page.mouse.move(2, 2)
    page.wait_for_timeout(200)
    row = page.locator('.card[data-id="d-save"]')
    head = row.locator(".card-head")
    shown = head.evaluate("""(h) => [...h.querySelectorAll('button, .grip, .chev, .chip')].filter((e) =>
        e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })).map((e) => e.textContent.trim())""")
    assert shown == ["Accept: On the account"], shown
    assert row.locator(".card-title .s").first.is_visible()
    accept = head.get_by_role("button", name="Accept: On the account")
    accept.focus()
    seen = []
    for _ in range(4):
        page.keyboard.press("Tab")
        info = page.evaluate("""() => { const e = document.activeElement, c = e.closest('.card');
            return { text: e.textContent.trim(), row: c ? c.dataset.id : null,
                     shown: e.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) }; }""")
        if info["row"] != "d-save":
            break
        assert info["shown"], info
        seen.append(info["text"])
    assert "✕" in seen, seen
    accept.click()
    page.wait_for_timeout(300)
    assert "You picked: On the account" in row.locator(".card-head").inner_text()
    assert not head.get_by_role("button", name=re.compile("^Accept")).is_visible()
    page.set_viewport_size({"width": 390, "height": 844})
    other = page.locator('.card[data-id="d-undo"]')
    assert not other.locator(".icon-btn.drop").evaluate("e => e.checkVisibility({ checkOpacity: true })")
    other.locator(".card-title").click()
    assert other.locator(".icon-btn.drop").evaluate("e => e.checkVisibility({ checkOpacity: true })")
    assert page.evaluate("document.documentElement.scrollWidth") <= 390


def test_card_layout_one_accent(card: tuple[Page, Path]) -> None:
    """Only what needs the user carries the accent: chips, answered cards, threads, buttons and the page have no
    per-kind colours or gradients; answered keeps its small green mark."""
    page, _ = card
    style = """(sel) => { const e = document.querySelector(sel), s = getComputedStyle(e);
        return { color: s.color, bg: s.backgroundColor, img: s.backgroundImage, border: s.borderTopColor }; }"""
    _everything(page, "Agent calls")
    agent_chip = page.evaluate(style, '.card[data-id="d-agent"] .chip')
    fyi_chip = page.evaluate(style, '.card[data-id="d-fyi"] .chip')
    assert agent_chip == fyi_chip
    page.get_by_role("dialog", name="Everything else").get_by_role("button", name="Close").click()
    el = _open_decision(page, "d-undo")
    el.locator(".opts").get_by_role("button", name="A week").click()
    page.wait_for_timeout(200)
    plain = page.evaluate(style, '.card[data-id="fork-linking"]')
    answered = page.evaluate(style, '.card[data-id="d-undo"]')
    assert answered["border"] == plain["border"] and answered["img"] == "none"
    mark = page.evaluate(style, '.card[data-id="d-undo"] .state')
    ok = page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--ok').trim()")
    assert mark["color"] != plain["color"] and ok
    save = _open_decision(page, "d-save")
    user, agent = (page.evaluate(style, f'.card[data-id="d-save"] .thread .msg:nth-child({n})') for n in (1, 2))
    assert user["bg"] == agent["bg"]
    assert page.evaluate(style, "body")["img"] == "none"
    for sel in ("#decNext", "#finalize"):
        assert page.evaluate(style, sel)["img"] == "none", sel
    assert save.is_visible()


def test_card_layout_old_copy_has_no_long_dashes(card: tuple[Page, Path]) -> None:
    """The choices on intents and the fence and the step titles read with a colon or comma, no em or en dash."""
    page, _ = card
    row = page.locator('.card[data-id="b-mail"]')
    row.locator(".card-title").click()
    words = row.locator(".card-body .opts").inner_text()
    assert "Not needed, drop it" in words and "Not quite: see my notes" in words
    intent = page.locator('.card[data-id="i-sure"]')
    intent.locator(".card-title").click()
    for text in (words, intent.locator(".card-body").inner_text()):
        assert "—" not in text and "–" not in text
    _everything(page, "Steps")
    title = page.locator("#steps .card .card-title .t").first.inner_text()
    assert title.startswith("Step 1: ") and "—" not in title


def test_decide_rest_picks_the_recommended_and_marks_it(card: tuple[Page, Path]) -> None:
    """Decide the rest for me sets every open needs-you decision that has a `recommended` to it, marks it as the
    agent's pick, says how many are left, and the round carries `decidedByAgent`; a card already answered and one
    with no recommendation are not touched; one click on a row clears the mark."""
    page, out = card
    _rail(page, "Decisions")
    page.get_by_role("button", name="All", exact=True).click()
    fork = page.locator('.card[data-id="fork-linking"]')
    fork.locator(".card-title").click()
    assert fork.locator(".fl-row").nth(2).locator(".rec").count() == 1  # the design question recommends C
    fork.locator(".fl-row").nth(1).get_by_role("button", name="Pick").click()  # the user picks B themselves
    undo = page.locator('.card[data-id="d-undo"]')
    foot = page.locator("#decFoot")
    btn = foot.get_by_role("button", name="Decide the rest for me")
    assert btn.is_visible()
    btn.click()
    page.wait_for_timeout(300)
    note = foot.locator(".decide-note").inner_text()
    assert "Picked 2" in note and "1 left" in note, note  # d-save and d-ship picked; d-undo has no recommendation
    for cid, said in (("d-save", "On the account"), ("d-ship", "Approve")):
        el = page.locator(f'.card[data-id="{cid}"]')
        assert "answered" in el.get_attribute("class").split(), cid
        assert "agent picked" in el.locator(".card-head").inner_text().lower(), cid
    assert "agent picked" not in fork.locator(".card-head").inner_text().lower()
    assert "answered" not in undo.get_attribute("class").split()
    _rail(page, "Check")
    assert "agent's pick" in page.locator('#checkPage [data-check="d-save"]').inner_text()
    assert "agent's pick" not in page.locator('#checkPage [data-check="fork-linking"]').inner_text()
    page.get_by_role("button", name="Send back for another round").click()
    page.wait_for_timeout(800)
    sent = next(r for r in _rounds(out) if r.get("action") == "send-round")
    cards = {c["id"]: c for c in sent["cards"]}
    assert cards["d-save"]["choice"] == "On the account" and cards["d-save"]["decidedByAgent"] is True
    assert cards["d-ship"]["choice"] == "approve" and cards["d-ship"]["decidedByAgent"] is True
    assert "decidedByAgent" not in cards["fork-linking"] and cards["fork-linking"]["choice"] == "B. Ask me first"
    assert "decidedByAgent" not in cards["d-undo"] and cards["d-undo"]["choice"] is None


def test_decide_rest_one_click_undoes_it_per_card(card: tuple[Page, Path]) -> None:
    """From the Check page: the button is there too; then picking another option on a card clears its mark."""
    page, out = card
    _rail(page, "Check")
    btn = page.locator("#phaseCheck").get_by_role("button", name="Decide the rest for me")
    assert btn.is_visible()
    btn.click()
    page.wait_for_timeout(300)
    assert "agent's pick" in page.locator('#checkPage [data-check="d-save"]').inner_text()
    assert "left" in page.locator("#phaseCheck .decide-note").inner_text()
    page.locator('#checkPage [data-check="d-save"]').get_by_role("button", name="Change").click()
    el = page.locator('.card[data-id="d-save"]')
    el.locator(".opts").get_by_role("button", name="Both").click()
    page.wait_for_timeout(300)
    assert "agent's pick" not in page.locator('#checkPage [data-check="d-save"]').inner_text()
    page.locator('#checkPage [data-check="d-ship"]').get_by_role("button", name="Change").click()
    ship = page.locator('.card[data-id="d-ship"]')
    ship.locator(".opts .opt-row.sel").click()  # one click on the agent's pick takes it back
    page.wait_for_timeout(300)
    _rail(page, "Check")
    page.get_by_role("button", name="Send back for another round").click()
    page.wait_for_timeout(800)
    cards = {c["id"]: c for c in next(r for r in _rounds(out) if r.get("action") == "send-round")["cards"]}
    assert cards["d-save"]["choice"] == "Both" and "decidedByAgent" not in cards["d-save"]
    assert cards["d-ship"]["choice"] is None and "decidedByAgent" not in cards["d-ship"]


# the contrast of every visible, enabled button: its text colour against the colour really behind it (the first
# non-transparent background up the tree, blended down to an opaque one), worked out in the page. A canvas turns any
# CSS colour (rgb, oklch, color-mix) into sRGB numbers.
BUTTON_CONTRAST = """() => {
  const cx = document.createElement('canvas').getContext('2d', { willReadFrequently: true });
  const rgba = (c) => { cx.clearRect(0, 0, 1, 1); cx.fillStyle = '#000'; cx.fillStyle = c; cx.fillRect(0, 0, 1, 1);
    const d = cx.getImageData(0, 0, 1, 1).data; return [d[0], d[1], d[2], d[3] / 255]; };
  const over = (top, under) => [0, 1, 2].map((i) => top[i] * top[3] + under[i] * (1 - top[3])).concat(1);
  const behind = (e) => {
    const layers = [];
    for (let n = e; n; n = n.parentElement) {
      const c = rgba(getComputedStyle(n).backgroundColor);
      if (c[3] > 0) layers.push(c);
      if (c[3] >= 1) break;
    }
    let base = layers.length && layers[layers.length - 1][3] >= 1 ? layers.pop() : [255, 255, 255, 1];
    while (layers.length) base = over(layers.pop(), base);
    return base;
  };
  const lum = (c) => { const [r, g, b] = c.slice(0, 3).map((v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
  return [...document.querySelectorAll('button')].filter((b) => !b.disabled
      && b.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true }) && b.textContent.trim()
      && b.getBoundingClientRect().width > 0)
    .map((b) => {
      const bg = behind(b), fg = over(rgba(getComputedStyle(b).color), bg);
      const [hi, lo] = [lum(fg), lum(bg)].sort((x, y) => y - x);
      return { text: b.textContent.trim().slice(0, 40), ratio: Math.round(((hi + 0.05) / (lo + 0.05)) * 100) / 100 };
    });
}"""


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_card_layout_every_button_reads_in_both_themes(card: tuple[Page, Path], theme: str) -> None:
    """At rest (pointer away), every visible button on Outcome, Decisions (Focus, and All with one card open) and
    Check has text with a contrast of at least 4.5 against what is behind it, in the light and the dark theme."""
    page, _ = card
    page.evaluate(f"document.documentElement.dataset.theme = '{theme}'")
    seen, low = [], []

    def check(where: str) -> None:
        page.mouse.move(2, 2)
        page.wait_for_timeout(250)
        found = page.evaluate(BUTTON_CONTRAST)
        low.extend((where, b) for b in found if b["ratio"] < 4.5)
        seen.extend(b["text"] for b in found)

    check("outcome")
    _rail(page, "Decisions")
    page.get_by_role("button", name="Focus", exact=True).click()
    check("decisions focus")
    _open_decision(page, "d-save")
    check("decisions all")
    _rail(page, "Check")
    check("check")
    assert not low, (theme, low)
    for quiet in ("Decide the rest for me", "Back: outcome", "Expand all", "Back: decisions", "This is my answer"):
        assert any(quiet in t for t in seen), (quiet, seen)


def test_card_layout_tab_title_has_no_long_dashes(card: tuple[Page, Path]) -> None:
    """The browser tab reads without an em or en dash."""
    page, _ = card
    title = page.title()
    assert title and "—" not in title and "–" not in title, title


def test_card_layout_all_view_headings_are_plain(card: tuple[Page, Path]) -> None:
    """In All view the Decisions headings are the same plain small-caps labels as on Outcome: words only, no emoji,
    no count, no ? button, no fold button."""
    page, _ = card
    _rail(page, "Decisions")
    page.get_by_role("button", name="All", exact=True).click()
    heads = page.locator("#phaseDecisions h2:visible")
    assert heads.count() >= 2
    outcome = page.evaluate("""() => { const s = getComputedStyle(document.querySelector('#intentsWrap > h2'));
        return [s.fontSize, s.textTransform, s.letterSpacing, s.color]; }""")
    for h in heads.all():
        text = h.inner_text().strip()
        assert re.fullmatch(r"[A-Za-z ]+", text), text
        assert "answered" not in text.lower() and "?" not in text
        assert h.locator("button").count() == 0, text
        assert h.evaluate("""(e) => { const s = getComputedStyle(e);
            return [s.fontSize, s.textTransform, s.letterSpacing, s.color]; }""") == outcome, text
    assert {h.inner_text().strip().lower() for h in heads.all()} >= {"the design", "your decisions"}


def test_card_layout_intent_and_fence_use_one_box(card: tuple[Page, Path]) -> None:
    """An opened intent or fence row has the decision card's one box with "This is my answer" and "Ask", under
    the thread, and Rewrite for the words themselves; no separate own-words or ask-the-agent tools. The round keeps
    `answer`, `question` and `edit` as before."""
    page, out = card
    row = page.locator('.card[data-id="i-sure"]')
    row.locator(".card-head").get_by_role("button", name=re.compile("Rewrite or ask")).click()
    assert "open" in row.get_attribute("class").split()
    body = row.locator(".card-body")
    assert body.locator("textarea:visible").count() == 1
    for name in ("This is my answer", "Ask", "Rewrite"):
        assert body.get_by_role("button", name=name, exact=True).is_visible(), name
    for gone in ("Ask the agent", "Write your own", "Edit"):
        assert body.get_by_role("button", name=re.compile(gone)).count() == 0, gone
    box = body.locator("textarea.say-box")
    assert page.evaluate("document.activeElement && document.activeElement.classList.contains('say-box')")
    box.fill("Maya's reply must also keep its thread.")
    body.get_by_role("button", name="This is my answer").click()
    page.wait_for_timeout(300)
    if "open" not in row.get_attribute("class").split():
        row.locator(".card-title").click()
    box.fill("Does an unsure match ever link on its own?")
    body.get_by_role("button", name="Ask", exact=True).click()
    page.wait_for_timeout(500)
    thread = body.locator(".thread")
    assert thread.is_visible() and "Does an unsure match" in thread.inner_text()
    assert box.bounding_box()["y"] > thread.bounding_box()["y"]
    asks = json.loads((out.parent / "plan.questions.json").read_text(encoding="utf-8"))
    assert any(q["cardId"] == "i-sure" and q["text"].startswith("Does an unsure match") for q in asks)
    body.get_by_role("button", name="Rewrite", exact=True).click()
    edit = body.locator("textarea.edit-box")
    assert edit.is_visible() and edit.input_value()
    edit.fill("A reply from Maya lands on Northwind Labs by itself.")
    assert "edited by you" in body.inner_text()
    body.locator(".opts").get_by_role("button", name=re.compile("Not quite")).click()
    assert page.evaluate("document.activeElement && document.activeElement.classList.contains('say-box')")
    fence = page.locator('.card[data-id="b-mail"]')
    fence.locator(".card-title").click()
    fb = fence.locator(".card-body")
    assert fb.locator("textarea:visible").count() == 1
    assert fb.get_by_role("button", name="This is my answer").is_visible()
    assert fb.get_by_role("button", name="Ask", exact=True).is_visible()
    assert fb.get_by_role("button", name=re.compile("Ask the agent|Write your own")).count() == 0
    _rail(page, "Check")
    page.get_by_role("button", name="Send back for another round").click()
    page.wait_for_timeout(800)
    sent = next(r for r in _rounds(out) if r.get("action") == "send-round")
    sure = next(c for c in sent["cards"] if c["id"] == "i-sure")
    assert sure["answer"] == "Maya's reply must also keep its thread."
    assert sure["edit"] == "A reply from Maya lands on Northwind Labs by itself."
    assert sure["choice"] == "reject"


def test_card_layout_change_on_a_design_question_returns_to_check(card: tuple[Page, Path]) -> None:
    """Change on the Check page for a design question (options as screens), then Pick: back on the Check page,
    which shows the pick."""
    page, _ = card
    _rail(page, "Check")
    page.locator('#checkPage [data-check="fork-linking"]').get_by_role("button", name="Change").click()
    fork = page.locator('.card[data-id="fork-linking"]')
    fork.locator(".fl-row").nth(1).get_by_role("button", name="Pick").click()
    page.wait_for_timeout(300)
    assert page.locator("#checkPage").is_visible()
    assert "B. Ask me first" in page.locator('#checkPage [data-check="fork-linking"]').inner_text()


def test_decide_rest_row_reads_agent_picked(card: tuple[Page, Path]) -> None:
    """After Decide the rest for me a row says "Agent picked: X", never "You picked"; a pick of your own says
    "You picked: X"."""
    page, _ = card
    _rail(page, "Decisions")
    page.locator("#decFoot").get_by_role("button", name="Decide the rest for me").click()
    page.wait_for_timeout(300)
    head = page.locator('.card[data-id="d-save"] .card-head').inner_text()
    assert "Agent picked: On the account" in head and "You picked" not in head, head
    el = _open_decision(page, "d-save")
    el.locator(".opts").get_by_role("button", name="Both").click()
    page.wait_for_timeout(300)
    head = el.locator(".card-head").inner_text()
    assert "You picked: Both" in head and "Agent picked" not in head, head


def test_card_layout_open_card_drops_the_summary_when_it_has_a_why(card: tuple[Page, Path]) -> None:
    """Closed, a row shows its summary. Open, a card with a `why` goes question, why line, options: the summary is
    not repeated. A card with no `why` keeps its summary when open."""
    page, _ = card
    _rail(page, "Decisions")
    page.get_by_role("button", name="All", exact=True).click()
    save = page.locator('.card[data-id="d-save"]')
    summary = save.locator(".card-title > .s:not(.pick-line)")
    assert summary.is_visible()
    save.locator(".card-title").click()
    assert not summary.is_visible()
    assert save.locator(".why").is_visible()
    undo = _open_decision(page, "d-undo")
    assert undo.locator(".card-title > .s:not(.pick-line)").is_visible()


def test_card_layout_not_quite_after_change_waits_for_your_words(card: tuple[Page, Path]) -> None:
    """Change on the Check page, then "Reject / change": the card stays open on its box so you can say what to
    change. "This is my answer" goes back to the Check page, which shows the words."""
    page, _ = card
    _rail(page, "Check")
    page.locator('#checkPage [data-check="d-ship"]').get_by_role("button", name="Change").click()
    page.wait_for_timeout(300)
    ship = page.locator('.card[data-id="d-ship"]')
    ship.locator(".opts").get_by_role("button", name=re.compile("Reject")).click()
    page.wait_for_timeout(300)
    assert not page.locator("#checkPage").is_visible()
    assert "open" in ship.get_attribute("class").split()
    assert page.evaluate("document.activeElement && document.activeElement.classList.contains('say-box')")
    ship.locator("textarea.say-box").fill("Two weeks, not one.")
    ship.get_by_role("button", name="This is my answer").click()
    page.wait_for_timeout(300)
    assert page.locator("#checkPage").is_visible()
    assert "Two weeks, not one." in page.locator('#checkPage [data-check="d-ship"]').inner_text()


def test_card_layout_words_typed_but_not_sent_are_kept_and_become_the_answer(card: tuple[Page, Path]) -> None:
    """Words typed in a card's one box and never sent with "This is my answer" or "Ask" survive a reload, show on
    the Check page as that card's answer, and go out with the round."""
    page, out = card
    words = "Both, but the account wins."
    el = _open_decision(page, "d-save")
    el.locator("textarea.say-box").fill(words)
    page.wait_for_timeout(900)  # the autosave
    page.reload()
    page.wait_for_timeout(1500)
    el = _open_decision(page, "d-save")
    assert el.locator("textarea.say-box").input_value() == words
    _rail(page, "Check")
    assert words in page.locator('#checkPage [data-check="d-save"]').inner_text()
    page.get_by_role("button", name="Send back for another round").click()
    page.wait_for_timeout(800)
    sent = next(r for r in _rounds(out) if r.get("action") == "send-round")
    assert next(c for c in sent["cards"] if c["id"] == "d-save")["answer"] == words


def test_done_line_change_shows_a_card_that_only_what_is_left_hid(calm: tuple[Page, Path]) -> None:
    """With "Only what is left" on in All view, Change on an answered decision still lands on a card you can see."""
    page, _ = calm
    _rail(page, "Decisions")
    page.get_by_role("button", name="All", exact=True).click()
    undo = page.locator('.card[data-id="d-undo"]')
    undo.locator(".card-head").click()
    undo.locator(".card-body .opts").get_by_role("button", name="A week").click()
    _leave(page)
    page.locator("#decFoot").get_by_role("button", name=re.compile("^Only what is left")).click()
    assert not undo.is_visible()
    _rail(page, "Check")
    page.locator('#checkPage [data-check="d-undo"]').get_by_role("button", name="Change").click()
    page.wait_for_timeout(300)
    assert undo.is_visible() and "open" in undo.get_attribute("class").split()


def test_card_layout_accept_takes_a_recommended_option_that_is_not_a_screen_flow(tmp_path: Path) -> None:
    """A design question may offer a plain option next to its screen flows. When that plain option is the
    recommended one, Accept on the closed row picks it like any other row."""
    _card_plan(tmp_path)
    plan = json.loads((tmp_path / "plan.json").read_text(encoding="utf-8"))
    fork = next(d for d in plan["decisions"] if d["id"] == "fork-linking")
    fork["options"].append("Leave it as today")
    fork["recommended"] = "Leave it as today"
    (tmp_path / "plan.json").write_text(json.dumps(plan), encoding="utf-8")
    for page, _ in _serve(tmp_path):
        _rail(page, "Decisions")
        page.get_by_role("button", name="All", exact=True).click()
        row = page.locator('.card[data-id="fork-linking"]')
        row.locator(".card-head").get_by_role("button", name="Accept: Leave it as today").click()
        page.wait_for_timeout(300)
        assert "You picked: Leave it as today" in row.locator(".card-head").inner_text()
        assert "answered" in row.get_attribute("class").split()
