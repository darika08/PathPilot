import { test, expect } from '@playwright/test';
import { resolve } from 'node:path';

const outputs = resolve(process.cwd(), '..', 'outputs');
const validResume = resolve(process.cwd(), 'e2e', 'fixtures', 'resume-verification.pdf');
const invalidResume = resolve(process.cwd(), 'e2e', 'fixtures', 'invalid-resume.txt');

test('landing, account, profile, recommendations, roadmap, resume, and interview flows', async ({ page }) => {
  const email = `pathpilot.e2e.${Date.now()}@example.test`;
  const password = 'Verify-PathPilot-2026!';
  const registerResponses = [];
  const consoleErrors = [];
  const pageErrors = [];
  page.on('console', message => {
    if (message.type() !== 'error') return;
    const source = message.location().url;
    const expectedOfflineFont = source.startsWith('https://fonts.googleapis.com/');
    const expectedInvalidResume = message.text().includes('415 (Unsupported Media Type)');
    if (!expectedOfflineFont && !expectedInvalidResume) consoleErrors.push(message.text());
  });
  page.on('pageerror', error => pageErrors.push(error.message));
  page.on('response', response => {
    if (response.url().endsWith('/api/register')) registerResponses.push(response.status());
  });

  await page.goto('/');
  await expect(page.getByRole('heading', { name: /Your next chapter/ })).toBeVisible();
  await page.screenshot({ path: resolve(outputs, 'PathPilot-Landing.png'), fullPage: true });
  await page.getByRole('button', { name: /Get started/ }).click();
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password').fill('short1');
  await page.getByRole('button', { name: /Create my account/ }).click();
  await expect(page.getByRole('alert')).toHaveText('Password must be at least 8 characters.');
  expect(registerResponses).toHaveLength(0);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: /Create my account/ }).click();
  await expect.poll(() => registerResponses).toEqual([200]);
  await expect(page.getByRole('heading', { name: /Your journey starts here/ })).toBeVisible();

  await page.getByRole('button', { name: /Complete your profile/ }).click();
  await page.getByLabel('Your name').fill('Riya E2E');
  await page.getByLabel('Education').selectOption('Undergraduate');
  await page.getByLabel('Career direction').selectOption('data-analyst');
  const skillInput = page.getByPlaceholder('Type a skill and press Enter');
  await skillInput.fill('Python'); await skillInput.press('Enter');
  await skillInput.fill('SQL'); await skillInput.press('Enter');
  await page.getByPlaceholder('e.g. design, research, people').fill('research');
  await page.getByPlaceholder('e.g. design, research, people').press('Enter');
  await page.getByRole('button', { name: /Save my profile/ }).click();
  await expect(page.getByText(/Profile saved/)).toBeVisible();
  await page.getByRole('button', { name: /Overview/ }).click();
  await expect(page.getByRole('heading', { name: 'Good to see you, Riya.' })).toBeVisible();
  await expect(page.getByText('Data Analyst', { exact: true }).first()).toBeVisible();
  await page.getByText(/Profile saved/).click();
  await expect(page.getByText(/Profile saved/)).toBeHidden();
  await expect(page.locator('.recharts-rectangle')).toHaveCount(2);
  await page.screenshot({ path: resolve(outputs, 'PathPilot-Dashboard.png'), fullPage: true });

  await page.getByRole('button', { name: /Explore careers/ }).click();
  await expect(page.getByRole('heading', { name: 'Data Analyst' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Frontend Developer' })).toBeVisible();
  await expect(page.getByText('YOUR SKILL MATCH')).toHaveCount(6);
  await page.getByRole('button', { name: /Explore this path/ }).first().click();
  await expect(page.getByRole('heading', { name: 'Skills to explore' })).toBeVisible();
  await expect(page.getByText('Statistics', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: '×', exact: true }).click();

  await page.getByRole('button', { name: /My roadmap/ }).click();
  await expect(page.getByText('0 of 7 complete')).toBeVisible();
  await page.getByRole('checkbox', { name: /Learn Python/ }).click();
  await expect(page.getByText('1 of 7 complete')).toBeVisible();

  await page.getByRole('button', { name: /Resume review/ }).click();
  const fileInput = page.locator('input[type="file"]');
  await fileInput.setInputFiles(invalidResume);
  const invalidUploadResponse = page.waitForResponse(response => response.url().endsWith('/api/resume'));
  await page.getByRole('button', { name: /Analyze my resume/ }).click();
  expect((await invalidUploadResponse).status()).toBe(415);
  await expect(page.getByText('Upload a PDF file')).toBeVisible();
  await fileInput.setInputFiles(validResume);
  await page.getByRole('button', { name: /Analyze my resume/ }).click();
  await expect(page.getByRole('heading', { name: /could be worth exploring/ })).toBeVisible();

  await page.getByRole('button', { name: /Interview practice/ }).click();
  await page.getByLabel('Your answer').fill('I checked the pattern because missingness can signal a collection issue. For example, I compared affected records, chose a suitable method, and documented the impact for the team.');
  await page.getByRole('button', { name: /Get feedback/ }).click();
  await expect(page.getByText('Your practice notes')).toBeVisible();

  const logoutResponse = page.waitForResponse(response => response.url().endsWith('/api/logout'));
  await page.getByRole('button', { name: /Sign out/ }).click();
  expect((await logoutResponse).status()).toBe(200);
  await page.getByRole('button', { name: /Get started/ }).click();
  await page.getByRole('button', { name: 'Sign in', exact: true }).click();
  await page.getByLabel('Email address').fill(email);
  await page.getByLabel('Password').fill(password);
  await page.getByRole('button', { name: /^Sign in/ }).click();
  await expect(page.getByRole('heading', { name: 'Good to see you, Riya.' })).toBeVisible();
  await page.setViewportSize({ width: 390, height: 844 });
  await page.getByRole('button', { name: /Resume review/ }).click();
  await expect(page.getByRole('heading', { name: 'Give your resume a thoughtful review.' })).toBeVisible();
  const mobileWidth = await page.evaluate(() => document.documentElement.scrollWidth);
  expect(mobileWidth).toBeLessThanOrEqual(390);
  expect(pageErrors).toEqual([]);
  expect(consoleErrors).toEqual([]);
});
