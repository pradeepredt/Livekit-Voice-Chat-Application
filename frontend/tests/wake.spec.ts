import { test, expect } from "@playwright/test";
test("opt-in wake phrase on the published microphone", async ({ page }) => {
  test.skip(!process.env.WAKE_WAV, "Provide a spoken Hello Buddy sample");
  await page.addInitScript(() => localStorage.setItem("test-user", "Alex"));
  page.on("pageerror", (e) => console.log(e.message));
  page.on("console", (m) => {
    if (m.type() === "error") console.log(m.text().slice(0, 200));
  });
  const btn = (name: string) => page.getByRole("button", { name, exact: true });
  await page.goto("/");
  await btn("New meeting").click();
  await btn("Continue to preview").click();
  await page.getByRole("checkbox").check();
  await btn("Join meeting").click();
  await expect(btn("Unmute")).toBeVisible();
  await expect(page.getByText("Wake word on")).toHaveCount(0);
  await btn("Unmute").click();
  const request = await page.waitForRequest(
    (req) => req.url().endsWith("/agent/activate") && req.method() === "POST",
    { timeout: 55000 },
  );
  expect(request.postDataJSON()).toEqual({ trigger: "wake_word" });
  await btn("Mute").click();
  await expect(page.getByText("Wake word on")).toHaveCount(0);
  await btn("Leave").click();
  await btn("End for everyone").click();
});
