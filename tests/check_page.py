"""Opens the web app in headless Chrome, submits a prompt, and counts what renders.

    python3 tests/check_page.py [PROMPT] [--url http://localhost:8000] [--shot FILE]

Waits for the course surface, then counts in the page: the <a2ui-surface>
elements, the course's cards, and the headings its Text components rendered.
Exits 1 if the course surface never renders. Needs Playwright and Chrome.
"""

import argparse
import json
import sys

from playwright.sync_api import sync_playwright

DEFAULT_PROMPT = (
    "Create a short course on how Google's Agent2Agent (A2A) protocol lets AI "
    "agents talk to each other"
)

# Shadow roots are walked here, since the renderer's elements use them.
COUNT_JS = """
() => {
  const all = [];
  const walk = (root) => {
    for (const el of root.querySelectorAll('*')) {
      all.push(el);
      if (el.shadowRoot) walk(el.shadowRoot);
    }
  };
  const course = document.querySelector('a2ui-surface[data-surface-id="course"]');
  const progress = document.querySelector('a2ui-surface[data-surface-id="progress"]');
  if (course) walk(course.shadowRoot || course);
  const tags = all.map(e => e.tagName.toLowerCase());
  const text = (el) => {
    let t = '';
    const w = (n) => { for (const c of n.childNodes) { if (c.nodeType === 3) t += c.textContent; else if (c.shadowRoot) { w(c.shadowRoot); w(c); } else w(c); } };
    w(el.shadowRoot || el); return t;
  };
  return {
    surfaces: document.querySelectorAll('a2ui-surface').length,
    course_cards: tags.filter(t => t.endsWith('card')).length,
    course_h1: tags.filter(t => t === 'h1').length,
    course_h2: tags.filter(t => t === 'h2').length,
    progress_text: progress ? text(progress).replace(/\\s+/g, ' ').trim().slice(0, 400) : '',
    error: document.getElementById('error').hidden ? '' : document.getElementById('error').textContent,
  };
}
"""


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("prompt", nargs="?", default=DEFAULT_PROMPT)
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--shot")
    args = ap.parse_args()

    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = browser.new_page(viewport={"width": 1000, "height": 1400})
        console_errors: list[str] = []
        page.on("console", lambda m: console_errors.append(m.text) if m.type == "error" else None)
        page.goto(args.url)
        page.fill("#topic", args.prompt)
        page.click("#go")
        try:
            page.wait_for_selector('a2ui-surface[data-surface-id="course"]', timeout=600_000)
            page.wait_for_function("document.getElementById('go').disabled === false", timeout=600_000)
            page.wait_for_timeout(1000)
        except Exception as e:  # report what did render
            print("course surface did not render:", type(e).__name__)
        counts = page.evaluate(COUNT_JS)
        if args.shot:
            page.screenshot(path=args.shot, full_page=True)
        browser.close()

    print(json.dumps(counts, indent=1))
    print("console errors", len(console_errors), console_errors[:3])
    ok = counts["course_cards"] > 0 and not counts["error"]
    print("OK" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
