import { expect, test, type Page } from "@playwright/test";

const NAV = ["Canlı", "API anahtarları", "Görüntü kaynağı", "Altyazı bölgesi", "Görünüm", "Çeviri", "Oyun paketleri", "Geçmiş", "Hakkında"];

async function open(page: Page, name: string) {
  await page.getByRole("navigation").getByRole("button", { name, exact: true }).click();
  await expect(page.getByRole("heading", { level: 1 }).or(page.getByText("Kapalı", { exact: true })).first()).toBeVisible();
}

test.beforeEach(async ({ page }) => {
  await page.goto("/");
  await expect(page.getByText("PS5 Türkçe Altyazı").first()).toBeVisible();
});

test("every page renders without console errors", async ({ page }) => {
  const errors: string[] = [];
  page.on("console", (msg) => {
    if (msg.type() === "error") errors.push(msg.text());
  });
  page.on("pageerror", (err) => errors.push(err.message));
  for (const name of NAV) {
    await open(page, name);
  }
  await expect(page.getByRole("heading", { name: "Hakkında" })).toBeVisible();
  expect(errors).toEqual([]);
});

test("theme switch applies and persists", async ({ page }) => {
  await page.getByRole("radio", { name: "Koyu" }).click();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.reload();
  await expect(page.locator("html")).toHaveClass(/dark/);
  await page.getByRole("radio", { name: "Açık" }).click();
  await expect(page.locator("html")).not.toHaveClass(/dark/);
});

test("interface language switches to English and back", async ({ page }) => {
  await open(page, "Görünüm");
  await page.getByRole("radio", { name: "English" }).click();
  await expect(page.getByRole("navigation").getByRole("button", { name: "API keys" })).toBeVisible();
  await page.getByRole("radio", { name: "Türkçe" }).click();
  await expect(page.getByRole("navigation").getByRole("button", { name: "API anahtarları" })).toBeVisible();
});

test("API key: rejects junk, adds, disables and deletes a key", async ({ page }) => {
  await open(page, "API anahtarları");
  const groq = page.locator("li", { has: page.getByRole("heading", { name: "Groq" }) });
  const input = groq.getByPlaceholder("Anahtarı yapıştırın");

  await input.fill("short");
  await groq.getByRole("button", { name: "Ekle" }).click();
  await expect(page.getByText("This does not look like an API key")).toBeVisible();

  await input.fill("gsk_e2e_fake_key_1234");
  await groq.getByRole("button", { name: "Ekle" }).click();
  const row = groq.getByText("gsk_…1234");
  await expect(row).toBeVisible();
  await expect(input).toHaveValue("");
  // The full key never comes back from the API.
  await expect(page.getByText("gsk_e2e_fake_key_1234")).toHaveCount(0);

  // React Aria keeps the real input visually hidden; click its label like a user would.
  await groq.getByRole("switch").first().locator("xpath=ancestor::label[1]").click();
  await expect(row).toHaveClass(/line-through/);

  await groq.getByRole("button", { name: "Sil" }).first().click();
  await expect(row).toHaveCount(0);
});

test("glossary term is saved and survives a reload", async ({ page }) => {
  await open(page, "Çeviri");
  await page.getByLabel("İngilizce").fill("Leviathan Axe");
  await page.getByLabel("Türkçe").fill("Leviathan Baltası");
  await page.getByRole("button", { name: "Terim ekle" }).click();
  await expect(page.getByText("Leviathan Baltası")).toBeVisible();

  await page.reload();
  await open(page, "Çeviri");
  const item = page.locator("li", { hasText: "Leviathan Baltası" });
  await expect(item).toBeVisible();
  await item.getByRole("button", { name: "Sil" }).click();
  await expect(page.getByText("Leviathan Baltası")).toHaveCount(0);
});

test("subtitle area: preset, drag and save", async ({ page }) => {
  await open(page, "Altyazı bölgesi");
  const save = page.getByRole("button", { name: "Bölgeyi kaydet" });
  await expect(save).toBeDisabled();

  await page.getByRole("button", { name: "En alt şerit" }).click();
  await expect(page.getByText("0.10  0.82  0.90  0.97")).toBeVisible();

  // Drag the box up by about 10% of the frame height.
  const box = page.getByRole("slider", { name: "Altyazı bölgesi" });
  const frame = await box.locator("..").boundingBox();
  const b = await box.boundingBox();
  if (!frame || !b) throw new Error("no layout");
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await page.mouse.down();
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2 - frame.height * 0.1, { steps: 5 });
  await page.mouse.up();
  await expect(page.getByText(/^0\.10 {2}0\.7\d/)).toBeVisible();

  // Keyboard nudge works too.
  await box.focus();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByText(/^0\.09 /)).toBeVisible();

  await save.click();
  await expect(save).toBeDisabled();
  await page.reload();
  await open(page, "Altyazı bölgesi");
  await expect(page.getByText(/^0\.09 {2}0\.7\d/)).toBeVisible();
});

test("subtitle area loads a sample frame", async ({ page }) => {
  await open(page, "Altyazı bölgesi");
  await page.getByRole("button", { name: "Deneme karesi" }).click();
  await expect(page.locator("img[src^='data:image/jpeg']")).toBeVisible();
});

