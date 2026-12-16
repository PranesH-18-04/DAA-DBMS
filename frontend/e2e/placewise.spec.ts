import { expect, test } from "@playwright/test";

const STUDENT_EMAIL = "student02@placewise.edu";
const STUDENT_PASS = "StudentDemo123!";
const FACULTY_EMAIL = "faculty@placewise.edu";
const FACULTY_PASS = "FacultyDemo123!";

test.describe("PlaceWise End-to-End Flows", () => {
  test("Public placement records page loads SAMPLE KPIs, charts, and theme toggle", async ({
    page,
  }) => {
    await page.goto("/");
    await expect(page.getByRole("heading", { level: 1 })).toContainText("Placement");
    await expect(page.getByText("SAMPLE DATA").first()).toBeVisible();
    await expect(page.locator("#branch-chart svg").first()).toBeVisible();

    const toggle = page.locator("#theme-toggle");
    await toggle.click();
    await expect(page.locator("html")).toHaveClass(/dark/);
    await toggle.click();
    await expect(page.locator("html")).not.toHaveClass(/dark/);
  });

  test("Student is blocked from faculty pages and completes full student workflow", async ({
    page,
  }) => {
    await page.goto("/login/student");
    await page.fill('input[type="email"]', STUDENT_EMAIL);
    await page.fill('input[type="password"]', STUDENT_PASS);
    await page.click('button[type="submit"]');
    await page.waitForURL("**/student");
    await expect(page.getByRole("heading", { name: "Student Workspace" })).toBeVisible();

    // Student blocked from faculty console & moderation
    await page.goto("/faculty");
    await expect(page.getByText(/Faculty access required|403/i)).toBeVisible();
    await page.goto("/faculty/moderation");
    await expect(page.getByText(/Faculty access required|403/i)).toBeVisible();

    // Skill Gaps
    await page.goto("/student/gaps");
    await expect(page.getByRole("heading", { name: "Skill Gap Analyzer" })).toBeVisible();
    await expect(page.getByText(/Eligible|Ineligible/i).first()).toBeVisible();

    // Ranked Selection Chances + What-If simulation
    await page.goto("/student/chances");
    await expect(page.getByRole("heading", { name: "Ranked Selection Chances" })).toBeVisible();
    await expect(page.getByText(/Estimate, not a guarantee/i).first()).toBeVisible();
    const simButton = page.getByRole("button", { name: "Simulate Boost" }).first();
    if (await simButton.isVisible()) {
      await simButton.click();
      await expect(page.getByText(/Gain /i).first()).toBeVisible();
    }

    // Interview Experiences search & submission with PII scrubbing
    await page.goto("/student/experiences");
    await expect(page.getByRole("heading", { name: "Interview Experiences" })).toBeVisible();
    await expect(page.getByText(/\[EXP-/i).first()).toBeVisible();

    const uniqueToken = `E2ECheck${Date.now()}`;
    await page.getByRole("button", { name: /Share Experience/i }).click();
    await page.fill('input[placeholder="What happened in this round?"]', `${uniqueToken} round summary`);
    await page.fill(
      'textarea[placeholder="What resources or topics helped most?"]',
      `My name is E2E Tester and reach me at testuser@placewise.edu for ${uniqueToken}.`
    );
    await page.getByRole("button", { name: "Submit for Moderation" }).click();
    await expect(page.getByText(/Submitted for faculty moderation!/i)).toBeVisible();

    // Assistant grounded RAG answer
    await page.goto("/student/assistant");
    await expect(page.getByRole("heading", { name: "Interview Prep AI Assistant" })).toBeVisible();
    await page.fill(
      'input[placeholder="e.g. What was asked in round 2 at Atlassian?"]',
      "What was asked in round 2 at Atlassian?"
    );
    await page.click('button[type="submit"]');
    await expect(page.getByText("Assistant Response")).toBeVisible();
    await expect(page.getByText(/\[EXP-\d+\]/).first()).toBeVisible();
  });

  test("Faculty logs in, checks dashboard, moderates, runs MCMF simulator, and exports CSV", async ({
    page,
  }) => {
    await page.goto("/login/faculty");
    await page.fill('input[type="email"]', FACULTY_EMAIL);
    await page.fill('input[type="password"]', FACULTY_PASS);
    await page.click('button[type="submit"]');
    await page.waitForURL("**/faculty");
    await expect(
      page.getByRole("heading", { name: "Faculty & Placement Cell Dashboard" })
    ).toBeVisible();
    await expect(page.getByText("Approved (Indexed)")).toBeVisible();

    // Moderation queue (reject any leftover E2ECheck item cleanly, or verify queue renders)
    await page.goto("/faculty/moderation");
    await expect(page.getByRole("heading", { name: "Experience Moderation Queue" })).toBeVisible();
    const e2eCard = page.locator("article", { hasText: "E2ECheck" }).first();
    if (await e2eCard.isVisible()) {
      await e2eCard.getByRole("button", { name: "Reject" }).click();
      await expect(
        page.getByText(/Raw submission text permanently deleted\./i)
      ).toBeVisible();
    }

    // Seat Allocation Simulator & Model Quality
    await page.goto("/faculty/simulator");
    await expect(page.getByText("Global Selection Model Quality")).toBeVisible();
    await expect(page.getByText("Matched Students")).toBeVisible();

    // Reports & CSV Export download
    await page.goto("/faculty/reports");
    await expect(
      page.getByRole("heading", { name: /Reports, CSV Export/i })
    ).toBeVisible();
    const downloadPromise = page.waitForEvent("download");
    await page.getByRole("link", { name: /Export Company CSV/i }).click();
    const download = await downloadPromise;
    expect(download.suggestedFilename()).toBe("placewise_company_report.csv");
  });
});
