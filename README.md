# plan-html

![Stop approving plans that suck. There is a better way: make your agent explain its plan in a way that makes sense, and agree before it builds. Set expectations, set boundaries, talk about each part, and know what it will do](docs/img/social-preview.png)

**Make your agent explain its plan in a way that makes sense.**

**[Install](#install)** · [See a session](#what-a-session-looks-like) · [Try a ready-made plan](#try-it-without-an-agent) · [Demo on YouTube](https://youtu.be/cFwvulWoTE4) · [Why I built it](https://doryzidon.com/blog/stop-approving-plans-you-didnt-read)

Most agent plans are a wall of text. You scroll, approve and hope, then find out
after the build that the agent understood something else.

You can't agree to a plan you don't understand. plan-html breaks it into pieces
you can follow. Say what good looks like, set the boundaries, talk to the agent
about each part, and know what it will do. Here it is in 40 seconds:

![A 40 second walk through a small plan: agree what done looks like, try the mock screens, pick one, check the plan, confirm](docs/img/demo.gif)

plan-html turns your coding agent's plan into a page in your browser. You click
through mock screens of the app, answer the open questions and fix what it got
wrong, all before it writes any code.

I use it every day to plan my own builds. [Try it on your next one](#install).

Works with **Claude Code**, **Codex**, **Cursor** and **Pi**. Runs on your
machine, MIT.

> "As Claude takes on more, I'd noticed I was reading plans less closely, and I
> wanted a way to stay engaged with its choices rather than just hand them off."
>
> Thariq Shihipar, Anthropic, in [The Unreasonable Effectiveness of HTML](https://claude.com/blog/using-claude-code-the-unreasonable-effectiveness-of-html)

⭐ **If this is useful to you, please star the repo.** It is how other people find it.
Not useful, or something is missing? [Tell me why](https://github.com/DoryZi/plan-html/issues/new).

## Install

In Claude Code:

```text
/plugin install plan-html --marketplace DoryZi/plan-html
```

Restart Claude Code, then ask for a plan:

```text
/plan-html add a dark mode toggle to the settings page
```

The plan opens in your browser. Needs Python 3.10 or later, nothing else.

<details>
<summary><b>Codex, Cursor, Pi, older Claude Code, or a plain clone</b></summary>

**Claude Code before 2.1.275:**

```text
/plugin marketplace add DoryZi/plan-html
/plugin install plan-html
```

**Clone it as a skill.** Each tool finds skills in its own folder:

```bash
git clone https://github.com/DoryZi/plan-html ~/.claude/skills/plan-html      # Claude Code, every project
git clone https://github.com/DoryZi/plan-html .claude/skills/plan-html        # Claude Code, this repo only
git clone https://github.com/DoryZi/plan-html ~/.agents/skills/plan-html      # Codex
git clone https://github.com/DoryZi/plan-html ~/.pi/agent/skills/plan-html    # Pi
```

Node is only needed for the lint and test tooling, not to use the skill.

</details>

## What a session looks like

One small plan, start to finish: dark mode for a code snippets app. It is the
ready-made plan in [`examples/dark-mode`](examples/dark-mode), taken through the
deck. The quoted text below is what the tool wrote on that run, copied as is.

![A one minute session in four steps: ask for a plan; agree what good looks like, set a hard boundary, pick the design and the back end; check the plan; get it back in the chat and as plan.md](docs/img/session.gif)

**1. Ask.** You ask your agent for a plan.

```text
/plan-html add a dark mode toggle to the settings page
```

The agent reads your code, writes a plan and opens it in your browser.

**2. Decide.** You answer five things, a click each:

- **What good looks like.** The end result, as two outcomes with a "done when"
  line each. Agree, or rewrite them.
- **A hard boundary.** What must not change. Here: only colours change. No
  layout, text or code changes.
- **The design.** Two ways to add the switch, drawn as mock screens. Try them,
  then pick one.
- **The back end.** Where the choice is saved: on the account, or on this
  device.

A plan does not need screens. Back-end choices are decided the same way.

**3. Check.** The whole plan on one screen: what good looks like, the boundary
and your picks. Nothing is built until you confirm.

**4. Get the plan.** The agent prints it back in the chat:

> Check your plan
>
> You want, and done when:
> - Switch to dark, and it stays. Done when: I pick Dark, reload the page, and it is still dark.
> - Follow my device until I choose. Done when: With nothing picked and my laptop set to dark, Snippets opens dark.
>
> The fence:
> - Only colours change: Dark mode changes colours only. No layout, text or code changes.
>
> Your picks:
> - Where does the dark mode switch live?: A. In Settings
> - Where is the choice saved?: On the account

It also writes `plan.md`, the file the build works from, with the steps to
follow and the checks that prove each outcome:

> 1. **Colours as theme variables** (for `i-switch`): Move the app's colours into one set of variables with a light and a dark value each. Files: web/theme.css. Test: unit.
> 2. **Appearance in Settings** (for `i-switch`): Three choices in Settings: Light, Dark, Follow system. The page changes as soon as one is picked. Files: web/settings.html. Test: browser.
> 3. **Remember the choice** (for `i-switch`): Save the choice and read it before the first paint, so there is no flash of the wrong theme. Files: api/me.py. Test: browser.
>
> | Expected | Intent | Method | Command |
> |---|---|---|---|
> | Choose Dark, reload: the page is still dark. | i-switch | browser test | pytest -k theme_stays |
> | With no choice saved and the device set to dark, the page opens dark. | i-system | browser test | pytest -k theme_follows_system |

The full output is in the repo:
[`plan.md`](examples/dark-mode/result/plan.md) and
[`plan.json`](examples/dark-mode/result/plan.json).

## Try it without an agent

Open a small ready-made plan (dark mode for a code snippets app):

```bash
git clone https://github.com/DoryZi/plan-html && cd plan-html
python3 serve_plan.py --plan examples/dark-mode/plan.json
```

It opens in your browser. Agree what done looks like, try the mock screens, pick
an option and check the plan.

## See both sides before it builds

**The front end: play with the app before it exists.** When the UI matters, the
agent draws 2 or 3 versions as mock screens. Open any of them full size, click
through it, pin a note to a button, and pick the one you want.

![A design question in the deck: two ways to add dark mode, each shown as a strip of mock screens with Try it and Pick buttons](docs/img/mock-screens.png)

**The back end: see how it flows.** Every plan has a diagram of what happens
behind the screens, from the first request to the last step. It sits under
**Everything else**. Click a box and the card that decides it opens.

![The flow diagram: four boxes from the Settings screen, through saving the choice, to every page reading it](docs/img/flow.png)

Screens and flows in one plan, so you check the work end to end. You find out it
is wrong in a minute, not after the build.

## Three screens, then it builds

| | |
|---|---|
| **1. Outcome** | What you want, each with a plain "done when" line, and the fence: what must not change. The agent writes down what it understood, and you correct it. |
| **2. Decisions** | The forks in the design, one at a time. Pick an option, say it your own way or ask a question. Leave the rest to the agent with **Decide the rest for me**. |
| **3. Check** | Every outcome and every pick on one screen, each with a **Change** link. Nothing is built until you confirm. |

The deck opens on the first screen with nothing expanded.

![The Outcome screen: the goal, two outcomes with a done-when line each, and the fence](docs/img/outcome.png)

The steps the agent will follow and the checks that prove the work is done sit
under **Everything else**. Nothing there needs an answer.

The last screen is the whole plan before anything is built. After you confirm,
the agent prints the same summary in the chat.

![Check your plan: what you want, the fence and your two picks, each with a Change link, above the Confirm and build this button](docs/img/check.png)

It is still iterative development. Each round is just a few clicks, and once you
confirm you can send the agent off on a long build and get back what you asked
for.

## Why the plan matters

The plan shapes what you get back more than anything else you give the agent.

- **Spec and design in one step.** Two steps of Anthropic's SDLC playbook, done together in one planning tool.
- **Fewer tokens, better input.** You answer focused questions, so your words go where they count.
- **Less variance.** A tight plan narrows what the agent can get wrong, even when your CLAUDE.md or AGENTS.md is weak.
- **Coming next:** verification loops built into the plan.

<!-- plan-files:start -->
## plan.md and plan.json

When you press **Confirm and build this**, the skill writes two files with the same plan:

- **`plan.md`** is the one to read. Goal, each intent with its done line and its check, the fence, every decision
  with your pick and the discussion, the steps and the final checks table. Builders work from it.
- **`plan.json`** is the same plan as data: the deck's plan with every answer folded in. `plan.md` points to it
  for anything unclear, and the next round or cycle reads it.

Where they go, and when `plan.md` is overwritten:

- A deck in a cycle (`cycles/YYYY-MM-DD-NN-<slug>/.work/`) writes the cycle's own `plan.md` and `plan.json`.
  Finalizing that cycle again (a follow-up round after a build) **overwrites** them. A **new cycle** gets a new
  folder, so the earlier plan is **never overwritten**.
- A deck anywhere else writes `YYYY-MM-DD-<slug>-plan.md` and `-plan.json` next to the live plan. Finalizing
  again **on the same day with the same name overwrites** them; another day or another name writes new files.

The saved answers, the questions and uploaded transcripts are never committed: when the deck is served inside a
git repo, the skill adds an ignore rule for them to `.gitignore` on its own. In a cycle that rule covers the whole
`.work/` folder. Anywhere else it covers only those files, so the live `plan.json` and anything else you keep in
that folder stay visible to git.
<!-- plan-files:end -->

## Also in the box

- **Answer your way.** Click a button or type your own words. Ask a question on any card and the agent replies in place.
- **One at a time, or all at once.** Focus shows one decision with a count. All shows the list.
- **Change the plan yourself.** Add, edit, remove and reorder cards and steps.
- **Nothing gets lost.** Every answer autosaves, so an interrupted session picks up where it stopped. Words you typed and did not send are kept too.
- **Works from your phone.** Serve it on your network or through a tunnel.
- **Nothing to set up.** Plain Python and one offline HTML file. No build step.

<details>
<summary><b>Run the server by hand, or from your phone</b></summary>

```bash
# serve a plan (no Node needed to run: the deck is a single offline HTML file)
python3 serve_plan.py --plan /abs/path/to/plan.json --live
```

The deck opens in your browser. Work through the three screens; answers autosave
to `plan.answers.json` next to the plan. Click **Send back for another round** to
ship a round, or **Confirm and build this** when you are done.

### Phone / remote access

```bash
python3 serve_plan.py --plan plan.json --host 0.0.0.0   # LAN
# or expose a running deck publicly with a tunnel:
cloudflared tunnel --url http://localhost:<port>
```

Live updates use SSE, with an automatic polling fallback for environments that
buffer event streams (Cloudflare quick-tunnels do this), so the deck stays in
sync over a tunnel even when the live push can't get through. Pass a fixed
`--port` when tunnelling so the public URL survives a server restart.

</details>

<details>
<summary><b>What is in the repo</b></summary>

| Path | What it is |
|------|------------|
| `serve_plan.py` | The server. Renders `plan.json` into the deck, serves it on `127.0.0.1`, autosaves answers, streams plan changes over SSE (`--live`), and prints each round to stdout. Zero dependencies (stdlib only). |
| `templates/deck.html` | The deck: a single self-contained, offline HTML file, hand-edited. Its JavaScript is organized into a few labeled top-level `<script>` blocks that run in document order and share one global scope. No build step, no modules, no CDN. |
| `scripts/lint-deck.js` | Extracts the deck's inline `<script>` blocks into a temp file and runs ESLint over them. |
| `templates/proto-kit.js` | The small script a mock or prototype screen loads so the deck can open it full size, step through it and pin notes to it. |
| `finalize_plan.py` | Writes the final `plan.md` (every card, its answer and discussion, the steps and checks) when you confirm, and prints the summary of your choices. |
| `cycles.py` | Makes and lists the dated cycle folders (`cycles/YYYY-MM-DD-NN-<slug>/`) plans are kept in. |
| `check_prototype.py` | Clicks through a plan's mock screens or prototype in a headless browser and reports dead controls (needs `pip install playwright`). |
| `examples/` | Three worked plans: `dark-mode/` (a small plan with one design question), `mocks/` (a design question answered with mock screens) and `prototype/` (a clickable prototype). |
| `tests/` | pytest: server unit and HTTP tests, and browser tests of the deck on the examples. `tests/e2e`: Playwright (JS) browser tests. |

</details>

<details>
<summary><b>Develop and test</b></summary>

The deck is a single hand-edited offline HTML file (no CDN, opens with
`file://`). Edit `templates/deck.html` directly: its JavaScript lives in a few
labeled top-level `<script>` blocks (markdown/dom helpers, state, cards,
sections, live + main entry) that run in document order and share one global
scope. There is no build step.

```bash
npm install
npm run lint         # eslint over the deck's inline JS (extracted)
npm run test:e2e     # Playwright browser e2e (needs Chromium)
npm test             # lint + Playwright e2e
```

```bash
# Python server tests
pip install -e ".[test]"
pytest               # HTTP e2e + unit
```

CI runs lint and the Python suite on every push; the Playwright suite runs when
a browser is available.

</details>

## License

MIT © Dory Zidon

## About

Built by [Dory Zidon](https://doryzidon.com). I use it to plan my own
builds.
Bugs and ideas are welcome in [Issues](https://github.com/DoryZi/plan-html/issues).
