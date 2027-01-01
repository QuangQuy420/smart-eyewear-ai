import { expect, test } from "@playwright/test";
import { pickProduct } from "./helpers";

// Main shopping flow, all through the UI:
// product page → add to cart → cart → checkout → saga confirms the order → review → "For you".
test("customer buys a product, the saga confirms the order, then reviews it", async ({
  page,
  request,
}) => {
  const product = await pickProduct(request);

  await test.step("add the product to the cart", async () => {
    await page.goto(`/products/${product.slug}`);
    await expect(page.locator("h1#product-heading")).toBeVisible();
    await page.getByRole("button", { name: "Add to cart" }).first().click();
    const dialog = page.getByRole("dialog");
    await expect(dialog).toBeVisible();
    await dialog.getByRole("button", { name: product.color, exact: true }).click();
    await dialog
      .getByRole("region", { name: "Choose a size" })
      .getByRole("button", { name: product.size, exact: true })
      .click();
    const confirm = dialog.getByRole("button", { name: "Add to cart" });
    await expect(confirm).toBeEnabled();
    await confirm.click();
    await expect(dialog).toBeHidden();
  });

  await test.step("select the item and go to checkout", async () => {
    await page.goto("/cart");
    await page.getByLabel("Select all products").check();
    await page.getByRole("link", { name: "Go to checkout" }).click();
    await page.waitForURL((url) => url.pathname === "/checkout");
  });

  let orderUrl = "";
  await test.step("save an address and place the order", async () => {
    await page.locator("#new-address-receiver-name").fill("Khach Hang Thu");
    await page.locator("#new-address-receiver-phone").fill("0912345678");
    await page.locator("#new-address-line").fill("97 Man Thien, Thu Duc, TP HCM");
    await page.getByRole("button", { name: "Save address" }).click();
    await expect(page.locator("#checkout-payment-method")).toHaveValue("CARD");
    const placeOrder = page.getByRole("button", { name: "Place order" });
    await expect(placeOrder).toBeEnabled({ timeout: 30_000 });
    await placeOrder.click();
    await page.waitForURL(/\/orders\/[0-9a-f-]{36}$/, { timeout: 30_000 });
    orderUrl = page.url();
  });

  await test.step("the checkout saga confirms the order", async () => {
    // The order page does not poll, so reload until the saga finishes. The page has two
    // status lines ("Status: …" and "Payment: …"); read the order one only.
    const status = page.locator("p.order-detail__status", { hasText: "Status:" });
    const deadline = Date.now() + 60_000;
    let text = "";
    while (Date.now() < deadline) {
      await page.goto(orderUrl);
      await expect(status).toBeVisible();
      text = (await status.textContent()) ?? "";
      // Outside any retry, so a cancelled order fails the test at once.
      if (text.includes("Cancelled")) throw new Error(`The saga cancelled the order: "${text}"`);
      if (text.includes("Confirmed")) break;
      await page.waitForTimeout(2000);
    }
    expect(text).toContain("Confirmed");
  });

  await test.step("the order history follows the language of the customer", async () => {
    // A background job wrote this note before the switch; the API translates it on read.
    const history = page.locator(".order-detail__history");
    await expect(history).toContainText("Payment completed");

    await page.getByLabel("Language").selectOption("vi");
    await expect(page.getByText("Trạng thái: Đã xác nhận")).toBeVisible();
    await expect(history).toContainText("Thanh toán thành công");
    // The choice is kept in a cookie.
    await page.reload();
    await expect(history).toContainText("Thanh toán thành công");

    await page.getByLabel("Ngôn ngữ").selectOption("en");
    await expect(page.getByText("Status: Confirmed")).toBeVisible();
  });

  await test.step("the buyer can review the product", async () => {
    await page.goto(`/products/${product.slug}`);
    await page.getByRole("radio", { name: "5 stars", exact: true }).click();
    await page.getByLabel("Review text").fill("Nice frame, fits my face well.");
    await page.getByRole("button", { name: "Submit review" }).click();
    await expect(page.getByText("Your review")).toBeVisible();
  });

  await test.step("the home page shows the personal list", async () => {
    await page.goto("/");
    await expect(page.locator("h2#for-you-heading")).toHaveText("For you");
  });
});
