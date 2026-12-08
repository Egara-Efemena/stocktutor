"""Browser check: drives the real web interface in headless Chromium, records checks and takes screenshots.
Usage: python tests/ui_check.py http://127.0.0.1:8765 admin@example.com AdminPass123 OUTDIR"""
import sys, json, os
from playwright.sync_api import sync_playwright

base, admin_email, admin_pw, out = sys.argv[1:5]
checks, errors = [], []
def check(name, ok): checks.append((name, bool(ok))); print(('PASS ' if ok else 'FAIL ') + name)

def start(p, w=1100, h=720, mobile=False):
    name = os.environ.get('BROWSER', 'chromium')
    # BROWSER=msedge runs the installed Microsoft Edge through Playwright's Chromium driver
    b = p.chromium.launch(channel='msedge') if name == 'msedge' else getattr(p, name).launch()
    ctx = b.new_context(viewport={'width': w, 'height': h}, device_scale_factor=2 if mobile else 1)
    pg = ctx.new_page()
    pg.on('console', lambda m: errors.append(m.text) if m.type == 'error' else None)
    pg.on('pageerror', lambda e: errors.append(str(e)))
    return b, pg

def login(pg, email, pw):
    pg.goto(base); pg.fill('#email', email); pg.fill('#pw', pw); pg.click('text=Log in >> nth=-1')
def shot(pg, name, full=False): pg.screenshot(path=f'{out}/{name}.png', full_page=full)

