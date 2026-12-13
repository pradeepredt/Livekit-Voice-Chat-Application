import { test, expect, type Page } from "@playwright/test";
test("sign in and account recovery", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("Welcome back")).toBeVisible();
  await page.getByText("Sign up").click();
  await expect(page.getByText("Create your account")).toBeVisible();
  await page.getByText("Sign in", { exact: true }).click();
  await page.getByText("Forgot password?").click();
  await expect(
    page.getByRole("button", { name: "Send reset link" }),
  ).toBeVisible();
});
test("two browsers, WebRTC, offline recovery, host end and durable history", async ({
  page: a,
  context,
}) => {
  const browser = context.browser()!;
  const b = await browser.newPage({
    permissions: ["camera", "microphone"],
    viewport: { width: 390, height: 844 },
  });
  const btn = (p: Page, name: string) =>
    p.getByRole("button", { name, exact: true });
  for (const [page, uid] of [
    [a, "Alex"],
    [b, "Sara"],
  ] as const) {
    page.on("pageerror", (e) => console.log(e.message));
    await page.addInitScript(
      (name) => localStorage.setItem("test-user", name),
      uid,
    );
  }
  await a.goto("/");
  await expect(btn(a, "New meeting")).toBeVisible();
  await btn(a, "New meeting").click();
  await a.getByLabel("Meeting title").fill("Design review");
  await btn(a, "Continue to preview").click();
  await btn(a, "Enable camera").click();
  await btn(a, "Enable microphone").click();
  await expect(a.locator("video")).toBeVisible();
  await b.goto(a.url());
  await btn(a, "Join meeting").click();
  await btn(b, "Join meeting").click();
  await expect(a.getByText("Sara", { exact: true })).toBeVisible();
  await expect(b.locator("video")).toBeVisible();
  await expect
    .poll(() =>
      b
        .locator("video")
        .first()
        .evaluate((v: HTMLVideoElement) => v.videoWidth),
    )
    .toBeGreaterThan(0);
  await expect
    .poll(() =>
      b
        .locator("audio")
        .evaluateAll((elements) =>
          elements.some((el) => (el as HTMLAudioElement).currentTime > 0),
        ),
    )
    .toBeTruthy();
  await btn(a, "Mute").click();
  await btn(a, "Turn camera off").click();
  await btn(a, "Share screen").click();
  await expect(b.locator(".tile.share video")).toBeVisible();
  await btn(a, "Stop sharing").click();
  await btn(a, "Chat").click();
  await a.getByLabel("Message everyone").fill("Hello team 👋");
  await btn(a, "Send").click();
  await btn(b, "Chat").click();
  await expect(b.getByText("Hello team 👋")).toBeVisible();
  await b.context().setOffline(true);
  await a.getByLabel("Message everyone").fill("Back online");
  await btn(a, "Send").click();
  await b.waitForTimeout(1000);
  await b.context().setOffline(false);
  await expect(b.getByText("Back online")).toBeVisible();
  const invite = b.url();
  await btn(b, "Leave").click();
  await expect(b.getByText("Welcome back, Sara")).toBeVisible();
  await expect(a.locator(".tile")).toHaveCount(1);
  await b.goto(invite);
  await btn(b, "Join meeting").click();
  await expect(a.locator(".tile")).toHaveCount(2);
  await btn(b, "Chat").click();
  await expect(b.getByText("Back online")).toBeVisible();
  await btn(a, "Leave").click();
  await btn(a, "End for everyone").click();
  await expect(b.getByText("Welcome back, Sara")).toBeVisible();
  await expect(
    b.getByText("Design review", { exact: true }).first(),
  ).toBeVisible();
  await b.getByText("Design review", { exact: true }).first().click();
  await expect(b.getByText("Hello team 👋")).toBeVisible();
  await expect(b.getByText("Back online")).toBeVisible();
  await b.close();
});
