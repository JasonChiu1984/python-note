// Run in a fresh Playwright CLI session opened on a locally served index.html.
async (page) => {
  const home = new URL(page.url());
  if (home.hostname !== "127.0.0.1" || !home.pathname.endsWith("/index.html")) {
    throw new Error("Open the local tutorial index.html before running this smoke test.");
  }

  const errors = [];
  const ignored = [];
  const onConsole = (message) => {
    if (message.type() !== "error") return;
    const { url } = message.location();
    if (url === new URL("/favicon.ico", home).href && /404/.test(message.text())) {
      ignored.push("implicit favicon.ico request returned 404");
    } else {
      errors.push(`${url}: ${message.text()}`);
    }
  };
  const onError = (error) => errors.push(error.message);
  page.on("console", onConsole);
  page.on("pageerror", onError);

  async function checkWidth(width, height) {
    await page.setViewportSize({ width, height });
    const layout = await page.evaluate(() => ({
      width: document.documentElement.clientWidth,
      contentWidth: document.documentElement.scrollWidth,
    }));
    if (layout.contentWidth > layout.width + 1) {
      throw new Error(`document overflow on ${new URL(page.url()).pathname} at ${width}×${height}: ${JSON.stringify(layout)}`);
    }
  }

  async function focusAndActivate(locator) {
    await locator.focus();
    if (!await locator.evaluate((element) => document.activeElement === element)) {
      throw new Error("Keyboard target could not receive focus.");
    }
    await locator.press("Enter");
  }

  try {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(home.href);
    // Clear only the progress key this test exercises in its dedicated browser profile.
    await page.evaluate(() => localStorage.removeItem("python-beginner-completed"));
    await page.reload();
    await checkWidth(1440, 900);
    const progress = page.locator("#beginnerProgress");
    const initial = (await progress.innerText()).match(/^完成 0 \/ ([1-9]\d*)$/);
    if (!initial) throw new Error("Expected an empty progress counter with a lesson total.");
    const total = initial[1];
    await page.keyboard.press("Tab");
    const firstTabIsInteractive = await page.evaluate(() => document.activeElement?.matches("a[href], button"));
    if (!firstTabIsInteractive) {
      throw new Error("Tab did not move focus to a homepage link or button.");
    }
    await focusAndActivate(page.getByRole("link", { name: "進入初級教材" }));
    await page.waitForURL("**/python_beginner_interactive_tutorial.html");

    const answer = page.locator("#exercise-1 .answer-toggle");
    const answerPanel = page.locator("#exercise-answer-1");
    await focusAndActivate(answer);
    await answerPanel.waitFor({ state: "visible" });
    if (await answer.getAttribute("aria-expanded") !== "true") {
      throw new Error("Answer control did not expose its expanded state.");
    }
    await answer.press("Enter");
    await answerPanel.waitFor({ state: "hidden" });
    if (await answer.getAttribute("aria-expanded") !== "false") {
      throw new Error("Answer control did not expose its collapsed state.");
    }
    const checkbox = page.locator('input[data-complete="exercise-1"]');
    await checkbox.focus();
    await checkbox.press("Space");
    if (!await checkbox.isChecked()) throw new Error("Keyboard did not mark exercise complete.");
    await checkWidth(390, 844);

    await page.goto(home.href);
    await progress.filter({ hasText: new RegExp(`^完成 1 / ${total}$`) }).waitFor();
    await checkWidth(390, 844);
    await focusAndActivate(page.getByRole("link", { name: "進入 CI/CD 品質閘門教材" }));
    await page.waitForURL("**/python_ci_quality_gate_tutorial.html");
    await page.getByRole("heading", { name: /以必要測試線驗證目前支援版本$/ }).waitFor({ timeout: 8000 });
    await checkWidth(390, 844);
    if (errors.length) throw new Error(errors.join("\n"));

    return {
      browser: page.context().browser()?.version(),
      viewports: ["1440×900", "390×844"],
      keyboard: "Tab, Enter, Space",
      progress: `0 → 1 / ${total} across pages`,
      pages: ["index", "beginner", "CI quality gate"],
      ignoredConsole: [...new Set(ignored)],
    };
  } finally {
    page.off("console", onConsole);
    page.off("pageerror", onError);
  }
}