with sync_playwright() as p:
    b, pg = start(p)
    pg.goto(base); pg.wait_for_selector('#email')
    check('Login page loads with email and password fields', pg.is_visible('#email') and pg.is_visible('#pw'))
    pg.click('text=Forgot password?'); pg.wait_for_selector('#rtoken')
    check('Forgot-password form opens with email, token and new-password fields', pg.is_visible('#remail') and pg.is_visible('#rtoken') and pg.is_visible('#rpw'))
    pg.click('text=Back to log in'); pg.wait_for_selector('#email')
    pg.click('text=Create account >> nth=0')
    shot(pg, 'fig_login')
    pg.fill('#name', 'Ada Okafor'); pg.fill('#email', 'ada@example.com'); pg.fill('#pw', 'Passw0rd!x'); pg.check('#consent')
    pg.click('button:has-text("Create account") >> nth=-1')
    pg.wait_for_selector('text=Recommended next')
    check('Registration logs the learner in and shows the Learn dashboard', pg.is_visible('text=Recommended next'))
    check('Dashboard lists 12 topic cards', pg.locator('.grid .card').count() == 12)
    check('First recommendation is the first topic', 'What Is a Stock Market' in pg.inner_text('.rec'))
    pg.wait_for_timeout(300); shot(pg, 'fig_dashboard')
    pg.click('.grid .card >> nth=0 >> text=Lesson')
    pg.wait_for_selector('text=Start quiz')
    check('Lesson page shows the approved passage', 'regulated marketplace' in pg.inner_text('main'))
    shot(pg, 'fig_lesson')
    pg.click('text=Start quiz'); pg.wait_for_selector('.opt')
    def open_topic(i):
        pg.click('text=Back to topics'); pg.click(f'.grid .card >> nth={i} >> text=Practise'); pg.wait_for_selector('.opt')
    # Question order is random, so look through the topics until a true/false item and a multiple-choice item have each been seen
    tf_ok = False
    for k in range(1, 40):
        i = k % 12
        if pg.locator('.opt').count() == 2:
            tf_ok = pg.inner_text('.opt >> nth=0') == 'True' and pg.inner_text('.opt >> nth=1') == 'False'; break
        open_topic(i)
    check('True/false question shows exactly two options (True, False)', tf_ok)
    for i in range(0, 12):
        if pg.locator('.opt').count() == 4: break
        open_topic(i)
    check('Multiple-choice quiz shows a question with four options', pg.locator('.opt').count() == 4)
    shot(pg, 'fig_quiz')
    got_wrong = False
    for _ in range(14):
        mc = pg.locator('.opt').count() == 4
        pg.locator('.opt').nth(0 if _ % 2 == 0 else 3).click(); pg.wait_for_selector('.fb')
        if 'Not quite' in pg.inner_text('.fb') and mc: got_wrong = True; break
        pg.click('text=Next question'); pg.wait_for_selector('.opt:not([disabled])')
    check('Wrong answer shows correct answer, explanation and likely misconception', got_wrong and 'Likely misconception' in pg.inner_text('.fb') and pg.locator('.opt.right').count() == 1)
    check('Feedback shows mastery change and a recommendation', 'Mastery' in pg.inner_text('.fb') and ('Keep practising' in pg.inner_text('.fb') or 'Revise' in pg.inner_text('.fb') or 'Move on' in pg.inner_text('.fb')))
    pg.wait_for_timeout(200); shot(pg, 'fig_feedback', full=True)
    pg.click('nav >> text=Progress'); pg.wait_for_selector('text=Your progress')
    check('Progress page shows attempts and recent answers', 'Recent answers' in pg.inner_text('main'))
    shot(pg, 'fig_progress')
    pg.click('nav >> text=Ask the lessons'); pg.fill('input', 'Which stock should I buy this week?'); pg.click('main button.btn')
    pg.wait_for_selector('text=cannot give investment advice')
    check('Investment-advice request is declined', True)
    pg.fill('input', 'What is diversification?'); pg.click('main button.btn'); pg.wait_for_selector('text=spreading money')
    check('Lesson question is answered from approved passages', True)
    shot(pg, 'fig_ask')
    check('Learner does not see the Admin tab', pg.locator('nav >> text=Admin').count() == 0)
    pg.click('text=Log out'); pg.wait_for_selector('#email')
    check('Logout returns to the login page', True)
    login(pg, admin_email, admin_pw); pg.wait_for_selector('nav >> text=Admin'); pg.click('nav >> text=Admin'); pg.wait_for_selector('text=Report')
    check('Administrator sees Admin tab, report, flags and passages', 'Lesson passages' in pg.inner_text('main'))
    pg.wait_for_timeout(300); shot(pg, 'fig_admin', full=True)
    b.close()
    # XSS check
    b, pg = start(p)
    pg.goto(base); pg.click('text=Create account >> nth=0'); pg.fill('#name', '<img src=x onerror="window.__xss=1">'); pg.fill('#email', 'xss@example.com'); pg.fill('#pw', 'Passw0rd!x'); pg.check('#consent')
    pg.click('button:has-text("Create account") >> nth=-1'); pg.wait_for_selector('text=Recommended next')
    check('Script in a user name is shown as text and not executed', pg.evaluate('window.__xss') is None and '<img' in pg.inner_text('header'))
    b.close()
    # Mobile
    b, pg = start(p, 390, 760, True)
    login(pg, 'ada@example.com', 'Passw0rd!x'); pg.wait_for_selector('text=Recommended next')
    check('No horizontal scrolling on a 390 px phone screen (dashboard)', pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'))
    pg.wait_for_timeout(200); shot(pg, 'fig_mobile_dashboard')
    pg.click('.grid .card >> nth=2 >> text=Practise'); pg.wait_for_selector('.opt')
    check('No horizontal scrolling on a 390 px phone screen (quiz)', pg.evaluate('document.documentElement.scrollWidth <= window.innerWidth + 1'))
    shot(pg, 'fig_mobile_quiz'); b.close()
check('No JavaScript or console errors during the whole run', not errors)
print(json.dumps({'passed': sum(ok for _, ok in checks), 'total': len(checks), 'errors': errors[:5]}))
json.dump({'checks': checks, 'errors': errors}, open(f'{out}/ui_checks.json', 'w'))