test("reading model defaults to fast and the choice is saved", async ({ page }) => {
  await open(page, "Altyazı bölgesi");
  const fast = page.getByRole("radio", { name: "Hızlı" });
  const accurate = page.getByRole("radio", { name: "Hassas" });
  await expect(fast).toBeChecked();
  await accurate.click();
  await expect
    .poll(async () => (await page.request.get("/api/config", { headers: { "X-Altyazi-Token": "dev" } })).json())
    .toMatchObject({ settings: { ocr_model: "small" } });
  await page.reload();
  await open(page, "Altyazı bölgesi");
  await fast.click();
  await expect
    .poll(async () => (await page.request.get("/api/config", { headers: { "X-Altyazi-Token": "dev" } })).json())
    .toMatchObject({ settings: { ocr_model: "tiny" } });
});

test("appearance preview updates with the chosen colour", async ({ page }) => {
  await open(page, "Görünüm");
  const preview = page.getByRole("img", { name: "Önizleme" });
  await expect(preview).toBeVisible();
  const before = await preview.getAttribute("src");
  await page.getByRole("button", { name: "#FFE45C" }).click();
  await expect(page.getByRole("button", { name: "#FFE45C" })).toHaveAttribute("aria-pressed", "true");
  await expect.poll(() => preview.getAttribute("src")).not.toBe(before);
  await page.getByRole("button", { name: "#FFFFFF" }).click();
});

test("minimum display time is saved and survives a reload", async ({ page }) => {
  await open(page, "Görünüm");
  const slider = page.getByRole("slider", { name: "Türkçe en az kalma süresi" });
  await expect(page.getByText("1.5 sn")).toBeVisible();
  await slider.focus();
  await page.keyboard.press("ArrowRight");
  await expect(page.getByText("1.75 sn")).toBeVisible();
  await expect
    .poll(async () => (await page.request.get("/api/config", { headers: { "X-Altyazi-Token": "dev" } })).json())
    .toMatchObject({ settings: { min_show_ms: 1750 } });
  await page.reload();
  await open(page, "Görünüm");
  await expect(page.getByText("1.75 sn")).toBeVisible();
  await page.getByRole("slider", { name: "Türkçe en az kalma süresi" }).focus();
  await page.keyboard.press("ArrowLeft");
  await expect(page.getByText("1.5 sn")).toBeVisible();
});

test("history starts empty with export disabled", async ({ page }) => {
  await open(page, "Geçmiş");
  await expect(page.getByText("Henüz çeviri yok.", { exact: false })).toBeVisible();
  await expect(page.getByRole("button", { name: "SRT olarak indir" })).toBeDisabled();
});

test("try box translates with the offline model when there are no keys", async ({ page }) => {
  const system = await page.evaluate(async () => {
    const token = document.querySelector<HTMLMetaElement>('meta[name="altyazi-token"]')?.content ?? "";
    return (await fetch("./api/system", { headers: { "X-Altyazi-Token": token } })).json();
  });
  test.skip(!system.offline_model, "offline model not installed");
  await open(page, "Çeviri");
  await page.getByLabel("Çeviriyi dene").fill("Where is my sword?");
  await page.getByRole("button", { name: "Çevir", exact: true }).click();
  await expect(page.getByText(/^offline · \d+ ms/)).toBeVisible({ timeout: 45_000 });
});


const EN_XML = `<StringTable>
<String id="0x40FB11CD">~z~I killed him.</String>
<String id="0x8F4144CF">~z~About old Wolf Calloway.</String>
</StringTable>`;
const TR_XML = `<StringTable>
<String id="0x40FB11CD">~z~Onu öldürdüm.</String>
<String id="0x8F4144CF">~z~Yaşlı Kurt Calloway hakkında.</String>
</StringTable>`;

test("game pack: load from two XML files, translate from it, stop and delete", async ({ page }) => {
  await open(page, "Oyun paketleri");
  await expect(page.getByText("Henüz paket yok.")).toBeVisible();
  const load = page.getByRole("button", { name: "Paketi yükle" });
  await expect(load).toBeDisabled();

  await page.getByRole("textbox", { name: "Oyun adı" }).fill("RDR2 deneme");
  await page.getByLabel("İngilizce XML").setInputFiles({ name: "en.xml", mimeType: "text/xml", buffer: Buffer.from(EN_XML) });
  await page.getByLabel("Türkçe XML").setInputFiles({ name: "tr.xml", mimeType: "text/xml", buffer: Buffer.from(TR_XML) });
  await expect(page.getByText("en.xml")).toBeVisible();
  await load.click();
  await expect(page.getByText("Paket yüklendi: 2 satır")).toBeVisible();
  const list = page.getByRole("list", { name: "Oyun paketleri" });
  await expect(list.getByText("RDR2 deneme")).toBeVisible();
  await expect(list.getByText("Kullanılıyor")).toBeVisible();

  // OCR-style input: words merged, one letter misread. Must come from the pack.
  await open(page, "Çeviri");
  await page.getByRole("textbox", { name: "Dene" }).fill("Abovt old Wolf Calloway.");
  await page.getByRole("button", { name: "Çevir", exact: true }).click();
  await expect(page.getByText("Yaşlı Kurt Calloway hakkında.")).toBeVisible();
  await expect(page.getByText(/paket:RDR2 deneme/)).toBeVisible();

  await open(page, "Oyun paketleri");
  await page.getByRole("button", { name: "Kullanma" }).click();
  await expect(list.getByText("Kullanılıyor")).toHaveCount(0);
  await page.getByRole("button", { name: "Sil: RDR2 deneme" }).click();
  await expect(page.getByText("Henüz paket yok.")).toBeVisible();
});
